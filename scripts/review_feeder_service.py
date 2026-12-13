"""Select four corroborated individual direction candidates and model fleet sensitivity.

Research only: never generate a timetable or imply a reuse licence.
"""
import argparse,json,math,csv
from pathlib import Path
from select_feeder_candidates import corridor_coverage
from review_busae_directions import ordered,source_segments
from refine_busae_candidates import ORDERS
from collect_busae_feeders import xy
from audit_busae_patterns import controls

CHOICES={9847:"UPIT",9270:"UPIT",9817:"UPIT",9802:"OSM"}
SPEEDS=(15,18,22)
HEADWAYS=(8,10,12,15,20,30)
TURNAROUND_MIN=10

def length(p):return source_segments(p)[1]

def fleet(cycle_minutes,headway):
    if cycle_minutes<=0 or headway<=0:raise ValueError("Nonpositive service parameter")
    return math.ceil(cycle_minutes/headway)

def estimate_cycle(km,speed,layover=TURNAROUND_MIN):
    if km<=0 or speed<=0 or layover<0:raise ValueError("Invalid scenario")
    return km/speed*60+layover

def endpoint_gaps(p,q):
    return [math.dist(xy(p[0]),xy(q[-1])),math.dist(xy(p[-1]),xy(q[0]))]

def main():
    parser=argparse.ArgumentParser()
    for arg in ("busae","selection","residual","historical","out"):parser.add_argument("--"+arg,type=Path,required=True)
    a=parser.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    def read(path):return json.loads(path.read_text())
    def save(name,obj):(a.out/name).write_text(json.dumps(obj,ensure_ascii=False,indent=2))
    selected={f["properties"]["journey_id"]:f for f in read(a.selection/"selected-review-candidates.geojson")["features"]}
    alternatives=read(a.residual/"candidate-alternatives.geojson")["features"]
    selection=read(a.selection/"report.json")
    captured={r["line_id"]:r for r in read(a.busae/"feeder-report.json")}
    historical=read(a.historical)
    audit=[];rows=[];pattern_rows=[];scenario=[]
    for row in selection:
        ref=row["ref"];lid=row["line_id"];ids=row["patterns"]
        previous=sum(length(selected[j]["geometry"]["coordinates"]) for j in ids)
        timings={int(t["journey_id"]):t for t in read(a.busae/f"{lid}-timing.json")["data"]}
        for jid in ids:
            stops=read(a.busae/f"{lid}-{jid}-stops.json")["data"]
            if jid in CHOICES:
                opts=[f for f in alternatives if f["properties"]["journey_id"]==jid]
                own=[f for f in opts if f["properties"]["source"]==CHOICES[jid]]
                other=[f for f in opts if f["properties"]["source"]!=CHOICES[jid]]
                if len(own)!=1 or len(other)!=1:raise ValueError("Ambiguous independent source")
                candidate=own[0]["geometry"]["coordinates"]
                cross=other[0]["geometry"]["coordinates"]
                old=selected[jid]["geometry"]["coordinates"]
                counterpart=selected[next(j for j in ids if j!=jid)]["geometry"]["coordinates"]
                matched,failed=ordered(candidate,stops,50)
                coverage=corridor_coverage(candidate,old)
                independent=corridor_coverage(candidate,cross)
                gaps=endpoint_gaps(candidate,counterpart)
                if matched is None or coverage<.90 or independent<.90 or max(gaps)>100 or length(candidate)>.90*length(old):
                    raise ValueError(f"Uncorroborated choice {jid}")
                selected[jid]={**own[0],"properties":{**own[0]["properties"],"status":"independent_direction_review_candidate"}}
                audit.append({"ref":ref,"journey_id":jid,"source":CHOICES[jid],"old_length_m":round(length(old),1),"candidate_length_m":round(length(candidate),1),"coverage_in_busae":round(coverage,4),"coverage_in_independent_source":round(independent,4),"endpoint_gaps_m":[round(x,1) for x in gaps],"max_stop_offset_m":round(max(h[0] for h in matched),2)})
            # Preserve time evidence separately; do not infer schedule fields.
            t=timings[jid]
            timing=controls(stops,t)
            pattern_rows.append({"ref":ref,"line_id":lid,"journey_id":jid,"stop_occurrences_original":len(stops),"candidate_stop_order":list(ORDERS.get(jid,range(1,len(stops)+1))),"candidate_length_m":round(length(selected[jid]["geometry"]["coordinates"]),1),"weekday_mask":t.get("working_weekdays"),"schedule_time_type":t.get("schedule_time_type"),"current_headway_min":None,"timing_evidence":timing})
        new=sum(length(selected[j]["geometry"]["coordinates"]) for j in ids)
        reference=row.get("reference_loop_m")
        ratio=new/reference if reference else None
        h=historical.get(ref,{})
        rec={"ref":ref or f"additional-{lid}","line_id":lid,"name":row["name"],"scope":"baseline" if ref else "additional_unverified","previous_pair_km":round(previous/1000,3),"candidate_pair_km":round(new/1000,3),"length_ratio_to_historical":round(ratio,3) if ratio is not None else None,"length_review":ratio>1.3 if ratio is not None else None,"d14_geometry_exception":9307 in ids,"stop_order_candidate_pending":any(j in ORDERS for j in ids),"historical_peak_min":h.get("peak_min"),"historical_offpeak_min":h.get("offpeak_min"),"historical_first":h.get("first"),"historical_source":h.get("source"),"current_headway_min":None,"window_scope":"route_specific_nominal" if ref=="C24" else "system_nominal_not_route_verified" if ref else "unknown_additional_route","mon_sat_windows":"05:10-09:04;15:05-19:35" if ref=="C24" else "05:00-22:00" if ref else None,"sun_holiday_windows":"05:40-09:34;15:05-19:35" if ref=="C24" else "05:30-22:00" if ref else None,"publication_status":"blocked_pending_current_service_and_reuse_review"}
        rows.append(rec)
        if ref:
            for speed in SPEEDS:
                cycle=estimate_cycle(new/1000,speed)
                for headway in HEADWAYS:
                    scenario.append({"ref":ref,"assumed_speed_kmh":speed,"assumed_headway_min":headway,"assumed_total_layover_min":TURNAROUND_MIN,"cycle_min":round(cycle,2),"vehicles":fleet(cycle,headway),"geometry_provisional":bool(rec["length_review"] or rec["d14_geometry_exception"] or rec["stop_order_candidate_pending"])})
    assert len(rows)==46 and len(selected)==92 and len(audit)==4
    totals=[{"assumed_speed_kmh":s,"assumed_headway_min":h,"vehicles":sum(r["vehicles"] for r in scenario if r["assumed_speed_kmh"]==s and r["assumed_headway_min"]==h)} for s in SPEEDS for h in HEADWAYS]
    summary={"lines":46,"baseline_lines":39,"additional_unverified_lines":7,"patterns":92,"individual_direction_candidates":len(audit),"remaining_length_flags":[r["ref"] for r in rows if r["length_review"]],"historical_headway_lines":sum(r["historical_peak_min"] is not None for r in rows),"verified_current_headway_lines":0,"nominal_route_specific_window_lines":1,"baseline_candidate_pair_km":round(sum(r["candidate_pair_km"] for r in rows if r["scope"]=="baseline"),2),"fleet_sensitivity":totals,"limitations":"Uniform headways and commercial speeds are deliberately hypothetical, 10 min total layover is assumed. Fleet counts assume dedicated vehicles, no interlining, no reserve; provisional geometry. Not a service plan. No GTFS or publication approval."}
    save("geometry-candidates.geojson",{"type":"FeatureCollection","features":list(selected.values())})
    save("direction-audit.json",audit);save("service-evidence.json",rows);save("pattern-evidence.json",pattern_rows);save("fleet-scenarios.json",scenario);save("summary.json",summary)
    with (a.out/"service-evidence.csv").open("w",encoding="utf-8",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
    print("FEEDER_SERVICE_REVIEW",json.dumps(summary,ensure_ascii=False),flush=True)
if __name__=="__main__":main()
