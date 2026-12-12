"""Inspect original OSM route-member geometry and explicit stop patterns, no routing."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
from collections import Counter
from match_upit_routes import xy, distance
from private_overpass import query_overpass
from research_stops import is_stop_role, name_key

TRUNKS={9525051:"T1",9586609:"T1",9589156:"T2",9589157:"T2",9527764:"T3"}
MISSING={9768298:"D13",9833169:"D17",9701232:"C28"}
TARGETS=TRUNKS|MISSING
ROUTES_SHA="342b5b7b78d602e441df385e10a069f287faae9a97ea2d3096eabe9434e56d64"
def dump(path,obj):
    path.write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding="utf-8")
def dist(a,b):return distance(xy(a),xy(b))
def coordinates(g):
    return [(v["lon"],v["lat"]) for v in g]
def inspect_relation(rel,original):
    if rel["id"]!=original["id"]:raise ValueError("Unexpected relation ID")
    if rel.get("tags",{}).get("ref")!=TARGETS[rel["id"]]:raise ValueError("Unexpected route reference")
    def signature(r):return [(m["type"],m["ref"],m.get("role","")) for m in r["members"]]
    ways=[m for m in rel["members"] if m["type"]=="way" and not is_stop_role(m.get("role",""))]
    valid=[m for m in ways if len(m.get("geometry",[]))>=2 and all("lat" in p and "lon" in p for p in m["geometry"])]
    gaps=[]
    # Orientation-independent endpoint proximity only: not proof of traversability or sequence.
    for a,b in zip(ways,ways[1:]):
        if not a.get("geometry") or not b.get("geometry"):continue
        if not all("lat" in p and "lon" in p for p in a["geometry"]+b["geometry"]):continue
        p,q=coordinates(a["geometry"]),coordinates(b["geometry"])
        d=min(dist(x,y) for x in (p[0],p[-1]) for y in (q[0],q[-1]))
        gaps.append({"from_way":a["ref"],"to_way":b["ref"],"minimum_endpoint_gap_m":round(d,2)})
    return {"id":rel["id"],"ref":rel["tags"]["ref"],"name":rel["tags"].get("name"),"member_order_matches_pinned":signature(rel)==signature(original),"way_members":len(ways),"way_members_with_geometry":len(valid),"way_geometry_points":sum(len(m["geometry"]) for m in valid),"adjacent_way_pairs_checked":len(gaps),"gaps_over_10m":[g for g in gaps if g["minimum_endpoint_gap_m"]>10],"stop_occurrences":sum(is_stop_role(m.get("role","")) for m in rel["members"]),"limitations":"Original member geometry only. Endpoint proximity ignores way direction; not a reconstructed or validated shape."}
def audit_patterns(relations,points):
    osm={p["id"]:p for p in points if p["source"]=="osm"}
    upit=[p for p in points if p["source"]=="upit"]
    kml=[p for p in points if p["source"]=="kml" and p["kind"]=="bus"]
    rows=[]
    for r in relations:
        if r["id"] not in TRUNKS:continue
        for seq,m in enumerate((m for m in r["members"] if is_stop_role(m.get("role",""))),1):
            ident=f'{m["type"]}/{m["ref"]}';p=osm.get(ident)
            row={"relation_id":r["id"],"ref":TRUNKS[r["id"]],"from":r["tags"].get("from"),"to":r["tags"].get("to"),"sequence":seq,"osm_id":ident,"role":m["role"],"pickup_type":1 if m["role"].endswith("exit_only") else 0,"drop_off_type":1 if m["role"].endswith("entry_only") else 0,"osm_name":p["name"] if p else None,"lat":p["lat"] if p else None,"lon":p["lon"] if p else None}
            if p:
                for source,candidates in (("upit",upit),("kml",kml)):
                    a=(p["lon"],p["lat"])
                    if candidates:
                        q=min(candidates,key=lambda x:dist(a,(x["lon"],x["lat"])))
                        d=dist(a,(q["lon"],q["lat"]))
                        row.update({source+"_nearest_id":q["id"],source+"_nearest_name":q["name"],source+"_distance_m":round(d,2),source+"_same_name":bool(name_key(p["name"]) and name_key(p["name"])==name_key(q["name"]))})
            rows.append(row)
    return rows
def main():
    p=argparse.ArgumentParser()
    p.add_argument("--relations",type=Path,required=True)
    p.add_argument("--points",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    args=p.parse_args();out=args.out;out.mkdir(parents=True,exist_ok=True)
    raw=args.relations.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=ROUTES_SHA:raise ValueError("Unexpected pinned relation source")
    rels=json.loads(raw)["elements"];original={r["id"]:r for r in rels}
    if not TARGETS.keys()<=original.keys():raise ValueError("Missing target relation")
    rows=audit_patterns(rels,json.loads(args.points.read_text()))
    dump(out/"trunk-stop-pattern-candidates.json",rows)
    with (out/"trunk-stop-pattern-candidates.csv").open("w",encoding="utf-8",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=list(dict.fromkeys(k for row in rows for k in row)));writer.writeheader();writer.writerows(rows)
    unique={r["osm_id"]:r for r in rows}
    summary={"trunk_occurrences":len(rows),"unique_osm_objects":len(unique),"missing_coordinates":sum(r["lat"] is None for r in rows),"named_objects":sum(bool(r["osm_name"]) for r in unique.values()),"named_with_upit_within_16m":sum(bool(r["osm_name"]) and r.get("upit_distance_m",999)<=16 for r in unique.values()),"per_relation":dict(Counter(str(r["relation_id"]) for r in rows))}
    print("PEREIRA_TRUNK_PATTERN",json.dumps(summary,ensure_ascii=False),flush=True)
    dump(out/"trunk-summary.json",summary)
    # Fetch the original relation members, preserving order and every returned coordinate.
    query="[out:json][timeout:90];relation(id:"+",".join(map(str,TARGETS))+");out geom;"
    (out/"query.overpassql").write_text(query)
    raw,data=query_overpass(query)
    (out/"original-relations-geometry.json").write_bytes(raw)
    byid={r["id"]:r for r in data["elements"] if r["type"]=="relation"}
    if byid.keys()!=TARGETS.keys():raise ValueError("Unexpected or incomplete geometry response")
    reports=[inspect_relation(byid[i],original[i]) for i in TARGETS]
    dump(out/"geometry-report.json",{"sha256":hashlib.sha256(raw).hexdigest(),"relations":reports,"source":"private API_OVERPASS","attribution":"© OpenStreetMap contributors; ODbL"})
    for report in reports:
        print("PEREIRA_RELATION_GEOMETRY",json.dumps(report,ensure_ascii=False),flush=True)
if __name__=="__main__":main()
