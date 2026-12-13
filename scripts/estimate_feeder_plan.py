"""Build explicit estimated feeder service scenarios, not a verified timetable.

Offline only. No Busae calls, no vehicle data, no synthetic trip departures.
"""
import argparse,csv,json,math
from pathlib import Path

BANDS=(6,8,9,10,12,15,18,20,22,25,30,35,40,45,50,60,75,90,120,180)
SPEED_KMH=18
LAYOVER_MIN=10
PEAKS=((300,510),(930,1200))
DAY_TYPES=("weekday","saturday","sunday_holiday")
BUDGETS={"nominal_estimate":126,"reduced_fleet_sensitivity":90}

def fleet(cycle,headway):
    return math.ceil(cycle/headway)

def cycle_minutes(row):
    return row["candidate_pair_km"]/SPEED_KMH*60+LAYOVER_MIN

def anchor(row):
    return row["historical_peak_min"] or 12

def select_peak(rows,budget):
    """Minimize squared log departure from historical/default anchor, under scenario budget."""
    dp={0:(0.,())}
    for r in rows:
        nxt={}
        a=anchor(r)
        # Keep C24's dated 22-min assumption for comparison, not because it is current.
        choices=[h for h in BANDS if h>=a and (r["ref"]!="C24" or h==22)]
        for used,(score,assigned) in dp.items():
            for h in choices:
                n=used+fleet(cycle_minutes(r),h)
                if n>budget:continue
                value=score+math.log(h/a)**2
                if n not in nxt or value<nxt[n][0]-1e-10:
                    nxt[n]=(value,assigned+(h,))
        dp=nxt
    if not dp:raise ValueError("No feasible fleet scenario")
    used,(_,headways)=min(dp.items(),key=lambda item:(item[1][0],-item[0]))
    return dict(zip((r["ref"] for r in rows),headways)),used

def offpeak(ref,peak):
    if ref=="C24":return 45
    return next(h for h in BANDS if h>=1.5*peak) if 1.5*peak<=max(BANDS) else math.ceil(1.5*peak/5)*5

def parse_hhmm(s):
    h,m=map(int,s.split(":"))
    return h*60+m

def windows(row,day_type):
    # Reuse official nominal windows already stored in the external-source evidence.
    field="sun_holiday_windows" if day_type=="sunday_holiday" else "mon_sat_windows"
    return [tuple(map(parse_hhmm,w.split("-"))) for w in row[field].split(";")]

def blocks(row,day_type,peak,off):
    result=[]
    for start,end in windows(row,day_type):
        cuts={start,end}
        if day_type=="weekday":
            for a,b in PEAKS:
                cuts.update(t for t in (a,b) if start<t<end)
        times=sorted(cuts)
        for a,b in zip(times,times[1:]):
            is_peak=day_type=="weekday" and any(x<=a<y for x,y in PEAKS)
            result.append((a,b,peak if is_peak else off,"peak" if is_peak else "offpeak"))
    return result

def clock(n):return f"{n//60:02d}:{n%60:02d}:00"

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--source",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    all_rows=json.loads((a.source/"service-evidence.json").read_text())
    rows=[r for r in all_rows if r["scope"]=="baseline"]
    excluded=[{"line_id":r["line_id"],"name":r["name"],"reason":"additional route, current operation/window unverified"} for r in all_rows if r["scope"]!="baseline"]
    if len(rows)!=39 or len(excluded)!=7:raise ValueError("Unexpected route scope")
    if len({r["ref"] for r in rows})!=39:raise ValueError("Duplicate route")
    if any(r["current_headway_min"] is not None for r in rows):raise ValueError("Revisit method if verified current schedules become available")
    if any(r["candidate_pair_km"]<=0 for r in rows):raise ValueError("Missing length")
    plans=[];freq=[];summaries=[]
    for scenario,budget in BUDGETS.items():
        selected,used=select_peak(rows,budget)
        off_total=0
        for r in rows:
            ref=r["ref"];peak=selected[ref];off=offpeak(ref,peak)
            c=cycle_minutes(r)
            peak_fleet=fleet(c,peak);off_fleet=fleet(c,off);off_total+=off_fleet
            plans.append({"scenario":scenario,"ref":ref,"name":r["name"],"line_id":r["line_id"],"candidate_pair_km":r["candidate_pair_km"],"assumed_cycle_min":round(c,2),"historical_peak_min":r["historical_peak_min"],"historical_offpeak_min":r["historical_offpeak_min"],"anchor_min":anchor(r),"anchor_basis":"dated_2020" if r["historical_peak_min"] else "assumed_12_min","estimated_peak_min":peak,"estimated_offpeak_min":off,"peak_vehicles":peak_fleet,"offpeak_vehicles":off_fleet,"geometry_provisional":bool(r["length_review"] or r["d14_geometry_exception"] or r["stop_order_candidate_pending"]),"window_scope":r["window_scope"],"frequency_status":"estimated_not_verified","current_headway_min":None})
            for day_type in DAY_TYPES:
                result=blocks(r,day_type,peak,off)
                if sum(b-a for a,b,_,_ in result)!=sum(b-a for a,b in windows(r,day_type)):
                    raise ValueError("Window coverage mismatch")
                if any(b<=a or h<=0 for a,b,h,_ in result):raise ValueError("Invalid service block")
                for start,end,h,period in result:
                    freq.append({"scenario":scenario,"route_ref":ref,"line_id":r["line_id"],"day_type":day_type,"period":period,"start_time":clock(start),"end_time":clock(end),"headway_secs":h*60,"exact_times":0,"status":"estimated_route_level_not_gtfs_trip"})
        summaries.append({"scenario":scenario,"assumed_peak_vehicle_budget":budget,"estimated_peak_vehicles":used,"estimated_offpeak_vehicles":off_total,"min_peak_headway_min":min(selected.values()),"max_peak_headway_min":max(selected.values())})
    def save(name,obj):(a.out/name).write_text(json.dumps(obj,ensure_ascii=False,indent=2))
    def write_csv(name,records):
        with (a.out/name).open("w",encoding="utf-8",newline="") as f:
            w=csv.DictWriter(f,fieldnames=list(records[0]));w.writeheader();w.writerows(records)
    write_csv("route-service-estimates.csv",plans)
    write_csv("frequency-block-candidates.csv",freq)
    save("route-service-estimates.json",plans)
    save("frequency-block-candidates.json",freq)
    save("excluded-additional-routes.json",excluded)
    summary={"baseline_routes":39,"excluded_additional_routes":7,"historical_headway_anchors":sum(r["historical_peak_min"] is not None for r in rows),"verified_current_frequencies":0,"assumed_commercial_speed_kmh":SPEED_KMH,"assumed_total_layover_min":LAYOVER_MIN,"weekday_peak_periods":["05:00-08:30","15:30-20:00"],"scenarios":summaries,"frequency_rows":len(freq),"limitations":"Scenario budgets are not verified fleet counts. Peak costs use provisional pair lengths, no interlining, no reserve within budget, and no observed travel times. C24 22/45 are historical assumptions. All weekends and holidays use estimated offpeak. Blocks use nominal system windows, not confirmed directional first/last departures. No GTFS feed or actual timetable generated; no reuse approval implied."}
    save("summary.json",summary)
    print("FEEDER_PLAN_SUMMARY",json.dumps(summary,ensure_ascii=False),flush=True)
if __name__=="__main__":main()
