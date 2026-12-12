"""Read-only OSM and official station evidence, without asserting stop service."""
import argparse
from collections import Counter
import csv
import hashlib
import json
import math
from pathlib import Path
import re
import time
from urllib.parse import urlencode
import xml.etree.ElementTree as ET
from match_upit_routes import load, attrs, norm, xy, distance, project, ROUTES_SHA, STATIONS_SHA
from research_megacable import fetch, ENDPOINTS

ROOT=Path("artifacts/stop-research")
# Includes La Virginia, Puerto Caldas, Pereira, Dosquebradas and eastern feeders.
BBOX="4.68,-76.02,4.96,-75.52"
QUERIES={
"stops":f'''[out:json][timeout:90];
(
 nwr["highway"="bus_stop"]({BBOX});
 nwr["public_transport"="platform"]["bus"!="no"]({BBOX});
 nwr["public_transport"="stop_position"]["bus"!="no"]({BBOX});
 nwr["amenity"="bus_station"]({BBOX});
 relation["public_transport"="stop_area"]({BBOX});
);
out center;''',
"routes":f'''[out:json][timeout:90];
(
 relation["type"="route"]["route"~"^(bus|trolleybus)$"]({BBOX});
 relation["type"="route_master"]["route_master"~"^(bus|trolleybus)$"]({BBOX});
);
out body;'''}
KML_SHA="cc20bef312c46883ba5e29cc0378d3af313947b6be12add24fc925c72d44b992"
def save(path,obj):path.write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding="utf-8")
def write_csv(path,rows,fields):
    with path.open("w",encoding="utf-8",newline="") as f:
        w=csv.DictWriter(f,fieldnames=fields,extrasaction="ignore");w.writeheader();w.writerows(rows)
def fetch_query(query_text, attempts, label, rounds=3):
    for attempt in range(rounds):
        for url in ENDPOINTS:
            try:
                raw,_=fetch(url,urlencode({"data":query_text}).encode(),120)
                obj=json.loads(raw)
                if obj.get("remark"):raise ValueError(str(obj["remark"]))
                if not isinstance(obj.get("elements"),list):raise ValueError("Invalid elements")
                return raw,obj,url
            except Exception as e:
                attempts.append({"query":label,"round":attempt+1,"endpoint":url,"error":str(e)})
        if attempt+1<rounds:time.sleep(10*(attempt+1))
    raise RuntimeError(f"No complete Overpass result for {label}")

def tiles(bbox):
    s,w,n,e=map(float,bbox.split(","))
    midlat=(s+n)/2;midlon=(w+e)/2
    return [f"{a:.6f},{b:.6f},{c:.6f},{d:.6f}" for a,b,c,d in [
        (s,w,midlat,midlon),(s,midlon,midlat,e),
        (midlat,w,n,midlon),(midlat,midlon,n,e)]]

def query(kind):
    out=ROOT/kind;out.mkdir(parents=True,exist_ok=True)
    (out/"query.overpassql").write_text(QUERIES[kind])
    attempts=[];sources=[]
    try:
        try:
            raw,obj,url=fetch_query(QUERIES[kind],attempts,kind,rounds=2)
            sources.append({"endpoint":url,"sha256":hashlib.sha256(raw).hexdigest(),"query":kind})
            (out/"source-full.json").write_bytes(raw)
        except RuntimeError:
            if kind!="stops":raise
            merged={}
            for i,bbox in enumerate(tiles(BBOX)):
                q=QUERIES[kind].replace(BBOX,bbox)
                label=f"tile-{i}"
                (out/f"{label}.overpassql").write_text(q)
                raw,part,url=fetch_query(q,attempts,label,rounds=2)
                (out/f"{label}.json").write_bytes(raw)
                sources.append({"endpoint":url,"sha256":hashlib.sha256(raw).hexdigest(),"query":label,"bbox":bbox})
                for e in part["elements"]:
                    merged[(e["type"],e["id"])]=e
                if i<3:time.sleep(5)
            obj={"elements":list(merged.values()),"source":"merged complete Overpass tiles"}
            raw=json.dumps(obj,ensure_ascii=False).encode()
        elements=obj["elements"]
        (out/"raw.json").write_bytes(raw)
        report={"kind":kind,"sources":sources,"sha256":hashlib.sha256(raw).hexdigest(),"elements":len(elements),"types":dict(Counter(e["type"] for e in elements)),"attempts":attempts,"attribution":"© OpenStreetMap contributors; ODbL"}
        if kind=="routes":
            report["relations"]=[{"id":e["id"],"name":e.get("tags",{}).get("name"),"ref":e.get("tags",{}).get("ref"),"operator":e.get("tags",{}).get("operator"),"network":e.get("tags",{}).get("network"),"from":e.get("tags",{}).get("from"),"to":e.get("tags",{}).get("to"),"members":len(e.get("members",[])),"stop_members":sum(is_stop_role(m.get("role","")) for m in e.get("members",[]))} for e in elements if e["type"]=="relation"]
        save(out/"summary.json",report)
        print("PEREIRA_OSM",json.dumps(report,ensure_ascii=False),flush=True)
    except Exception as e:
        save(out/"summary.json",{"kind":kind,"attempts":attempts,"sources":sources,"error":str(e)})
        raise
