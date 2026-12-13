"""Build a research-only feeder GTFS with a persistent source-to-GTFS RT contract.

Inputs are pinned offline research artifacts. No realtime requests or public release.
"""
import argparse,csv,datetime as dt,json,math,zipfile
from collections import defaultdict
from pathlib import Path
from review_busae_directions import ordered,source_segments
from feeder_display_names import display_name

AGENCY_ID="megabus"
NS="busae:4257"
DAYS=("weekday","saturday","sunday_holiday")
SPEED_KMH=18
# Explicitly reviewed first/last stops, not misleading source journey names or row order.
# 0 = away from interchange/local terminal; 1 = toward it.
DIRECTIONS={
    9261:0,9816:1,9262:1,9815:0,9263:1,9821:0,9264:1,9822:0,
    9265:1,9847:0,9266:1,9846:0,9267:1,9813:0,9268:1,9845:0,
    9269:1,9844:0,9270:1,9843:0,9271:1,9820:0,9272:1,9842:0,
    9273:1,9819:0,9274:1,9841:0,9275:1,9829:0,9797:1,9823:0,
    9277:1,9814:0,9278:1,9818:0,9279:1,9817:0,9280:1,9840:0,
    9281:1,9831:0,9282:1,9839:0,9283:1,9838:0,9284:1,9837:0,
    9285:1,9830:0,9297:1,9804:0,9298:1,9806:0,9299:1,9807:0,
    9300:1,9805:0,9301:1,9808:0,9302:1,9809:0,9303:1,9828:0,
    9304:1,9811:0,9305:1,9812:0,9306:1,9810:0,9307:1,9826:0,
    9308:1,9825:0,9309:1,9802:0,9795:1,9803:0,
}

def source_id(value):
    if isinstance(value,bool) or not str(value).isdigit() or int(value)<=0:
        raise ValueError(f"Invalid source ID: {value!r}")
    return str(int(value))

def route_id(value):return f"{NS}:line:{source_id(value)}"
def stop_id(value):return f"{NS}:stop:{source_id(value)}"
def shape_id(value):return f"{NS}:journey:{source_id(value)}"
def service_id(day):
    if day not in DAYS:raise ValueError("Unknown day type")
    return "megabus:"+day
def trip_id(value,day):
    service_id(day)
    return f"{NS}:trip:{source_id(value)}:{day}"

def clock(seconds):
    if seconds<0:raise ValueError("Negative offset")
    h,r=divmod(int(seconds),3600);m,s=divmod(r,60)
    return f"{h:02d}:{m:02d}:{s:02d}"
def parse_time(value):
    h,m,s=map(int,value.split(":"))
    if h<0 or not 0<=m<60 or not 0<=s<60:raise ValueError("Bad GTFS time")
    return h*3600+m*60+s

def stop_projection(path,stops,jid):
    tolerance=100 if jid==9307 else 50
    hits,failed=ordered(path,stops,tolerance)
    if hits is None:raise ValueError(f"Stop projection failed for {jid}, sequence {failed}")
    times=[]
    for hit in hits:
        sec=round(max(0,hit[1]-hits[0][1])*3.6/SPEED_KMH)
        times.append(max(sec,times[-1]+1) if times else 0)
    chainages=[round(h[1],3) for h in hits]
    # Distances must increase along a trip. If tied, omit this optional field
    # rather than inventing different stop positions.
    if any(b<=a for a,b in zip(chainages,chainages[1:])):chainages=[None]*len(hits)
    return times,round(max(h[0] for h in hits),2),chainages

def stop_offsets(path,stops,jid):
    times,offset,_=stop_projection(path,stops,jid)
    return times,offset

def occurrence_map(original,order):
    if len(set(order))!=len(order) or not set(order)<=set(range(1,len(original)+1)):
        raise ValueError("Invalid candidate stop order")
    dest={n:i for i,n in enumerate(order,1)}
    if [int(s["sequance"]) for s in original]!=list(range(1,len(original)+1)):
        raise ValueError("Original source sequence changed")
    return [{"source_stop_id":source_id(s["stop_id"]),"source_sequence":n,"gtfs_stop_id":stop_id(s["stop_id"]),"gtfs_stop_sequence":dest.get(n),"status":"included" if n in dest else "omitted_in_unapproved_candidate"} for n,s in enumerate(original,1)]

def calendar_tables(start,end,public_holidays):
    if end<start:raise ValueError("Inverted feed dates")
    date=lambda d:d.strftime("%Y%m%d")
    days=("monday","tuesday","wednesday","thursday","friday","saturday","sunday")
    masks=((1,1,1,1,1,0,0),(0,0,0,0,0,1,0),(0,0,0,0,0,0,1))
    rows=[{"service_id":service_id(k),**dict(zip(days,mask)),"start_date":date(start),"end_date":date(end)} for k,mask in zip(DAYS,masks)]
    exceptions=[]
    for d in sorted(set(public_holidays)):
        if not start<=d<=end or d.weekday()==6:continue
        normal="saturday" if d.weekday()==5 else "weekday"
        exceptions.extend([{"service_id":service_id(normal),"date":date(d),"exception_type":2},{"service_id":service_id("sunday_holiday"),"date":date(d),"exception_type":1}])
    return rows,exceptions

