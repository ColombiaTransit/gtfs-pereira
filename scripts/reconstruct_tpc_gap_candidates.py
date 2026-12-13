"""Build bounded complete research candidates from actual source points.
Never approve a route merely because GraphHopper returns a loop. Record
all omitted legal occurrences, named-road coverage and candidate snaps.
"""
import argparse,hashlib,json,math,os,re
from pathlib import Path
from urllib.parse import urlsplit
from collections import defaultdict
from shapely.geometry import LineString,Point,shape
from shapely.ops import nearest_points
from shapely.affinity import scale
from shapely.strtree import STRtree
from private_overpass import query_overpass
from resolve_tpc_gap_anchors import fold,bus_way,names

GIS_SHA="91d3b823e7fe2789f6746b72e062cfd6f2267752be94f33deecb6d3685cd8f12"
BBOX="4.67,-75.87,4.91,-75.60"
def xy(p):return (p[0]*110806,p[1]*111195)
def lonlat(p):return [p[0]/110806,p[1]/111195]
def dist(a,b):return math.dist(xy(a),xy(b))
def read(p):return json.loads(p.read_text())
def save(p,obj):p.write_text(json.dumps(obj,ensure_ascii=False,indent=2))
def coord(el):
    c=el if el["type"]=="node" else el.get("center",{})
    return [c["lon"],c["lat"]] if "lon" in c and "lat" in c else None
def inside(p,b):return b[0]<=p[0]<=b[2] and b[1]<=p[1]<=b[3]
def collect(source,out,plan):
    # Include previously omitted unnamed roads and bridges. Same private server.
    raw,data=query_overpass(f'[out:json][timeout:150];way["highway"]({BBOX});out body geom;')
    (out/"original-roads.json").write_bytes(raw)
    roads=[w for w in data["elements"] if bus_way(w)]
    nodes={n:[p["lon"],p["lat"]] for w in roads for n,p in zip(w["nodes"],w["geometry"])}
    places={}
    for f in source.glob("original-place-candidates-*.json"):
        for el in read(f)["elements"]:places[(el["type"],el["id"])]=el
    # Search all named feature types within bounded areas, including alt_name.
    # No exact-name-only filter at server; client restricts candidates to
    # the explicit legal labels and geographic review boxes below.
    boxes=[("airport","4.806,-75.755,4.825,-75.710","Mateca|Pel[aá]ez|Libertad|Tur[ií]n|F[aá]tima|Nacederos"),
           ("north","4.818,-75.70,4.90,-75.63","Mandarin|Aguazul|Agua Azul|Carola|San Marcos|Concisa|Popa|Mosquera|Pradera|Molinos|Progreso|Santa M[oó]nica|Tejares"),
           ("rural","4.70,-75.75,4.80,-75.60","Guacar|Guayabal|Guayabo|Guadalajara|Gramin|Punto 30|Tijera|Alegr|Montelargo|Monte Largo|Laguneta|Jord[aá]n|Curva|San Luis"),
           ("central","4.79,-75.71,4.82,-75.66","INVICO|La 14|Terminal|Alamos|[Áá]lamos|UTP|Pimpollo|Gait[aá]n|Kennedy")]
    for slug,bbox,regex in boxes:
        q=f'[out:json][timeout:90];(nwr["name"~"{regex}",i]({bbox});nwr["alt_name"~"{regex}",i]({bbox}););out center;'
        raw,data=query_overpass(q,allow_empty=True)
        (out/f"target-{slug}.json").write_bytes(raw)
        for el in data["elements"]:places[(el["type"],el["id"])]=el
    return roads,nodes,places
def municipal_areas(out):
    import requests
    url="https://services3.arcgis.com/Zdpg0E6lri7EggIc/arcgis/rest/services/Veredas_del_municipio_de_Pereira/FeatureServer/0/query"
    base={"where":"1=1","outFields":"FID,nombre,corregimie","outSR":"4326","returnGeometry":"true","f":"geojson"}
    response=requests.get(url,params=base,timeout=(15,60),allow_redirects=False)
    response.raise_for_status()
    data=response.json()
    if data.get("type")!="FeatureCollection" or data.get("exceededTransferLimit"):raise ValueError("Incomplete municipal area source")
    save(out/"municipal-veredas.geojson",data)
    return data["features"]
