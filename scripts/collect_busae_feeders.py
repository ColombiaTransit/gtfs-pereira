"""Download published feeder patterns from explicit Busae catalogue IDs, serially."""
import argparse, datetime, hashlib, json, math
from pathlib import Path
from probe_busae_public import Probe, AccessDenied, intid, save

CAT_SHA="932d77df6de0f9820b55d01a27a58b82ee8aa0996d1421ec8f242fa32c340d55"
# Explicit identity mappings from returned catalogue names, not generated IDs.
KNOWN={5628:"C4",5629:"C5",5630:"C6",5631:"C7",5632:"C8",5633:"C9",5634:"C10",5635:"C11",5636:"C12",5637:"C13",5638:"C14",5639:"C15",5640:"C16",5641:"C17",5642:"C18",7986:"C19",5644:"C20",5645:"C21",5646:"C22",5647:"C23",5648:"C24",5649:"C25",5650:"C26",5651:"C27",5652:"C28",5664:"D4",5665:"D5",5666:"D6",5667:"D7",5668:"D8",5669:"D9",5670:"D10",5671:"D11",5672:"D12",5673:"D13",5674:"D14",5675:"D15",5676:"D16",7984:"D17"}
EXTRA={5654,5659,5660,5661,5662,7982,7983}
def decode(s):
    i=lat=lon=0;points=[]
    while i<len(s):
        vals=[]
        for _ in range(2):
            x=shift=0
            while True:
                if i>=len(s) or shift>35:raise ValueError("Invalid polyline")
                b=ord(s[i])-63;i+=1
                if not 0<=b<=63:raise ValueError("Invalid polyline character")
                x|=(b&31)<<shift;shift+=5
                if b<32:break
            vals.append(~(x>>1) if x&1 else x>>1)
        lat+=vals[0];lon+=vals[1]
        if not (-90<=lat/1e5<=90 and -180<=lon/1e5<=180):raise ValueError("Invalid coordinate")
        points.append((lon/1e5,lat/1e5))
    return points
def xy(p):return (p[0]*110800,p[1]*111195)
def measure(stops,shape):
    if not isinstance(stops,list) or not stops:return {"valid_stop_sequence":False}
    seq=[int(s["sequance"]) for s in stops]
    valid=seq==list(range(1,len(seq)+1)) and all(intid(s["stop_id"]) for s in stops)
    report={"stop_occurrences":len(stops),"unique_stop_ids":len({str(s["stop_id"]) for s in stops}),"valid_stop_sequence":bool(valid)}
    if not isinstance(shape,dict):return report
    poly=shape.get("polyline")
    if isinstance(poly,str):poly=[poly]
    if not isinstance(poly,list) or not poly:return report
    paths=[list(map(xy,decode(s))) for s in poly]
    segs=[(a,b) for path in paths for a,b in zip(path,path[1:]) if a!=b]
    if not segs:return report
    def offset(s):
        x,y=xy((float(s["longitude"]),float(s["latitude"])))
        best=math.inf
        for a,b in segs:
            dx=b[0]-a[0];dy=b[1]-a[1]
            t=max(0,min(1,((x-a[0])*dx+(y-a[1])*dy)/(dx*dx+dy*dy)))
            best=min(best,math.hypot(x-a[0]-t*dx,y-a[1]-t*dy))
        return best
    offsets=[offset(s) for s in stops]
    report.update(shape_points=sum(map(len,paths)),shape_length_m=round(sum(math.dist(a,b) for a,b in segs),1),max_stop_offset_m=round(max(offsets),1),stops_over_30m=sum(v>30 for v in offsets),last_route_update=shape.get("last_route_update"),polyline_parts=len(paths))
    return report