def write_table(directory,name,rows):
    if not rows:raise ValueError(f"Empty required table {name}")
    with (directory/name).open("w",encoding="utf-8",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]))
        writer.writeheader();writer.writerows(rows)

def build(busae,evidence,plan,out,start,end,version,scenario):
    import holidays
    def read(path):return json.loads(path.read_text())
    out.mkdir(parents=True,exist_ok=True)
    static=out/"static";static.mkdir(exist_ok=True)
    catalogue=read(busae/"feeder-report.json")
    patterns={int(p["journey_id"]):p for p in read(evidence/"pattern-evidence.json")}
    shapes={int(f["properties"]["journey_id"]):f for f in read(evidence/"geometry-candidates.geojson")["features"]}
    route_evidence={int(r["line_id"]):r for r in read(evidence/"service-evidence.json")}
    plan_rows=read(plan/"frequency-block-candidates.json")
    service_blocks=defaultdict(list)
    for r in plan_rows:
        if r["scenario"]==scenario:service_blocks[(int(r["line_id"]),r["day_type"])].append(r)
    if len(service_blocks)!=39*3:raise ValueError("Unexpected route/day scope in frequency plan")
    public_holidays=holidays.country_holidays("CO",years=range(start.year,end.year+1))
    cal,exceptions=calendar_tables(start,end,public_holidays)
    routes=[];trips=[];frequencies=[];stop_times=[];shape_rows=[];stops={};mapping=[];diagnostics=[];excluded=[];original_names={"routes":{},"stops":{}}
    for line in sorted(catalogue,key=lambda x:int(x["line_id"])):
        lid=int(line["line_id"]);rid=route_id(lid)
        if line["scope"]!="baseline":
            excluded.append({"source_line_id":lid,"reserved_route_id":rid,"source_journey_ids":[j["journey_id"] for j in line["journeys"]],"status":"not_in_draft"})
            continue
        original_names["routes"][rid]=line["name"]
        routes.append({"route_id":rid,"agency_id":AGENCY_ID,"route_short_name":line["ref"],"route_long_name":display_name(line["name"]),"route_type":3})
        if {DIRECTIONS[int(j["journey_id"])] for j in line["journeys"]}!={0,1}:raise ValueError("Direction registry mismatch")
        for j in sorted(line["journeys"],key=lambda v:int(v["journey_id"])):
            jid=int(j["journey_id"]);direction=DIRECTIONS[jid]
            original=read(busae/f"{lid}-{jid}-stops.json")["data"]
            pat=patterns[jid]
            if int(pat["line_id"])!=lid:raise ValueError("Journey line identity mismatch")
            order=pat["candidate_stop_order"];seqmap=occurrence_map(original,order)
            chosen=[original[i-1] for i in order]
            f=shapes[jid];path=f["geometry"]["coordinates"]
            # Drop exact consecutive duplicate shape vertices only.
            path=[p for i,p in enumerate(path) if i==0 or p!=path[i-1]]
            if len(path)<2:raise ValueError("Degenerate shape")
            times,max_offset,chainages=stop_projection(path,chosen,jid)
            sid_shape=shape_id(jid)
            segs,total=source_segments(path)
            if len(segs)!=len(path)-1:raise ValueError("Unexpected zero-length segment")
            distances=[0.]+[round(seg[4]+seg[3],3) for seg in segs]
            for i,((lon,lat),dist) in enumerate(zip(path,distances),1):
                shape_rows.append({"shape_id":sid_shape,"shape_pt_lat":lat,"shape_pt_lon":lon,"shape_pt_sequence":i,"shape_dist_traveled":dist})
            for s in chosen:
                sid=stop_id(s["stop_id"])
                if sid in original_names["stops"] and original_names["stops"][sid]!=s["stop_name"]:raise ValueError(f"Conflicting original stop name {sid}")
                original_names["stops"][sid]=s["stop_name"]
                item={"stop_id":sid,"stop_code":s.get("stop_code",""),"stop_name":display_name(s["stop_name"]),"stop_lat":float(s["latitude"]),"stop_lon":float(s["longitude"]),"location_type":0}
                if sid in stops and stops[sid]!=item:raise ValueError(f"Conflicting source stop {sid}; review, do not merge")
                stops[sid]=item
            entry={"source_company_id":4257,"source_line_id":lid,"source_journey_id":jid,"route_id":rid,"shape_id":sid_shape,"direction_id":direction,"trips_by_day_type":{},"stop_occurrences":seqmap}
            mapping.append(entry)
            re=route_evidence[lid]
            diagnostics.append({"route_id":rid,"source_journey_id":jid,"geometry_status":f["properties"]["status"],"geometry_source":f["properties"]["source"],"max_projected_offset_m":max_offset,"shape_dist_traveled_available":chainages[0] is not None,"estimated_duration_seconds":times[-1],"source_timing_evidence":pat["timing_evidence"],"length_review":re["length_review"],"d14_geometry_exception":re["d14_geometry_exception"],"stop_order_candidate_pending":re["stop_order_candidate_pending"],"time_estimate_basis":"18 km/h along monotone projected shape chainage, not observed"})
            for day in DAYS:
                tid=trip_id(jid,day);entry["trips_by_day_type"][day]=tid
                trips.append({"route_id":rid,"service_id":service_id(day),"trip_id":tid,"trip_headsign":display_name(line["name"] if direction==0 else chosen[-1]["stop_name"]),"direction_id":direction,"shape_id":sid_shape})
                for n,(s,t,dist) in enumerate(zip(chosen,times,chainages),1):
                    stop_times.append({"trip_id":tid,"arrival_time":clock(t),"departure_time":clock(t),"stop_id":stop_id(s["stop_id"]),"stop_sequence":n,"timepoint":0,"shape_dist_traveled":dist if dist is not None else ""})
                previous_end=-1
                for block in sorted(service_blocks[(lid,day)],key=lambda b:parse_time(b["start_time"])):
                    a,b=parse_time(block["start_time"]),parse_time(block["end_time"])
                    if a<previous_end or b<=a or int(block["headway_secs"])<=0 or int(block["exact_times"])!=0:
                        raise ValueError("Invalid or overlapping frequency blocks")
                    previous_end=b
                    frequencies.append({"trip_id":tid,"start_time":block["start_time"],"end_time":block["end_time"],"headway_secs":block["headway_secs"],"exact_times":0})
    assert len(routes)==39 and len(mapping)==78 and len(trips)==234
    assert {m["source_journey_id"] for m in mapping}==set(DIRECTIONS)
    assert len({t["trip_id"] for t in trips})==len(trips)
    write_table(static,"agency.txt",[{"agency_id":AGENCY_ID,"agency_name":"Megabús","agency_url":"https://megabus.gov.co/","agency_timezone":"America/Bogota","agency_lang":"es"}])
    write_table(static,"routes.txt",routes)
    write_table(static,"stops.txt",list(stops.values()))
    write_table(static,"trips.txt",trips)
    write_table(static,"stop_times.txt",stop_times)
    write_table(static,"shapes.txt",shape_rows)
    write_table(static,"frequencies.txt",frequencies)
    write_table(static,"calendar.txt",cal)
    if exceptions:write_table(static,"calendar_dates.txt",exceptions)
    write_table(static,"feed_info.txt",[{"feed_publisher_name":"ColombiaTransit (research draft)","feed_publisher_url":"https://github.com/ColombiaTransit/gtfs-pereira","feed_contact_url":"https://github.com/ColombiaTransit/gtfs-pereira/issues","feed_lang":"es","feed_start_date":start.strftime("%Y%m%d"),"feed_end_date":end.strftime("%Y%m%d"),"feed_version":version}])
    with zipfile.ZipFile(out/"pereira-feeders-research.zip","w",compression=zipfile.ZIP_DEFLATED) as z:
        for f in sorted(static.glob("*.txt")):z.write(f,f.name)
    def save(name,obj):(out/name).write_text(json.dumps(obj,ensure_ascii=False,indent=2))
    save("rt-identity-map.json",{"schema_version":1,"feed_version":version,"scenario":scenario,"timezone":"America/Bogota","source_company_id":4257,"service_day_types":{d:service_id(d) for d in DAYS},"frequency_trip_relationship":"UNSCHEDULED","frequency_trip_instance_key":["trip_id","start_date","start_time"],"patterns":mapping,"reserved_not_in_feed":excluded})
    save("source-display-names.json",original_names)
    save("geometry-and-timing-provenance.json",diagnostics)
    summary={"status":"research_only_not_for_release","scenario":scenario,"feed_version":version,"routes":len(routes),"stops":len(stops),"patterns":len(mapping),"trips":len(trips),"frequency_rows":len(frequencies),"stop_time_rows":len(stop_times),"calendar_exceptions":len(exceptions),"rt_mapping_patterns":len(mapping),"excluded_additional_lines":len(excluded),"limitations":"Nominal external windows and estimated frequencies applied to both directions by assumption. Stop times estimated from geometry at 18 km/h, timepoint=0, no observed departures. Geometry and stop-order candidates not approved, including D14. Actual RT start times and vehicle-trip matching not available. No redistribution permission inferred; artifact is not a public release."}
    save("summary.json",summary);print("GTFS_RESEARCH_DRAFT",json.dumps(summary,ensure_ascii=False),flush=True)

def main():
    p=argparse.ArgumentParser()
    for arg in ("busae","evidence","plan","out"):p.add_argument("--"+arg,type=Path,required=True)
    p.add_argument("--start",type=dt.date.fromisoformat,required=True);p.add_argument("--end",type=dt.date.fromisoformat,required=True)
    p.add_argument("--version",required=True)
    p.add_argument("--scenario",choices=("nominal_estimate","reduced_fleet_sensitivity"),default="nominal_estimate")
    a=p.parse_args();build(a.busae,a.evidence,a.plan,a.out,a.start,a.end,a.version,a.scenario)
if __name__=="__main__":main()