def replay_capture(source,capture,out):
    expected="483e8030fa33d4fcb3a08d598c664097ad2ddb119272ca37373a482b7b421603"
    raw=(capture/"original-roads.json").read_bytes()
    if hashlib.sha256(raw).hexdigest()!=expected:raise ValueError("Pinned road capture changed")
    roads=[w for w in json.loads(raw)["elements"] if bus_way(w)]
    nodes={n:[p["lon"],p["lat"]] for w in roads for n,p in zip(w["nodes"],w["geometry"])}
    places={}
    for f in [*source.glob("original-place-candidates-*.json"),*capture.glob("target-*.json")]:
        for el in read(f)["elements"]:places[(el["type"],el["id"])]=el
    return roads,nodes,places
def get_source(spec,nodes,places,gis):
    kind=spec["type"]
    if kind=="osm_node":
        p=nodes.get(spec["id"])
        return (p,{"type":kind,"id":spec["id"]}) if p else (None,{"reason":"node_missing"})
    if kind=="osm_place":
        el=places.get((spec["osm_type"],spec["id"]))
        return (coord(el),{"type":kind,"osm_type":spec["osm_type"],"id":spec["id"],"name":el.get("tags",{}).get("name")}) if el and coord(el) else (None,{"reason":"place_missing"})
    if kind=="historical_vertex":
        f=gis[spec["object_id"]]
        p=f["geometry"]["paths"][0][spec["index"]]
        return p,{"type":kind,"object_id":spec["object_id"],"vertex_index":spec["index"],"source_name":f["attributes"]["Ruta"]}
    if kind=="unique_target":
        wanted={fold(v) for v in spec["names"]}
        hits=[]
        for el in places.values():
            p=coord(el)
            if p and inside(p,spec["bbox"]) and names(el)&wanted:
                hits.append({"osm_type":el["type"],"id":el["id"],"name":el.get("tags",{}).get("name"),"coordinate":p})
        # Multiple map representations within 100m are one geographic
        # candidate cluster; farther competing locations remain unresolved.
        if not hits:return None,{"reason":"target_not_found","names":spec["names"],"bbox":spec["bbox"]}
        if any(dist(x["coordinate"],y["coordinate"])>100 for x in hits for y in hits):
            return None,{"reason":"ambiguous_target","candidates":hits}
        hit=sorted(hits,key=lambda x:(x["osm_type"]!="node",x["id"]))[0]
        return hit["coordinate"],{"type":kind,"selected":hit,"candidate_cluster":hits}
    raise ValueError("Unknown source type")
class RoadIndex:
    def __init__(self,roads):
        self.roads=roads
        self.lines=[LineString([xy([p["lon"],p["lat"]]) for p in w["geometry"]]) for w in roads]
        self.tree=STRtree(self.lines)
    def area_snap(self,spec,areas,limit,road_names=None):
        wanted={fold(v) for v in spec["names"]}
        hits=[f for f in areas if fold(str(f["properties"].get("nombre") or "")) in wanted]
        if len(hits)!=1:return None,{"reason":"municipal_area_missing_or_ambiguous","names":spec["names"],"matches":[f["properties"] for f in hits]}
        f=hits[0];geom=shape(f["geometry"])
        if geom.is_empty or not geom.is_valid:return None,{"reason":"invalid_municipal_polygon","properties":f["properties"]}
        # Geographic area is not a stop. Select a real public road section
        # inside it, preferably explicitly named, near representative point.
        poly=scale(geom,xfact=110806,yfact=111195,origin=(0,0))
        p=poly.representative_point();want={fold(n) for n in road_names or []}
        ranked=[]
        for i in self.tree.query(poly):
            i=int(i);w=self.roads[i];tags=w.get("tags",{})
            if tags.get("highway") not in {"primary","secondary","tertiary","unclassified","residential","trunk"}:continue
            if tags.get("access") in {"no","private","customers"}:continue
            if want and not names(w)&want:continue
            segment=self.lines[i].intersection(poly)
            if segment.is_empty or segment.length<10:continue
            q=nearest_points(p,segment)[1];d=p.distance(q)
            if d<=limit:ranked.append((d,w["id"],q,w))
        if not ranked:return None,{"reason":"no_matching_public_road_inside_area","properties":f["properties"]}
        d,wid,q,w=min(ranked,key=lambda a:(a[0],a[1]))
        pt=lonlat((q.x,q.y))
        return {"coordinate":pt,"offset_m":round(d,2),"osm_way":wid,"road_name":w["tags"].get("name")},{"type":"municipal_area_road_candidate","properties":f["properties"],"source_coordinate":lonlat((p.x,p.y)),"candidate_count":len(ranked),"warning":"Not a verified dispatch or stop location"}
    def snap(self,p,limit,road_names=None):
        pt=Point(xy(p));want={fold(n) for n in road_names or []}
        candidates=self.tree.query(pt.buffer(limit))
        ranked=[]
        for i in candidates:
            w=self.roads[int(i)];line=self.lines[int(i)]
            if want and not names(w)&want:continue
            d=line.distance(pt)
            if d<=limit:ranked.append((d,int(i)))
        if not ranked:return None
        d,i=min(ranked)
        line=self.lines[i];q=line.interpolate(line.project(pt))
        return {"coordinate":lonlat((q.x,q.y)),"offset_m":round(d,2),"osm_way":self.roads[i]["id"],"road_name":self.roads[i].get("tags",{}).get("name")}
