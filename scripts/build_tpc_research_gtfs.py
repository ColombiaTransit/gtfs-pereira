"""Build a non-public TPC GTFS research scenario from pinned CI artifacts.
Estimated operation, stop assignment and travel times are NOT verified.
"""
import argparse,csv,datetime as dt,json,math,zipfile
from collections import defaultdict,Counter
from pathlib import Path
from integrate_tpc_research_shapes import xy,read,save
from shapely.geometry import LineString

SPEED_KMH=20
DEFAULT_START="05:00"
DEFAULT_END="22:00"
PEAKS=[("06:00","08:30"),("16:30","19:30")]
NS="tpc:"
def clock(s):
    h,r=divmod(int(s),3600);m,s=divmod(r,60);return f"{h:02d}:{m:02d}:{s:02d}"
def sec(t):
    h,m=map(int,t.split(":"));return h*3600+m*60
def travel(m):return round(m*3.6/SPEED_KMH)
def stop_distance(chainage,length):
    # The source candidate chainage is rounded to centimetres, whereas shape
    # distances are rounded to millimetres. Never exceed the last shape value.
    return f"{min(round(length,3),max(0,chainage)):.3f}"

def windows(row):
    if row.get("explicit_windows"):
        return [(sec(w["start"]),sec(w["end"]),w["headway_min"]*60,"legal_partial_window") for w in row["explicit_windows"]]
    if row["general_headway_min"]:
        return [(sec(DEFAULT_START),sec(DEFAULT_END),row["general_headway_min"]*60,"estimated_work_window")]
    peak,off=row["peak_headway_min"],row["offpeak_headway_min"]
    if not peak or not off:raise ValueError("Missing legal headway: "+row["ref"])
    points=[DEFAULT_START,PEAKS[0][0],PEAKS[0][1],PEAKS[1][0],PEAKS[1][1],DEFAULT_END]
    return [(sec(a),sec(b),(peak if i in (1,3) else off)*60,"estimated_peak_and_work_window") for i,(a,b) in enumerate(zip(points,points[1:]))]

def select_passages(rows,stops,length):
    def rank(r):
        return (0 if r["rank"]=="right_side_labeled_candidate" else 1 if r["rank"]=="right_side_spatial_candidate" else 2,abs(r["offset_m"]),r["stop_source_id"])
    valid=[r for r in rows if r["rank"] in ("right_side_labeled_candidate","right_side_spatial_candidate") and 0<=r["chainage_m"]<=length+.02]
    # If directional evidence is insufficient, permit only real source boarding
    # candidates close to the centerline, never invented coordinates.
    if len(valid)<2:
        valid += [r for r in rows if r["side"]=="center_or_uncertain" and r["source_status"] in ("historical_label_and_proximity_candidate","bus_stop_proximity_candidate","unlabeled_spatial_candidate_only","near_other_shape_not_labeled") and r["offset_m"]<=15 and 0<=r["chainage_m"]<=length+.02]
    chosen=[]
    for r in sorted(valid,key=rank):
        s=stops[r["stop_source_id"]]
        # Collapse only close passages on the same shape, not global stop IDs.
        if any(abs(r["chainage_m"]-q["chainage_m"])<20 and math.dist(xy(s["coordinate"]),xy(stops[q["stop_source_id"]]["coordinate"]))<20 for q in chosen):continue
        if any(abs(r["chainage_m"]-q["chainage_m"])<1 for q in chosen):continue
        chosen.append(r)
    return sorted(chosen,key=lambda r:r["chainage_m"])

def table(path,fields,rows):
    with path.open("w",encoding="utf-8",newline="") as f:
        w=csv.DictWriter(f,fieldnames=fields,lineterminator="\n");w.writeheader();w.writerows(rows)
