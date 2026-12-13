"""Capture OSM bus boarding evidence and compare to TPC research shapes.
Do not assign current service from proximity, merge source IDs or use stop_position as a boarding point.
"""
import argparse,json,math,re,hashlib
from collections import Counter,defaultdict
from pathlib import Path
from shapely.geometry import LineString,Point
from private_overpass import query_overpass
from integrate_tpc_research_shapes import positions,xy,read,save

def query_for(features):
    coords=[p for f in features for p in f["geometry"]["coordinates"]]
    if not coords:raise ValueError("No shapes")
    west=min(p[0] for p in coords)-.005;east=max(p[0] for p in coords)+.005
    south=min(p[1] for p in coords)-.005;north=max(p[1] for p in coords)+.005
    if not (-76.2<west<east<-75.3 and 4.3<south<north<5.2):raise ValueError("Unexpected capture bounds")
    box=f"{south:.6f},{west:.6f},{north:.6f},{east:.6f}"
    return f'[out:json][timeout:120];(nwr["highway"="bus_stop"]({box});nwr["public_transport"="platform"]({box});nwr["public_transport"="stop_position"]["bus"="yes"]({box});nwr["amenity"="bus_station"]({box});relation["type"="route"]["route"="bus"]({box}););out body center;'

def key(e):return f'{e["type"]}/{e["id"]}'
def relation_ref(tags):
    ref=tags.get("ref","").strip().upper()
    return ref if re.fullmatch(r"[0-9]{1,2}[A-Z]?",ref) else None

def classify(tags):
    if any(tags.get(k)=="yes" for k in ("disused","abandoned","construction")) or tags.get("bus")=="no":return "excluded"
    if tags.get("public_transport")=="stop_position":return "stop_position_only"
    if tags.get("highway")=="bus_stop" or (tags.get("public_transport")=="platform" and tags.get("bus")=="yes"):return "bus_boarding_evidence"
    if tags.get("amenity")=="bus_station":return "station_review"
    if tags.get("public_transport")=="platform":return "mode_unconfirmed_platform"
    return "excluded"

def inventory(data):
    members=defaultdict(list);relations=[]
    for e in data["elements"]:
        t=e.get("tags",{})
        if t.get("type")!="route" or t.get("route")!="bus":continue
        row={"id":key(e),"ref":relation_ref(t),"name":t.get("name"),"network":t.get("network"),"operator":t.get("operator"),"tags":t}
        relations.append(row)
        for m in e.get("members",[]):
            role=m.get("role","")
            if role in ("stop","platform","stop_entry_only","stop_exit_only","platform_entry_only","platform_exit_only"):
                members[f'{m["type"]}/{m["ref"]}'].append({**row,"role":role})
    stops=[]
    for e in data["elements"]:
        t=e.get("tags",{});kind=classify(t)
        if kind=="excluded":continue
        loc=e if e["type"]=="node" else e.get("center",{})
        if "lon" not in loc or "lat" not in loc:continue
        stops.append({"id":key(e),"coordinate":[loc["lon"],loc["lat"]],"geometry_kind":"node" if e["type"]=="node" else "approximate_center","classification":kind,"name":t.get("name"),"tags":t,"memberships":members[key(e)]})
    return stops,relations

def analyze(features,stops,amco):
    links=[];stats={};duplicates=[]
    old=[(a,Point(xy(a["coordinate"]))) for a in amco]
    for s in stops:
        p=Point(xy(s["coordinate"]))
        for a,q in old:
            d=p.distance(q)
            if d<=20:duplicates.append({"osm_id":s["id"],"amco_fid":a["fid"],"offset_m":round(d,2),"status":"possible_duplicate_not_merged"})
    for f in features:
        props=f["properties"];sid=props["shape_id"];ref=props["ref"];pts=[xy(p) for p in f["geometry"]["coordinates"]];line=LineString(pts);count=Counter();chains=[]
        for s in stops:
            p=Point(xy(s["coordinate"]));offset=line.distance(p)
            rel=[m for m in s["memberships"] if m["ref"]==ref]
            if offset>40 and not rel:continue
            visits=positions(pts,(p.x,p.y),40) if offset<=40 else []
            if not visits:status="relation_geometry_conflict"
            elif s["classification"]!="bus_boarding_evidence" or s["geometry_kind"]!="node":status="nonboarding_or_center_review"
            elif rel:status="ref_membership_candidate_network_review"
            else:status="bus_stop_proximity_candidate"
            links.append({"shape_id":sid,"ref":ref,"osm_id":s["id"],"status":status,"nearest_offset_m":round(offset,2),"visits":visits,"matching_ref_memberships":rel,"assigned_to_current_route":False})
            count[status]+=1
            if status in ("ref_membership_candidate_network_review","bus_stop_proximity_candidate"):
                chains.extend(v["chainage_m"] for v in visits)
        bounds=sorted([0,*chains,line.length])
        stats[sid]={**count,"shape_length_m":round(line.length,2),"max_gap_between_osm_candidate_visits_m":round(max(b-a for a,b in zip(bounds,bounds[1:])),2)}
    return links,stats,duplicates

def main():
    p=argparse.ArgumentParser()
    for k in ("integrated","out"):p.add_argument("--"+k,type=Path,required=True)
    p.add_argument("--replay",type=Path)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    features=read(a.integrated/"nominal-shapes.geojson")["features"]
    if len(features)!=46:raise ValueError("Unexpected shape count")
    q=query_for(features);(a.out/"query.overpassql").write_text(q)
    if a.replay:raw=a.replay.read_bytes();data=json.loads(raw)
    else:raw,data=query_overpass(q,allow_empty=True)
    (a.out/"osm-original.json").write_bytes(raw)
    stops,relations=inventory(data);links,stats,duplicates=analyze(features,stops,read(a.integrated/"stop-inventory.json"))
    for name,value in [("osm-stops",stops),("osm-bus-relations",relations),("osm-stop-candidates",links),("osm-coverage-by-shape",stats),("possible-amco-osm-duplicates",duplicates)]:save(a.out/(name+".json"),value)
    summary={"osm_capture_sha256":hashlib.sha256(raw).hexdigest(),"osm_objects":len(stops),"stop_class_counts":dict(Counter(s["classification"] for s in stops)),"bus_relations":len(relations),"candidate_counts":dict(Counter(l["status"] for l in links)),"shapes_with_osm_boarding_candidates":sum(bool(v.get("ref_membership_candidate_network_review") or v.get("bus_stop_proximity_candidate")) for v in stats.values()),"possible_duplicate_pairs":len(duplicates),"verified_assignments":0,"source_attribution":"© OpenStreetMap contributors, ODbL; AMCO source attribution separate"}
    save(a.out/"summary.json",summary);print("TPC_OSM_STOP_SUMMARY",json.dumps(summary,ensure_ascii=False),flush=True)
    for sid,v in stats.items():print("TPC_OSM_STOP_COVERAGE",json.dumps({"shape_id":sid,**v},ensure_ascii=False),flush=True)
if __name__=="__main__":main()
