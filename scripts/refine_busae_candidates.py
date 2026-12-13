"""Document evidence-backed stop pattern candidates and audit timing semantics offline."""
import argparse, json, math
from collections import Counter
from pathlib import Path
from audit_busae_patterns import geometry, control_min
from review_busae_directions import inspect, PROPOSALS, stop_point, source_segments
from collect_busae_feeders import xy

ORDERS={9275:PROPOSALS[9275],9299:PROPOSALS[9299],9281:[*range(1,21),23]}
def near_side(point,path):
    x,y=xy(point);best=None
    for i,a,b,d,chain in source_segments(path)[0]:
        dx=b[0]-a[0];dy=b[1]-a[1]
        t=max(0,min(1,((x-a[0])*dx+(y-a[1])*dy)/d**2))
        off=math.hypot(x-a[0]-t*dx,y-a[1]-t*dy)
        row=(off,chain+t*d,(dx*(y-a[1])-dy*(x-a[0]))/d)
        if best is None or row<best:best=row
    return dict(zip(("offset_m","chainage_m","signed_left_m"),map(lambda v:round(v,2),best)))
def timing_class(controls):
    vals=[control_min(s.get("stop_time")) for s in controls]
    positives=[v for v in vals if v is not None and v>0]
    if not positives:return "no_positive_controls"
    if any(a>b for a,b in zip(positives,positives[1:])):return "nonmonotone_positive_controls"
    return "monotone_positive_controls"
def main():
    p=argparse.ArgumentParser()
    p.add_argument("--source",type=Path,required=True)
    p.add_argument("--directions",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    def read(n):return json.loads((a.source/n).read_text())
    def save(n,v):(a.out/n).write_text(json.dumps(v,ensure_ascii=False,indent=2))
    directions={f["properties"]["journey_id"]:f["geometry"]["coordinates"] for f in json.loads((a.directions/"direction-candidates.geojson").read_text())["features"]}
    timing_rows=[];candidates=[];features=[];sides=[]
    for line in read("feeder-report.json"):
        timings={int(t["journey_id"]):t for t in read(f"{line['line_id']}-timing.json")["data"]}
        for j in line["journeys"]:
            jid=j["journey_id"];prefix=f"{line['line_id']}-{jid}"
            stops=read(prefix+"-stops.json")["data"];controls=timings[jid].get("time_control") or []
            order=ORDERS.get(jid,list(range(1,len(stops)+1)))
            if jid in ORDERS:
                fmt,paths=geometry(read(prefix+"-shape.json")["data"])
                chosen=[stops[i-1] for i in order]
                rep,shape=inspect(paths[0],chosen,fmt)
                if shape is None:raise ValueError(f"Unusable candidate {jid}")
                omitted=[s for i,s in enumerate(stops,1) if i not in order]
                candidates.append({"journey_id":jid,"ref":line["ref"],"status":"candidate_not_published","original_sequences":order,"omitted_occurrences":omitted,"stops":[{**s,"original_sequence":s["sequance"],"candidate_sequence":i} for i,s in enumerate(chosen,1)],"geometry_diagnostic":rep})
                features.append({"type":"Feature","properties":{"journey_id":jid,"status":"candidate_not_published"},"geometry":{"type":"LineString","coordinates":shape}})
                if jid==9281:
                    for s in stops:
                        if int(s["stop_id"]) in {19392,19324,19325}:
                            sides.append({"stop_id":s["stop_id"],"name":s["stop_name"],"outbound":near_side(stop_point(s),directions[9831]),"return":near_side(stop_point(s),shape)})
            aligned=bool(len(controls)==len(stops) and all(str(c["stop_id"])==str(s["stop_id"]) for c,s in zip(controls,stops)))
            corrected=[controls[i-1] for i in order] if aligned else []
            timing_rows.append({"journey_id":jid,"ref":line["ref"],"original_class":timing_class(controls),"candidate_class":timing_class(corrected) if aligned else "unaligned_control_ids","first_control":corrected[0].get("stop_time") if corrected else None,"last_control":corrected[-1].get("stop_time") if corrected else None,"aligned":aligned,"schedule_rows":len(timings[jid].get("schedule_time") or []),"positive_controls":sum((control_min(s.get("stop_time")) or 0)>0 for s in corrected)})
    save("stop-pattern-candidates.json",candidates)
    save("candidate-shapes.geojson",{"type":"FeatureCollection","features":features})
    save("c24-side-diagnostics.json",sides)
    save("timing-audit.json",timing_rows)
    summary={"patterns":len(timing_rows),"candidate_patterns":len(candidates),"original_time_classes":dict(Counter(r["original_class"] for r in timing_rows)),"candidate_time_classes":dict(Counter(r["candidate_class"] for r in timing_rows)),"schedule_nonempty":sum(r["schedule_rows"]>0 for r in timing_rows),"unresolved_geometry":[9307],"limitations":"No approval of stop omissions or service times implied. Signed side is a geometric diagnostic, not legal boarding evidence. Original source retained."}
    save("summary.json",summary)
    print("BUSAE_REFINEMENT",json.dumps(summary,ensure_ascii=False),flush=True)
    print("BUSAE_C24_SIDES",json.dumps(sides,ensure_ascii=False),flush=True)
if __name__=="__main__":main()
