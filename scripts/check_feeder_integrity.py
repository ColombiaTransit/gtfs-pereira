"""Validate generated GTFS integrity and unchanged RT identities; report remaining anomalies."""
import argparse,csv,io,json,math,zipfile
from collections import defaultdict,Counter
from pathlib import Path

def check(condition,message):
    if not condition:raise ValueError(message)
def seconds(t):
    h,m,s=map(int,t.split(":"));check(h>=0 and 0<=m<60 and 0<=s<60,"Invalid time")
    return h*3600+m*60+s
def group(rows,key):
    result=defaultdict(list)
    for r in rows:result[r[key]].append(r)
    return result
def index(rows,key):
    result={r[key]:r for r in rows}
    check(len(result)==len(rows),f"Duplicate key {key}")
    return result
def main():
    p=argparse.ArgumentParser()
    p.add_argument("--draft",type=Path,required=True);p.add_argument("--baseline",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=True)
    def read(p):return json.loads(p.read_text())
    def load(folder):
        with zipfile.ZipFile(folder/"pereira-feeders-research.zip") as z:
            return {n:list(csv.DictReader(io.StringIO(z.read(n).decode("utf-8-sig")))) for n in z.namelist()}
    t=load(a.draft);old=load(a.baseline)
    r=index(t["routes.txt"],"route_id");s=index(t["stops.txt"],"stop_id");tr=index(t["trips.txt"],"trip_id");cal=index(t["calendar.txt"],"service_id")
    shp=group(t["shapes.txt"],"shape_id");st=group(t["stop_times.txt"],"trip_id");freq=group(t["frequencies.txt"],"trip_id")
    for name,key in (("routes.txt","route_id"),("stops.txt","stop_id"),("trips.txt","trip_id"),("calendar.txt","service_id"),("shapes.txt","shape_id")):
        check({x[key] for x in t[name]}=={x[key] for x in old[name]},f"Static identity changed {name}")
    check(set(tr)==set(st)==set(freq),"Trip tables differ")
    gaps=[];no_dist=[]
    for tid,trip in tr.items():
        check(trip["route_id"] in r and trip["service_id"] in cal and trip["shape_id"] in shp,"Broken trip FK")
        times=st[tid];check([int(x["stop_sequence"]) for x in times]==list(range(1,len(times)+1)),"Bad stop sequence")
        check(all(x["stop_id"] in s for x in times),"Broken stop FK")
        check(seconds(times[0]["arrival_time"])==0,"Frequency template not anchored")
        check(all(seconds(x["arrival_time"])<=seconds(x["departure_time"]) for x in times),"Departure before arrival")
        check(all(seconds(x["departure_time"])<=seconds(y["arrival_time"]) for x,y in zip(times,times[1:])),"Time reversal")
        block=sorted(freq[tid],key=lambda x:seconds(x["start_time"]))
        check(all(seconds(x["start_time"])<seconds(x["end_time"]) and int(x["headway_secs"])>0 and x["exact_times"]=="0" for x in block),"Bad frequency")
        check(all(seconds(x["end_time"])<=seconds(y["start_time"]) for x,y in zip(block,block[1:])),"Overlapping frequency blocks")
        d=[x.get("shape_dist_traveled","") for x in times]
        if all(d):
            nums=list(map(float,d));check(all(b>a for a,b in zip(nums,nums[1:])),"Nonincreasing stop distance")
            check(nums[0]>=0 and nums[-1]<=float(shp[trip["shape_id"]][-1]["shape_dist_traveled"])+.002,"Stop distance beyond shape")
        else:
            check(not any(d),"Partial shape distance values")
            no_dist.append(tid)
        if tid.endswith(":weekday"):
            for x,y in zip(times,times[1:]):
                secs=seconds(y["arrival_time"])-seconds(x["departure_time"])
                if secs>=300:gaps.append({"route_ref":r[trip["route_id"]]["route_short_name"],"trip_id":tid,"from_sequence":int(x["stop_sequence"]),"to_sequence":int(y["stop_sequence"]),"from_stop":s[x["stop_id"]]["stop_name"],"to_stop":s[y["stop_id"]]["stop_name"],"estimated_seconds":secs})
    for sid,rows in shp.items():
        check([int(x["shape_pt_sequence"]) for x in rows]==list(range(1,len(rows)+1)),"Bad shape sequence")
        d=[float(x["shape_dist_traveled"]) for x in rows]
        check(d[0]==0 and all(b>a for a,b in zip(d,d[1:])),"Bad shape distances")
    m=read(a.draft/"rt-identity-map.json");before=read(a.baseline/"rt-identity-map.json")
    check(m["patterns"]==before["patterns"],"RT occurrence mapping changed")
    used=set()
    for pattern in m["patterns"]:
        expected=sorted((int(x["gtfs_stop_sequence"]),x["gtfs_stop_id"]) for x in pattern["stop_occurrences"] if x["gtfs_stop_sequence"] is not None)
        for tid in pattern["trips_by_day_type"].values():
            check(tid in tr and tid not in used,"Invalid RT trip")
            used.add(tid)
            check(expected==[(int(x["stop_sequence"]),x["stop_id"]) for x in st[tid]],"RT sequence mismatch")
    check(used==set(tr),"Unmapped trips")
    coords=group([dict(x,coordinate_key=x["stop_lat"]+","+x["stop_lon"]) for x in s.values()],"coordinate_key")
    duplicates=[[x["stop_id"] for x in rows] for rows in coords.values() if len(rows)>1]
    diagnostic=read(a.draft/"geometry-and-timing-provenance.json")
    summary={"route_count":len(r),"stop_count":len(s),"trip_count":len(tr),"shape_count":len(shp),"rt_mapping_unchanged":True,"stop_distance_available_trips":len(tr)-len(no_dist),"stop_distance_omitted_trips":no_dist,"coincident_source_stop_ids":duplicates,"stop_offset_exceptions":[{"journey_id":x["source_journey_id"],"max_offset_m":x["max_projected_offset_m"]} for x in diagnostic if x["max_projected_offset_m"]>50],"length_review_patterns":[x["source_journey_id"] for x in diagnostic if x["length_review"]],"estimated_interstop_time_over_5min_count":len(gaps),"limitations":"Custom checks, not MobilityData results. Estimated times, source identity duplicates and residual geometry are retained for review."}
    (a.out/"integrity-summary.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2))
    (a.out/"long-interstop-candidates.json").write_text(json.dumps(sorted(gaps,key=lambda x:-x["estimated_seconds"]),ensure_ascii=False,indent=2))
    print("FEEDER_INTEGRITY_SUMMARY",json.dumps(summary,ensure_ascii=False),flush=True)
if __name__=="__main__":main()