def is_stop_role(role):
    return role in {"stop","stop_entry_only","stop_exit_only","platform","platform_entry_only","platform_exit_only"}
def name_key(s):
    return " ".join(x for x in norm(s or "").split() if x not in {"MEGABUS","MEGACABLE","ESTACION","ESTACIONES","INTERCAMBIADOR","PARADERO","PARADA","BRT","BUS"})
def location(element):
    p=element if element.get("type")=="node" else element.get("center",{})
    if "lon" not in p or "lat" not in p:return None
    lon,lat=float(p["lon"]),float(p["lat"])
    if not (-180<=lon<=180 and -90<=lat<=90):raise ValueError("Invalid coordinates")
    return lon,lat
def point(source,ident,name,coord,kind,tags=None):
    return {"source":source,"id":str(ident),"name":name or "","lon":coord[0],"lat":coord[1],"kind":kind,"tags":tags or {}}
def kml_points(raw):
    root=ET.fromstring(raw);out=[]
    for i,el in enumerate(root.findall(".//{*}Placemark")):
        name=el.findtext("{*}name") or ""
        n=norm(name)
        kind="cable" if "MEGACABLE" in n else "bus" if "MEGABUS" in n or "INTERCAMBIADOR" in n else "other"
        for j,p in enumerate(el.findall(".//{*}Point")):
            c=(p.findtext("{*}coordinates") or "").strip().split(",")
            if len(c)<2:continue
            lon,lat=map(float,c[:2])
            if not (-180<=lon<=180 and -90<=lat<=90):raise ValueError("Invalid KML point")
            out.append(point("kml",f"{i}:{j}",name,(lon,lat),kind))
    return out
def osm_points(obj):
    out=[]
    for e in obj["elements"]:
        tags=e.get("tags",{});coord=location(e)
        if coord is None:continue
        if tags.get("public_transport")=="stop_area":continue
        if tags.get("aerialway") or tags.get("railway") not in (None,"no") or tags.get("bus")=="no":continue
        if tags.get("highway")=="bus_stop" or tags.get("bus")=="yes" or tags.get("amenity")=="bus_station":
            kind="bus"
        else:kind="unclassified_public_transport"
        out.append(point("osm",f'{e["type"]}/{e["id"]}',tags.get("name"),coord,kind,tags))
    return out
def candidates(a,b,max_m=100):
    results=[]
    for x in a:
        for y in b:
            d=distance(xy((x["lon"],x["lat"])),xy((y["lon"],y["lat"])))
            if d>max_m:continue
            nx,ny=name_key(x["name"]),name_key(y["name"])
            results.append({"source_a":x["source"],"id_a":x["id"],"name_a":x["name"],"source_b":y["source"],"id_b":y["id"],"name_b":y["name"],"distance_m":round(d,2),"same_normalized_name":bool(nx and nx==ny)})
    return sorted(results,key=lambda x:(x["id_a"],x["distance_m"],x["id_b"]))