def prepare(record,rules,nodes,places,gis,roads,areas=()):
    seq=record["itinerary"];anchors=[];unresolved=[];covered=set()
    for i,label in enumerate(seq):
        matches=[r for r in rules if record["ref"] in r["refs"] and (not r.get("patterns") or record["pattern"] in r["patterns"]) and (not r.get("occurrence") or seq[:i+1].count(label)==r["occurrence"]) and (r.get("label")==label or r.get("junction")==seq[i:i+2])]
        for rule in matches:
            if rule["source"]["type"]=="municipal_area":
                snapped,prov=roads.area_snap(rule["source"],areas,rule.get("snap_max_m",3000),rule.get("road_names"))
                meta={"sequence":i+1,"label":label,"junction":None,"source":prov,"note":rule.get("note")}
                if snapped:
                    anchors.append({**meta,**snapped,"source_coordinate":prov["source_coordinate"]});covered.add(i+1)
                else:unresolved.append(meta)
                continue
            p,prov=get_source(rule["source"],nodes,places,gis)
            meta={"sequence":i+1,"label":label,"junction":rule.get("junction"),"source":prov,"note":rule.get("note")}
            if p is None:unresolved.append(meta);continue
            snapped=roads.snap(p,rule.get("snap_max_m",100),rule.get("road_names"))
            if not snapped:unresolved.append({**meta,"source_coordinate":p,"reason":"no_nearby_bus_road"});continue
            anchors.append({**meta,"source_coordinate":p,**snapped})
            covered.add(i+1)
            if rule.get("junction"):covered.add(i+2)
    anchors.sort(key=lambda v:(v["sequence"],v["junction"] is not None))
    # Preserve separate occurrences even if the router point is duplicated.
    return anchors,unresolved,[{"sequence":i+1,"label":v} for i,v in enumerate(seq) if i+1 not in covered]
def request_route(points):
    import requests
    base=os.environ.get("GRAPHHOPPER_URL","").strip().rstrip("/")
    parts=urlsplit(base)
    if parts.scheme!="https" or not parts.hostname or parts.query or parts.fragment:raise RuntimeError("Private GraphHopper HTTPS URL missing or invalid")
    url=base if base.endswith("/route") else base+"/route"
    headers={"User-Agent":"ColombiaTransit route research/1.0","Accept":"application/json"}
    for key in ("CF_ACCESS_CLIENT_ID","CF_ACCESS_CLIENT_SECRET"):
        if os.getenv(key):headers[key.replace("_","-")]=os.environ[key]
    try:
        r=requests.post(url,json={"profile":"bus","points":points,"points_encoded":False,"instructions":False,"calc_points":True,"details":["street_name","road_class"]},headers=headers,timeout=(15,120),allow_redirects=False)
    except requests.RequestException as exc:raise RuntimeError("Private GraphHopper request failed: "+type(exc).__name__) from None
    if r.status_code!=200:raise RuntimeError("Private GraphHopper HTTP "+str(r.status_code))
    d=r.json()
    if not d.get("paths"):raise RuntimeError("No GraphHopper path returned")
    return d["paths"][0]
def road_review(seq,path):
    aliases={"avenida ferrocarril":"avenida del ferrocarril"}
    def key(s):return aliases.get(fold(s),fold(s))
    expected=[(i+1,key(v)) for i,v in enumerate(seq) if re.match(r"^(calle|carrera|avenida|variante|via)\b",fold(v))]
    observed=[]
    for _,_,name in path.get("details",{}).get("street_name",[]):
        if isinstance(name,str) and name:
            n=key(name)
            if not observed or observed[-1]!=n:observed.append(n)
    # LCS keeps repeated road occurrences in legal order. Do not equate
    # unverified local aliases or count a single occurrence repeatedly.
    a,b=len(expected),len(observed);dp=[[0]*(b+1) for _ in range(a+1)]
    for i in range(a):
        for j in range(b):
            dp[i+1][j+1]=dp[i][j]+1 if expected[i][1]==observed[j] else max(dp[i][j+1],dp[i+1][j])
    i,j=a,b;matched=set()
    while i and j:
        if expected[i-1][1]==observed[j-1]:
            matched.add(expected[i-1][0]);i-=1;j-=1
        elif dp[i-1][j]>=dp[i][j-1]:i-=1
        else:j-=1
    return {"expected_road_occurrences":a,"matched_in_order":len(matched),"unmatched_road_occurrences":[{"sequence":i,"label":seq[i-1]} for i,_ in expected if i not in matched],"observed_street_names":observed}
