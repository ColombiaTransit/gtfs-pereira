"""Audit direction of original OSM ways and ordered platform projections; no routing or geometry edits."""
import argparse
import hashlib
import json
import math
from pathlib import Path
from review_osm_patterns import TARGETS, TRUNKS
from research_stops import is_stop_role
from match_upit_routes import xy, distance

def dist(a,b):return distance(xy(a),xy(b))
def ordered_ways(rel):
    ways=[[(p["lon"],p["lat"]) for p in m["geometry"]] for m in rel["members"] if m["type"]=="way" and not is_stop_role(m.get("role",""))]
    if not ways or any(len(w)<2 for w in ways):raise ValueError("Missing or short way")
    states=[(0,[ways[0]]),(0,[ways[0][::-1]])]
    for w in ways[1:]:
        states=[min(((cost+dist(path[-1][-1],v[0]),path+[v]) for cost,path in states),key=lambda t:t[0]) for v in (w,w[::-1])]
    return min(states,key=lambda t:t[0])[1]

def segments(paths):
    chain=0
    for way in paths:
        coords=[xy(p) for p in way]
        for a,b in zip(coords,coords[1:]):
            length=distance(a,b)
            if length:
                yield a,b,length,chain
                chain+=length

def ordered_projections(paths,rows,limit=15):
    segs=list(segments(paths))
    states=[(0,-1,[])]
    for row in rows:
        if row.get("lat") is None or row.get("lon") is None:raise ValueError("Missing platform coordinate")
        p=xy((row["lon"],row["lat"])); nxt=[]
        for a,b,length,chain in segs:
            dx,dy=b[0]-a[0],b[1]-a[1]
            t=max(0,min(1,((p[0]-a[0])*dx+(p[1]-a[1])*dy)/length**2))
            offset=distance(p,(a[0]+t*dx,a[1]+t*dy)); along=chain+t*length
            if offset>limit:continue
            compatible=[s for s in states if s[1]<=along+0.01]
            if not compatible:continue
            cost,_,prev=min(compatible,key=lambda s:s[0])
            nxt.append((cost+offset**2,along,prev+[dict(row,offset_m=round(offset,3),along_m=round(along,3))]))
        if not nxt:raise ValueError(f"No monotone projection for sequence {row['sequence']}")
        states=nxt
    return min(states,key=lambda s:s[0])[2]

def audit(rel,rows):
    paths=ordered_ways(rel)
    gaps=[dist(a[-1],b[0]) for a,b in zip(paths,paths[1:])]
    report={"relation_id":rel["id"],"ref":rel["tags"]["ref"],"length_m":round(sum(s[2] for s in segments(paths)),2),"endpoint_gap_m":round(dist(paths[0][0],paths[-1][-1]),3),"nonzero_joins":[{"after_way_index":i+1,"gap_m":round(g,3)} for i,g in enumerate(gaps) if g>0.1],"platform_count":len(rows)}
    if rows:
        projected=ordered_projections(paths,rows)
        report["max_platform_offset_m"]=max(r["offset_m"] for r in projected)
        report["platforms"]=projected
    return report

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--source",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    a=parser.parse_args()
    raw=(a.source/"original-relations-geometry.json").read_bytes()
    source=json.loads((a.source/"geometry-report.json").read_text())
    if hashlib.sha256(raw).hexdigest()!=source["sha256"]:raise ValueError("Unexpected geometry source checksum")
    relations=json.loads(raw)["elements"]
    if {r["id"] for r in relations}!=TARGETS.keys():raise ValueError("Unexpected relation set")
    rows=json.loads((a.source/"trunk-stop-pattern-candidates.json").read_text())
    reports=[audit(r,sorted((s for s in rows if s["relation_id"]==r["id"]),key=lambda s:s["sequence"])) for r in relations]
    a.out.mkdir(parents=True,exist_ok=True)
    (a.out/"directional-audit.json").write_text(json.dumps({"source_sha256":source["sha256"],"relations":reports,"limitations":"Way directions chosen to minimize endpoint gaps in fixed original member order. Length excludes gaps. Projections are diagnostic only. No GTFS geometry or stops edited; OSM data © OpenStreetMap contributors, ODbL."},ensure_ascii=False,indent=2))
    for report in reports:
        print("PEREIRA_DIRECTIONAL_AUDIT",json.dumps({k:v for k,v in report.items() if k!="platforms"},ensure_ascii=False),flush=True)
if __name__=="__main__":main()
