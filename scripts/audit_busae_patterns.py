"""Offline audit of captured Busae patterns. No network, shape reconstruction or schedule inference."""
import argparse, json, math, re
from collections import Counter
from pathlib import Path
from collect_busae_feeders import decode, xy

def geometry(shape):
    poly=shape.get("polyline")
    if isinstance(poly,str):poly=[poly]
    if poly:return "polyline",[decode(p) for p in poly]
    geo=shape.get("geojson")
    if isinstance(geo,str):geo=json.loads(geo)
    if not geo:return "missing",[]
    if geo.get("type")!="FeatureCollection":raise ValueError("Unexpected GeoJSON type")
    paths=[]
    for f in geo.get("features",[]):
        g=f["geometry"]
        if g["type"]=="LineString":paths.append(g["coordinates"])
        elif g["type"]=="MultiLineString":paths.extend(g["coordinates"])
        else:raise ValueError("Unexpected geometry type")
    for p in paths:
        if len(p)<2 or any(len(c)<2 or not (-180<=c[0]<=180 and -90<=c[1]<=90) for c in p):raise ValueError("Invalid source geometry")
    return ("geojson",paths) if paths else ("missing",[])

def segment_list(paths):
    segments=[];chain=0.
    for path in paths:
        points=[xy(p) for p in path]
        for a,b in zip(points,points[1:]):
            length=math.dist(a,b)
            if length:
                segments.append((a,b,length,chain));chain+=length
    return segments,chain

def project_order(stops,paths,limit=50):
    segs,length=segment_list(paths)
    if not segs:raise ValueError("No nonzero geometry segments")
    previous=-1.;feasible=True;offsets=[]
    for stop in stops:
        x,y=xy((float(stop["longitude"]),float(stop["latitude"])))
        best=math.inf;earliest=math.inf
        for a,b,d,chain in segs:
            dx=b[0]-a[0];dy=b[1]-a[1]
            t=max(0,min(1,((x-a[0])*dx+(y-a[1])*dy)/d**2))
            offset=math.hypot(x-a[0]-t*dx,y-a[1]-t*dy);along=chain+t*d
            best=min(best,offset)
            if offset<=limit and along>=previous-.01:earliest=min(earliest,along)
        offsets.append({"stop_id":str(stop["stop_id"]),"name":stop["stop_name"],"offset_m":round(best,2)})
        if math.isinf(earliest):feasible=False
        previous=earliest
    return {"length_m":round(length,1),"shape_points":sum(map(len,paths)),"max_stop_offset_m":max(o["offset_m"] for o in offsets),"offsets_over_30m":[o for o in offsets if o["offset_m"]>30],"monotone_projection_within_50m":feasible}

def control_min(value):
    v=str(value)
    if v=="0":return 0
    if not re.fullmatch(r"\d{1,2}:[0-5]\d",v):return None
    h,m=map(int,v.split(":"));return 60*h+m

def controls(stops,timing):
    c=timing.get("time_control") or []
    vals=[control_min(x.get("stop_time")) for x in c]
    positive=sum(v is not None and v>0 for v in vals)
    complete=bool(vals and len(vals)==len(stops) and vals[0]==0 and positive==len(stops)-1 and all(v is not None for v in vals) and all(a<=b for a,b in zip(vals,vals[1:])) and all(str(a["stop_id"])==str(b["stop_id"]) for a,b in zip(c,stops)))
    return {"positive_controls":positive,"complete_ordered_control_candidate":complete,"last_control_minutes":vals[-1] if vals else None,"schedule_rows":len(timing.get("schedule_time") or [])}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--source",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    def read(name):return json.loads((a.source/name).read_text())
    rows=read("feeder-report.json");out=[];ids=set();baseline=set();counts=Counter()
    for r in rows:
        timing={str(t["journey_id"]):t for t in read(f"{r['line_id']}-timing.json")["data"]}
        for j in r["journeys"]:
            jid=j["journey_id"];prefix=f"{r['line_id']}-{jid}"
            stops=read(prefix+"-stops.json")["data"];shape=read(prefix+"-shape.json")["data"]
            assert [int(s["sequance"]) for s in stops]==list(range(1,len(stops)+1))
            ids.update(str(s["stop_id"]) for s in stops)
            if r["scope"]=="baseline":baseline.update(str(s["stop_id"]) for s in stops)
            counts[r["scope"]]+=len(stops)
            fmt,paths=geometry(shape)
            item={"ref":r["ref"],"name":r["name"],"journey_id":jid,"scope":r["scope"],"stop_occurrences":len(stops),"format":fmt,**controls(stops,timing[str(jid)])}
            if paths:item.update(project_order(stops,paths))
            out.append(item)
            print("BUSAE_OFFLINE_PATTERN",json.dumps(item,ensure_ascii=False),flush=True)
    summary={"patterns":len(out),"formats":dict(Counter(r["format"] for r in out)),"baseline_formats":dict(Counter(r["format"] for r in out if r["scope"]=="baseline")),"stop_occurrences":dict(counts),"unique_stop_ids":len(ids),"baseline_unique_stop_ids":len(baseline),"missing_shapes":[[r["ref"],r["journey_id"]] for r in out if r["format"]=="missing"],"order_review":[[r["ref"],r["journey_id"]] for r in out if r["format"]!="missing" and not r["monotone_projection_within_50m"]],"complete_control_candidates":[[r["ref"],r["journey_id"],r["last_control_minutes"]] for r in out if r["complete_ordered_control_candidate"]],"patterns_with_schedules":sum(r["schedule_rows"]>0 for r in out),"limitations":"Geometric tolerance is a screening heuristic; zero controls beyond first stop treated as unknown; timing semantics not validated. No publication or inferred schedules."}
    (a.out/"report.json").write_text(json.dumps(out,ensure_ascii=False,indent=2))
    (a.out/"summary.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2))
    print("BUSAE_OFFLINE_SUMMARY",json.dumps(summary,ensure_ascii=False),flush=True)
if __name__=="__main__":main()