def main():
    p=argparse.ArgumentParser()
    for k in ("integrated","combined","legal","gap","out"):p.add_argument("--"+k,type=Path,required=True)
    p.add_argument("--start",default="2026-12-13")
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    start=dt.date.fromisoformat(a.start);end=start+dt.timedelta(days=89)
    legal={r["ref"]:r for r in read(a.legal)["routes"] if r["legal_status_2021"]!="suspended_article_2"}
    fs=read(a.integrated/"nominal-shapes.geojson")["features"]
    stops={s["id"]:s for s in read(a.combined/"combined-stop-inventory.json")}
    passages=defaultdict(list)
    for r in read(a.combined/"directional-passage-candidates.json"):passages[r["shape_id"]].append(r)
    timed=next(r for r in read(a.gap)["routes"] if r["ref"]=="26A")
    agency={r["operator_code"]:r["operator"] for r in legal.values()}
    agencies=[{"agency_id":NS+k,"agency_name":v,"agency_url":"https://www.amco.gov.co/","agency_timezone":"America/Bogota","agency_lang":"es"} for k,v in sorted(agency.items())]
    routes={};trips=[];times=[];freq=[];shapes=[];used={};audit=[];omitted=[]
    for f in fs:
        pr=f["properties"];ref=pr["ref"];pattern=pr["pattern"];sid=pr["shape_id"];parent=pr["parent_ref"];law=legal[parent]
        # The 14 alternate is an explicit alternating pattern but exact dispatch
        # allocation is unknown. Use a 50/50 scenario with doubled headways.
        if pattern!="main" and (ref,pattern) not in (("14","alternate"),("26A","timed")):
            omitted.append({"shape_id":sid,"reason":"exact variant departure origin or allocation not verified; retained in original geometry artifact"});continue
        coords=f["geometry"]["coordinates"];line=LineString([xy(q) for q in coords])
        selected=select_passages(passages[sid],stops,line.length)
        if len(selected)<2:raise ValueError("Insufficient candidate stops for "+sid)
        first,last=selected[0]["chainage_m"],selected[-1]["chainage_m"]
        route_id=NS+"route:"+ref
        routes[route_id]={"route_id":route_id,"agency_id":NS+law["operator_code"],"route_short_name":ref,"route_long_name":timed["title"] if ref=="26A" else law["legal_title_abbreviated"],"route_type":3,"route_desc":"Borrador de investigación; operación y paradas no verificadas"}
        chain=0
        for i,q in enumerate(coords):
            if i:chain+=math.dist(xy(coords[i-1]),xy(q))
            shapes.append({"shape_id":sid,"shape_pt_lat":f"{q[1]:.8f}","shape_pt_lon":f"{q[0]:.8f}","shape_pt_sequence":i+1,"shape_dist_traveled":f"{chain:.3f}"})
        selected_ids=[]
        for r in selected:
            st=stops[r["stop_source_id"]];stop_id=NS+"stop:"+st["id"]
            name=(st.get("name") or st.get("address") or ("Parada "+str(st.get("source_stop_id") or st["id"]))).strip()
            used[stop_id]={"stop_id":stop_id,"stop_name":name or "Parada "+st["id"],"stop_lat":f'{st["coordinate"][1]:.8f}',"stop_lon":f'{st["coordinate"][0]:.8f}'}
            selected_ids.append(stop_id)
        def trip(suffix,base):
            tid=sid+":trip:"+suffix
            trips.append({"route_id":route_id,"service_id":"tpc:scenario:all_days","trip_id":tid,"shape_id":sid,"trip_headsign":routes[route_id]["route_long_name"]})
            prev=-1
            for i,(r,stop_id) in enumerate(zip(selected,selected_ids)):
                t=max(prev+1,base+travel(r["chainage_m"]-first));prev=t
                times.append({"trip_id":tid,"arrival_time":clock(t),"departure_time":clock(t),"stop_id":stop_id,"stop_sequence":i+1,"shape_dist_traveled":stop_distance(r["chainage_m"],chain),"timepoint":1 if i in (0,len(selected)-1) else 0})
            return tid
        origin_offset=travel(first)
        if ref=="26A":
            for i,t in enumerate(timed["departures"]):trip("exact-"+str(i),sec(t)+origin_offset)
            sched="printed_departures_with_estimated_offset_and_days"
        else:
            tid=trip("frequency",0);sched="frequency_scenario"
            for a0,b0,h,source in windows(law):
                # Alternation assumption only for explicit 14 main/alternate.
                if ref=="14":
                    if pattern=="alternate":a0+=h
                    h*=2
                if a0<b0:freq.append({"trip_id":tid,"start_time":clock(a0+origin_offset),"end_time":clock(b0+origin_offset),"headway_secs":h,"exact_times":0})
        audit.append({"shape_id":sid,"ref":ref,"pattern":pattern,"source_act":law["source_act"],"stops":len(selected),"first_stop_chainage_m":first,"last_stop_chainage_m":last,"shape_length_m":round(line.length,2),"schedule":sched,"window_sources":[] if ref=="26A" else [x[3] for x in windows(law)],"source_stop_passages":selected,"all_assignments_unverified":True})
    if {r["parent_ref"] for f in fs for r in [f["properties"]] if r["pattern"]=="main"}!=set(legal):raise ValueError("Parent geometry mismatch")
    if len(routes)!=41:raise ValueError("Expected 40 parent routes plus 26A")
    cal=[{"service_id":"tpc:scenario:all_days",**{k:1 for k in ("monday","tuesday","wednesday","thursday","friday","saturday","sunday")},"start_date":start.strftime("%Y%m%d"),"end_date":end.strftime("%Y%m%d")}]
    info=[{"feed_publisher_name":"ColombiaTransit (research only)","feed_publisher_url":"https://github.com/ColombiaTransit/gtfs-pereira","feed_lang":"es","feed_start_date":start.strftime("%Y%m%d"),"feed_end_date":end.strftime("%Y%m%d"),"feed_version":"tpc-research-"+start.isoformat(),"feed_contact_url":"https://github.com/ColombiaTransit/gtfs-pereira/issues"}]
    data={"agency.txt":agencies,"routes.txt":list(routes.values()),"trips.txt":trips,"stops.txt":list(used.values()),"stop_times.txt":times,"frequencies.txt":freq,"shapes.txt":shapes,"calendar.txt":cal,"feed_info.txt":info}
    folder=a.out/"tables";folder.mkdir(exist_ok=True)
    for name,rows in data.items():table(folder/name,list(rows[0]),rows)
    with zipfile.ZipFile(a.out/"pereira-tpc-research.zip","w",zipfile.ZIP_DEFLATED) as z:
        for name in sorted(data):z.write(folder/name,name)
    summary={"route_families":40,"routes":len(routes),"scheduled_shapes":len(audit),"omitted_shapes":len(omitted),"stops":len(used),"trip_templates":len(trips),"frequency_rows":len(freq),"stop_times":len(times),"calendar_start":start.isoformat(),"calendar_end":end.isoformat(),"assumptions":{"service_days":"all days identical unless no service modeled; not confirmed","default_window":[DEFAULT_START,DEFAULT_END],"peak_windows":PEAKS,"speed_kmh":SPEED_KMH,"14":"alternating dispatch 50/50 assumed","26A":"printed origin departures shifted by distance to first candidate stop","agency_url":"AMCO authority proxy","stop_selection":"geometric right-side candidates, possible unverified centerline fallback; source IDs retained","GTFS_Flex":"not used without evidence of legal continuous pickup"},"omitted_exact_departures":"12 UTP 22:00 origin and 43A/rural variants not mapped to schedule; additional variant source records retained separately","source_attribution":"OSM © OpenStreetMap contributors ODbL; AMCO source redistribution not verified","status":"research scenario; not passenger information or release"}
    save(a.out/"summary.json",summary);save(a.out/"route-audit.json",audit);save(a.out/"omitted-patterns.json",omitted)
    print("TPC_GTFS_SUMMARY",json.dumps(summary,ensure_ascii=False),flush=True)
if __name__=="__main__":main()