def route_proximity(routes,points):
    for f in routes:
        a=attrs(f);paths=f["geometry"]["paths"]
        lines=[[xy(p) for p in path] for path in paths]
        # Bounding box prefilter; use chainage only as a review candidate.
        for p in points:
            pt=xy((p["lon"],p["lat"]));best=(math.inf,0)
            for line in lines:
                if not (min(v[0] for v in line)-100<=pt[0]<=max(v[0] for v in line)+100 and min(v[1] for v in line)-100<=pt[1]<=max(v[1] for v in line)+100):continue
                best=min(best,project(pt,line))
            if best[0]<=100:
                yield {"route_id":a["objectid"],"route_name":a["name"],"source":p["source"],"stop_id":p["id"],"stop_name":p["name"],"kind":p["kind"],"distance_m":round(best[0],2),"along_m":round(best[1],2)}
def audit(args):
    out=ROOT/"audit";out.mkdir(parents=True,exist_ok=True)
    stations=load(args.stations,STATIONS_SHA,40);routes=load(args.shapes,ROUTES_SHA,39)
    upit=[point("upit",attrs(f)["objectid"],attrs(f)["name"],(f["geometry"]["x"],f["geometry"]["y"]),"bus") for f in stations]
    raw=args.kml.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=KML_SHA:raise ValueError("Unexpected KML checksum")
    kml=kml_points(raw);bus_kml=[p for p in kml if p["kind"]=="bus"]
    osm=osm_points(json.loads(args.osm.read_text()))
    rel=json.loads(args.relations.read_text())["elements"]
    all_points=upit+kml+osm
    save(out/"points.json",all_points)
    pairs=candidates(bus_kml,upit)+candidates(bus_kml,osm)+candidates(upit,osm)
    write_csv(out/"station-candidates.csv",pairs,["source_a","id_a","name_a","source_b","id_b","name_b","distance_m","same_normalized_name"])
    # Preserve the relation's member order, even if a member is outside bbox or has no stop tag.
    members=[]
    known={p["id"]:p for p in osm}
    for r in rel:
        tags=r.get("tags",{})
        if tags.get("type")!="route":continue
        for i,m in enumerate(r.get("members",[])):
            if not is_stop_role(m.get("role","")):continue
            ident=f'{m["type"]}/{m["ref"]}'
            members.append({"relation_id":r["id"],"route_ref":tags.get("ref",""),"route_name":tags.get("name",""),"member_index":i,"member_id":ident,"role":m["role"],"known_stop":ident in known,"stop_name":known.get(ident,{}).get("name","")})
    write_csv(out/"relation-stop-members.csv",members,["relation_id","route_ref","route_name","member_index","member_id","role","known_stop","stop_name"])
    prox=list(route_proximity(routes,upit+bus_kml+osm))
    write_csv(out/"route-proximity.csv",prox,["route_id","route_name","source","stop_id","stop_name","kind","distance_m","along_m"])
    counts=[]
    for f in routes:
        a=attrs(f);near=[r for r in prox if r["route_id"]==a["objectid"]]
        counts.append({"route_id":a["objectid"],"name":a["name"],"within_30m":dict(Counter(r["source"] for r in near if r["distance_m"]<=30)),"within_100m":dict(Counter(r["source"] for r in near))})
    report={"upit_points":len(upit),"kml_kinds":dict(Counter(p["kind"] for p in kml)),"osm_kinds":dict(Counter(p["kind"] for p in osm)),"osm_named":sum(bool(p["name"]) for p in osm),"station_pairs_100m":len(pairs),"same_name_pairs_100m":sum(p["same_normalized_name"] for p in pairs),"route_relations":sum(e.get("tags",{}).get("type")=="route" for e in rel),"relation_stop_members":len(members),"route_proximity_pairs":len(prox),"routes":counts,"limitations":"Candidates only; geometry proximity cannot prove boarding, direction, platform identity, or service. No deduplication or reconstruction."}
    save(out/"summary.json",report)
    print("PEREIRA_STOP_AUDIT",json.dumps(report,ensure_ascii=False),flush=True)
def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("mode",choices=["stops","routes","audit"])
    for arg in ("stations","shapes","kml","osm","relations"):parser.add_argument("--"+arg,type=Path)
    args=parser.parse_args()
    if args.mode=="audit":
        if not all(getattr(args,x) for x in ("stations","shapes","kml","osm","relations")):parser.error("audit requires all five inputs")
        audit(args)
    else:query(args.mode)
if __name__=="__main__":main()