def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--catalogue",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    raw=args.catalogue.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=CAT_SHA:raise ValueError("Unexpected catalogue")
    company=json.loads(raw)["data"][0]
    assert company["company_id"]=="4257"
    catalogue={intid(l["id"]):l for l in company["lines"]}
    assert len(catalogue)==56 and (set(KNOWN)|EXTRA)<=catalogue.keys()
    probe=Probe(args.out);records=[];blocked=False;consecutive_errors=0
    date=datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=-5))).date().isoformat()
    try:
        # Only one request at a time, documented read-only endpoints and actual returned IDs.
        for lid in list(KNOWN)+sorted(EXTRA):
            row={"line_id":lid,"ref":KNOWN.get(lid),"name":catalogue[lid]["line_name"],"scope":"baseline" if lid in KNOWN else "additional_unverified","journeys":[]}
            records.append(row)
            result=probe.call(f"{lid}-timing","line/get-line-timing",{"line_id":lid,"device_date":date,"lang":"es"})
            data=result.get("data") if isinstance(result,dict) else None
            if not isinstance(data,list):
                row["status"]="timing_unavailable"
                consecutive_errors+=1
                if consecutive_errors>=3:
                    row["status"]="stopped_after_three_unavailable_lines"
                    break
                continue
            consecutive_errors=0;seen=set()
            for j in data:
                jid=intid(j.get("journey_id"))
                if not jid or jid in seen:continue
                seen.add(jid)
                if len(seen)>20:
                    row["status"]="unexpected_journey_count_review"
                    break
                info={"journey_id":jid,"name":j.get("journey_name"),"weekdays":j.get("working_weekdays"),"schedule_time_type":j.get("schedule_time_type"),"schedule_rows":len(j.get("schedule_time") or []),"nonzero_time_controls":sum(str(t.get("stop_time","")) not in ("","0","00:00","00:00:00","None") for t in (j.get("time_control") or []))}
                row["journeys"].append(info)
                stops=probe.call(f"{lid}-{jid}-stops","stops/stops-journey",{"line_id":lid,"journey_id":jid})
                if stops is None:
                    info["status"]="stops_unavailable"
                    continue
                shape=probe.call(f"{lid}-{jid}-shape","line/journey-polyline-v2",{"line_id":lid,"journey_id":jid})
                try:info.update(measure(stops.get("data"),shape.get("data") if isinstance(shape,dict) else None))
                except (KeyError,ValueError,TypeError) as e:info["validation_error"]=type(e).__name__
                if "shape_points" not in info:info["status"]="shape_unavailable_or_unparsed"
            row.setdefault("status","reviewed" if seen else "no_journeys")
            save(args.out/"feeder-report.json",records)
            print("BUSAE_FEEDER",json.dumps(row,ensure_ascii=False),flush=True)
    except AccessDenied:
        blocked=True
        print("BUSAE_ACCESS_BLOCKED: stop entire acquisition; no alternate access attempted",flush=True)
    finally:
        save(args.out/"feeder-report.json",records)
        journeys=[j for r in records for j in r["journeys"]]
        summary={"expected_lines":46,"attempted_lines":len(records),"baseline_lines_with_journeys":sum(r["scope"]=="baseline" and bool(r["journeys"]) for r in records),"additional_lines_with_journeys":sum(r["scope"]!="baseline" and bool(r["journeys"]) for r in records),"journeys":len(journeys),"valid_stop_sequences":sum(bool(j.get("valid_stop_sequence")) for j in journeys),"decoded_shapes":sum("shape_points" in j for j in journeys),"schedule_nonempty":sum(j["schedule_rows"]>0 for j in journeys),"journeys_with_nonzero_controls":sum(j["nonzero_time_controls"]>0 for j in journeys),"access_blocked":blocked,"date_requested":date,"limitations":"Source patterns, not verified current operation or redistribution permission; no inferred headways, no GTFS generated."}
        save(args.out/"feeder-summary.json",summary)
        print("BUSAE_FEEDER_SUMMARY",json.dumps(summary),flush=True)
if __name__=="__main__":main()
