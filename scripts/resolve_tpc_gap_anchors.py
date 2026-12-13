"""Resolve candidate road names, place features and true road intersections.

Private Overpass only; no automatic choice among identically named streets.
Retain all named-road evidence, not a fictional complete route.
"""
import argparse,json,math,re,unicodedata
from collections import defaultdict
from pathlib import Path
from private_overpass import query_overpass

BBOX="4.67,-75.87,4.91,-75.60"
NON_BUS={"footway","path","steps","pedestrian","cycleway","bridleway","construction","proposed","track","corridor","elevator"}
def fold(s):
    t="".join(c for c in unicodedata.normalize("NFKD",s.lower()) if not unicodedata.combining(c))
    t=re.sub(r"\b(?:av|avda)\.?\s+","avenida ",t)
    t=re.sub(r"\b(?:cra|cr|kr)\.?\s*","carrera ",t)
    t=re.sub(r"\bcl\.?\s*","calle ",t)
    t=re.sub(r"(?<=\d)(?:a|b|c)\b",lambda m:" "+m.group(),t)
    return re.sub(r"\s+"," ",re.sub(r"[^a-z0-9 ]"," ",t)).strip()
def keys(label):
    # Explicit alternate street names in parentheses are independent evidence.
    a=re.sub(r"\([^)]*\)","",label).strip()
    out={fold(a)}
    out.update(fold(v) for v in re.findall(r"\(([^)]*)\)",label))
    return {v for v in out if v}
def names(el):
    t=el.get("tags",{})
    return {fold(v) for k in ("name","alt_name","official_name","short_name") for v in t.get(k,"").split(";") if v.strip()}
def bus_way(el):
    t=el.get("tags",{})
    access=t.get("bus",t.get("psv",t.get("motor_vehicle",t.get("vehicle",t.get("access","yes")))))
    return el["type"]=="way" and t.get("highway") and t["highway"] not in NON_BUS and access not in {"no","private","customers"} and len(el.get("nodes",[]))==len(el.get("geometry",[])) and len(el.get("nodes",[]))>=2
def coords(el):
    if el.get("type")=="node":return [el["lon"],el["lat"]]
    if el.get("center"):return [el["center"]["lon"],el["center"]["lat"]]
    return None
def common_nodes(a,b):
    out={}
    nodes={n for w in b for n in w["nodes"]}
    for w in a:
        for n,p in zip(w["nodes"],w["geometry"]):
            if n in nodes:out[n]=[p["lon"],p["lat"]]
    return [{"osm_node_id":n,"coordinate":p} for n,p in sorted(out.items())]
def place_match(k,n):
    if k==n:return True
    # Narrowly allow administrative feature prefixes, never arbitrary substring matching.
    for prefix in ("barrio ","vereda ","urbanizacion ","sector "):
        if k.startswith(prefix) and k[len(prefix):]==n:return True
        if n.startswith(prefix) and n[len(prefix):]==k:return True
    return False
def main():
    p=argparse.ArgumentParser()
    p.add_argument("--itineraries",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    def save(n,obj):(a.out/n).write_text(json.dumps(obj,ensure_ascii=False,indent=2))
    records=json.loads(a.itineraries.read_text())["routes"]
    # One bounded road capture; all matching named ways and topology are retained.
    q=f'[out:json][timeout:120];way["highway"]["name"]({BBOX});out body geom;'
    raw,data=query_overpass(q)
    (a.out/"original-named-roads.json").write_bytes(raw)
    roads=[w for w in data["elements"] if bus_way(w)]
    # Query named places explicitly by distinct non-numbered itinerary terms.
    labels=sorted({v for r in records for v in r["itinerary"]})
    terms=[]
    for label in labels:
        if re.match(r"^(calle|carrera)\s+\d",fold(label)):continue
        # Build regex from source words, with accented vowels treated equivalently.
        vowels={"a":"[aá]","e":"[eé]","i":"[ií]","o":"[oó]","u":"[uúü]","á":"[aá]","é":"[eé]","í":"[ií]","ó":"[oó]","ú":"[uúü]"}
        name=re.sub(r"\([^)]*\)","",label).strip()
        pattern="".join(vowels.get(c.lower(),c if c.isalnum() or c==" " else re.escape(c)) for c in name)
        terms.append(pattern)
    chunks=[terms[i:i+15] for i in range(0,len(terms),15)]
    places={}
    for i,chunk in enumerate(chunks):
        regex="("+"|".join(chunk)+")"
        q=f'[out:json][timeout:60];nwr["name"~"{regex}",i]({BBOX});out center;'
        raw,data=query_overpass(q,allow_empty=True)
        (a.out/f"original-place-candidates-{i:02d}.json").write_bytes(raw)
        for el in data["elements"]:places[(el["type"],el["id"])]=el
    road_index=defaultdict(list)
    for way in roads:
        for name in names(way):road_index[name].append(way)
    by_label={}
    for label in labels:
        aliases=keys(label)
        found={w["id"]:w for alias in aliases for w in road_index[alias]}
        points=[]
        for el in places.values():
            if any(place_match(k,n) for k in aliases for n in names(el)) and coords(el):
                points.append({"osm_type":el["type"],"osm_id":el["id"],"name":el.get("tags",{}).get("name"),"coordinate":coords(el),"position_type":"node" if el["type"]=="node" else "feature_center_not_boarding_point"})
        by_label[label]={"label":label,"aliases":sorted(aliases),"road_way_ids":sorted(found),"place_candidates":points,"status":"candidate_evidence" if found or points else "unresolved"}
    by_id={w["id"]:w for w in roads}
    result=[]
    for r in records:
        seq=r["itinerary"];junctions=[]
        for i,(x,y) in enumerate(zip(seq,seq[1:]),1):
            a1=[by_id[n] for n in by_label[x]["road_way_ids"]]
            b1=[by_id[n] for n in by_label[y]["road_way_ids"]]
            if a1 and b1:
                hits=common_nodes(a1,b1)
                junctions.append({"from_sequence":i,"to_sequence":i+1,"from":x,"to":y,"common_road_nodes":hits,"status":"unique_topological_candidate" if len(hits)==1 else "ambiguous" if hits else "no_direct_common_node"})
        result.append({"ref":r["ref"],"pattern":r["pattern"],"source_act":r["source_act"],"occurrences":[{"sequence":i,"label":x,"status":by_label[x]["status"]} for i,x in enumerate(seq,1)],"junction_candidates":junctions,"unresolved_labels":[x for x in dict.fromkeys(seq) if by_label[x]["status"]=="unresolved"],"selected_anchors":None,"shape_status":"not_routed_requires_anchor_review"})
    save("named-anchor-candidates.json",by_label);save("pattern-anchor-review.json",result)
    summary={"patterns":len(result),"distinct_labels":len(labels),"named_bus_way_candidates":len(roads),"labels_with_road_candidates":sum(bool(v["road_way_ids"]) for v in by_label.values()),"labels_with_place_candidates":sum(bool(v["place_candidates"]) for v in by_label.values()),"unresolved_distinct_labels":[k for k,v in by_label.items() if v["status"]=="unresolved"],"unique_common_node_occurrences":sum(j["status"]=="unique_topological_candidate" for r in result for j in r["junction_candidates"]),"limitations":"Exact names, real common nodes, no chosen route anchors. Names/feature centers are not boarding locations; ambiguity and road direction require review before GraphHopper. No public Overpass fallback."}
    save("summary.json",summary);print("TPC_GAP_ANCHORS",json.dumps(summary,ensure_ascii=False),flush=True)
if __name__=="__main__":main()