def main():
    p=argparse.ArgumentParser()
    for k in ("source","gis","itineraries","plan","out"):p.add_argument("--"+k,type=Path,required=True)
    p.add_argument("--capture",type=Path)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    raw=(a.gis/"municipal-sitp/layer-2-features.json").read_bytes()
    if hashlib.sha256(raw).hexdigest()!=GIS_SHA:raise ValueError("Pinned GIS source changed")
    gis={f["attributes"]["OBJECTID"]:f for f in json.loads(raw)["features"]}
    plan=read(a.plan);records=read(a.itineraries)["routes"]
    roadlist,nodes,places=replay_capture(a.source,a.capture,a.out) if a.capture else collect(a.source,a.out,plan);roads=RoadIndex(roadlist)
    areas=municipal_areas(a.out)
    reports=[];features=[];abort=False
    for record in records:
        ref,pattern=record["ref"],record["pattern"]
        anchors,unresolved,uncovered=prepare(record,plan["rules"],nodes,places,gis,roads,areas)
        requirement=next(r for r in plan["required"] if ref==r["ref"] and pattern in r["patterns"])
        missing=[l for l in requirement["labels"] if not any(x["label"]==l for x in anchors)]
        item={"ref":ref,"pattern":pattern,"source_act":record["source_act"],"anchors":anchors,"unresolved_anchor_rules":unresolved,"unanchored_legal_occurrences":uncovered,"missing_required_labels":missing,"complete_verified_route":False}
        points=[x["coordinate"] for x in anchors]
        points=[v for i,v in enumerate(points) if i==0 or dist(v,points[i-1])>1]
        item["routing_points"]=len(points)
        if missing or len(points)<3:
            item["status"]="missing_required_geographic_anchor"
        elif not abort:
            try:
                path=request_route(points);line=path["points"]["coordinates"]
                if len(line)<3:raise ValueError("Degenerate path")
                shape=LineString([xy(v) for v in line])
                offsets=[shape.distance(Point(xy(v))) for v in points]
                item.update(status="complete_loop_exploratory_candidate",length_km=round(shape.length/1000,3),graphhopper_minutes=round(path["time"]/60000,2),maximum_waypoint_to_shape_m=round(max(offsets),2),end_gap_m=round(dist(line[0],line[-1]),2),road_review=road_review(record["itinerary"],path))
                if item["maximum_waypoint_to_shape_m"]>35 or item["end_gap_m"]>35:item["status"]="candidate_requires_snap_or_closure_review"
                features.append({"type":"Feature","properties":{k:item[k] for k in ("ref","pattern","status","length_km","maximum_waypoint_to_shape_m","end_gap_m","complete_verified_route")},"geometry":{"type":"LineString","coordinates":line}})
            except Exception as exc:
                item.update(status="routing_failed",error=str(exc)[:200])
                abort="HTTP 401" in str(exc) or "HTTP 403" in str(exc) or "URL missing" in str(exc)
        else:item["status"]="not_routed_after_access_failure"
        reports.append(item)
        save(a.out/"route-reports.json",reports)
        save(a.out/"candidate-shapes.geojson",{"type":"FeatureCollection","features":features})
        print("TPC_GAP_CANDIDATE",json.dumps({k:v for k,v in item.items() if k not in ("anchors","unresolved_anchor_rules","unanchored_legal_occurrences","road_review")},ensure_ascii=False),flush=True)
    summary={"patterns":len(reports),"candidate_shapes":len(features),"verified_complete_routes":0,"missing_required_geographic_anchors":[{"ref":r["ref"],"pattern":r["pattern"],"labels":r["missing_required_labels"]} for r in reports if r["missing_required_labels"]],"limitations":"Exploratory shapes only. Source landmark centres and historical points are not verified bus stops. Legal road omissions explicitly retained. No GTFS changed."}
    save(a.out/"summary.json",summary);print("TPC_GAP_RECONSTRUCTION",json.dumps(summary,ensure_ascii=False),flush=True)
    if abort:raise SystemExit(1)
if __name__=="__main__":main()
