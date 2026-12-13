"""Route explicitly reviewed consecutive street junctions using private GraphHopper.

Never construct a full route from partial corridors. Check every leg's named
road coverage and snap distance; retain failures, no public routing fallback.
"""
import argparse,hashlib,json,math,os
from pathlib import Path
from urllib.parse import urlsplit
from resolve_tpc_gap_anchors import fold

REVIEW_SHA="5602fe8d004ce117d2ba0e45967968739ff5e071b5aa0a8f306fffceba7ec799"
def dist(a,b):return math.hypot((a[0]-b[0])*110806,(a[1]-b[1])*111195)
def save(p,obj):p.write_text(json.dumps(obj,ensure_ascii=False,indent=2))
def inside(p,b):return b[0]<=p[0]<=b[2] and b[1]<=p[1]<=b[3]
def selected_nodes(plan,review):
    p=next(x for x in review if x["ref"]==plan["ref"] and x["pattern"]==plan["pattern"])
    by_seq={j["from_sequence"]:j for j in p["junction_candidates"]}
    seq=plan["junction_sequences"]
    if len(seq)!=len(plan["node_ids"]) or any(b!=a+1 for a,b in zip(seq,seq[1:])):raise ValueError("Nonconsecutive legal junction selection")
    result=[]
    for n,ident in zip(seq,plan["node_ids"]):
        j=by_seq[n]
        hit=next(x for x in j["common_road_nodes"] if x["osm_node_id"]==ident)
        if not inside(hit["coordinate"],plan["bbox"]):raise ValueError("Selected junction outside reviewed corridor")
        result.append({**hit,"sequence":n,"from":j["from"],"to":j["to"]})
    for a,b in zip(result,result[1:]):
        if a["to"]!=b["from"]:raise ValueError("Legal street sequence changed")
    return result
def request_route(a,b):
    import requests
    base=os.environ.get("GRAPHHOPPER_URL","").strip().rstrip("/")
    parts=urlsplit(base)
    if parts.scheme!="https" or not parts.hostname or parts.query or parts.fragment:raise RuntimeError("Private GraphHopper HTTPS URL missing or invalid")
    url=base if base.endswith("/route") else base+"/route"
    headers={"User-Agent":"ColombiaTransit route research/1.0","Accept":"application/json"}
    for key in ("CF_ACCESS_CLIENT_ID","CF_ACCESS_CLIENT_SECRET"):
        if os.getenv(key):headers[key.replace("_","-")]=os.environ[key]
    try:
        r=requests.post(url,json={"profile":"bus","points":[a,b],"points_encoded":False,"instructions":False,"calc_points":True,"details":["street_name","road_class"]},headers=headers,timeout=(15,90),allow_redirects=False)
    except requests.RequestException as exc:raise RuntimeError("Private GraphHopper request failed: "+type(exc).__name__) from None
    if r.status_code!=200:raise RuntimeError("Private GraphHopper HTTP "+str(r.status_code))
    d=r.json()
    if not d.get("paths"):raise RuntimeError("No GraphHopper path returned")
    return d["paths"][0]
def measure(path,a,b,street,bbox):
    line=path["points"]["coordinates"]
    if len(line)<2:raise ValueError("Degenerate GraphHopper geometry")
    lengths=[dist(x,y) for x,y in zip(line,line[1:])]
    total=sum(lengths)
    matched=set();names=[]
    for i,j,name in path.get("details",{}).get("street_name",[]):
        if not 0<=i<=j<len(line):raise ValueError("Invalid street detail interval")
        names.append(name)
        if isinstance(name,str) and fold(name)==fold(street):matched.update(range(i,j))
    coverage=sum(lengths[i] for i in matched)/total if total else 0
    snap=[dist(a,line[0]),dist(b,line[-1])]
    direct=dist(a,b)
    checks={"snap_within_25m":max(snap)<=25,"street_coverage_at_least_90pct":coverage>=.9,"within_reviewed_bbox":all(inside(p,bbox) for p in line),"length_ratio_at_most_2_5":total<=max(100,direct*2.5)}
    return {"street":street,"length_m":round(total,2),"graphhopper_distance_m":path.get("distance"),"direct_m":round(direct,2),"street_coverage":round(coverage,4),"snap_offsets_m":[round(x,2) for x in snap],"street_names":names,"checks":checks,"accepted_partial_candidate":all(checks.values())},line
def main():
    p=argparse.ArgumentParser()
    for arg in ("source","plan","out"):p.add_argument("--"+arg,type=Path,required=True)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    raw=(a.source/"pattern-anchor-review.json").read_bytes()
    if hashlib.sha256(raw).hexdigest()!=REVIEW_SHA:raise ValueError("Pinned intersection evidence changed")
    review=json.loads(raw);plan=json.loads(a.plan.read_text())
    reports=[];features=[];abort=False
    for c in plan["corridors"]:
        nodes=selected_nodes(c,review);legs=[]
        for n,(x,y) in enumerate(zip(nodes,nodes[1:]),1):
            item={"corridor":c["id"],"leg":n,"from_node":x["osm_node_id"],"to_node":y["osm_node_id"],"expected_street":x["to"]}
            try:
                if abort:raise RuntimeError("Skipped after private endpoint access failure")
                path=request_route(x["coordinate"],y["coordinate"])
                result,line=measure(path,x["coordinate"],y["coordinate"],x["to"],c["bbox"])
                item.update(result)
                features.append({"type":"Feature","properties":item,"geometry":{"type":"LineString","coordinates":line}})
            except Exception as exc:
                item.update(error=str(exc)[:200],accepted_partial_candidate=False)
                if "HTTP 401" in str(exc) or "HTTP 403" in str(exc) or "URL missing" in str(exc):abort=True
            legs.append(item)
        reports.append({"id":c["id"],"ref":c["ref"],"pattern":c["pattern"],"nodes":nodes,"legs":legs,"all_legs_accepted":all(x["accepted_partial_candidate"] for x in legs),"complete_route":False})
    summary={"corridors":len(reports),"leg_count":sum(len(r["legs"]) for r in reports),"accepted_legs":sum(l["accepted_partial_candidate"] for r in reports for l in r["legs"]),"complete_corridors":sum(r["all_legs_accepted"] for r in reports),"complete_routes":0,"endpoint_access_failure":abort,"limitations":"Partial research corridors only. No final shape, stops or schedules. Street coverage and direction checked against router output, not proof of actual bus operation."}
    save(a.out/"corridor-review.json",reports);save(a.out/"partial-candidates.geojson",{"type":"FeatureCollection","features":features});save(a.out/"summary.json",summary)
    print("TPC_PARTIAL_ROUTING",json.dumps(summary),flush=True)
    for r in reports:print("TPC_CORRIDOR",json.dumps(r,ensure_ascii=False),flush=True)
    if abort:raise SystemExit(1)
if __name__=="__main__":main()
