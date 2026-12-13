"""Bounded public passenger service probe, using APK-verified transport calls.

No credentials, account/payment calls, individual vehicle identifiers, or inferred schedules.
"""
import argparse
from collections import Counter
import datetime as dt
import json
from pathlib import Path
from probe_busae_public import Probe,AccessDenied,objects,save

COLOMBIA=dt.timezone(dt.timedelta(hours=-5))
COMPANY=4257
# Confirmed in captured Busae catalogue/ordered stop patterns, not guessed IDs.
SAMPLES=((5628,9261,18432),(5667,9300,18343),(5648,9831,19360))
ALLOWED={
    "success","error_code","data","company_id","company_name","service_start_time","service_end_time",
    "line_id","line_code","line_name","journey_id","journey_code","journey_name",
    "working_time","working_weekdays","mon","tue","wed","thu","fri","sat","sun",
    "schedule_time_type","schedule_time","from_time","to_time","each","time_control",
    "stop_id","stop_name","sequance","stop_time","next_bus","status","eta_minutes",
    "eta_seconds","approximate","disabled","sequence","current_stop_id","last_stop","bus_data","log_time"
}
# Only preserve known transport fields. For synoptic DTO, retain presence, not vehicle ID.
def safe_fields(value):
    if isinstance(value,dict):
        out={k:safe_fields(v) for k,v in value.items() if k in ALLOWED}
        if "bus_id" in value:out["vehicle_present"]=value["bus_id"] not in (None,"",0,"0",False)
        return out
    if isinstance(value,list):return [safe_fields(v) for v in value]
    if isinstance(value,str):return value[:256]
    if value is None or isinstance(value,(bool,int,float)):return value
    return None

def local_now():return dt.datetime.now(COLOMBIA)
def eligible_sample(lid, when):
    # Conservative common window: 06:00–21:00, irrespective of day/holiday.
    # C24's split nominal service is shorter; use the intersection of its
    # weekday and Sunday/holiday published windows, with margin at boundaries.
    local=when.astimezone(COLOMBIA)
    mins=local.hour*60+local.minute
    if not 360<=mins<1260:
        return False
    if lid==5648:
        return 360<=mins<540 or 915<=mins<1170
    return True

def samples_for_data(root,key):
    return [r[key] for r in objects(root) if key in r and r[key] is not None]

def summarize(label,data):
    objs=list(objects(data));payload=data.get("data") if isinstance(data,dict) else data
    counts=Counter(k for r in objs for k in r)
    return {
        "label":label,"response_available":data is not None,
        "data_type":type(payload).__name__,"data_items":len(payload) if isinstance(payload,(list,dict)) else None,
        "recognized_field_counts":dict(counts),
        "service_windows":[{"start":r.get("service_start_time"),"end":r.get("service_end_time")} for r in objs if "service_start_time" in r or "service_end_time" in r],
        "schedule_types":sorted({str(r["schedule_time_type"]) for r in objs if "schedule_time_type" in r}),
        "nonempty_schedule_objects":sum(bool(r.get("schedule_time")) for r in objs),
        "schedule_rows":sum(len(r["schedule_time"]) for r in objs if isinstance(r.get("schedule_time"),list)),
        "eta_minutes":samples_for_data(data,"eta_minutes"),
        "eta_seconds":samples_for_data(data,"eta_seconds"),
        "next_bus_objects":sum("next_bus" in r and bool(r["next_bus"]) for r in objs),
        "reported_vehicle_entries":sum(r.get("vehicle_present") is True for r in objs),
        "limitations":"Predictions are snapshots, not observed departures or verified headways."
    }

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--source",type=Path,required=True)
    a=p.parse_args()
    def read(name):return json.loads((a.source/name).read_text())
    known={r["line_id"]:{j["journey_id"] for j in r["journeys"]} for r in read("feeder-report.json")}
    for lid,jid,sid in SAMPLES:
        if jid not in known.get(lid,set()):raise ValueError("Unconfirmed journey")
        if sid not in {int(s["stop_id"]) for s in read(f"{lid}-{jid}-stops.json")["data"]}:raise ValueError("Unconfirmed stop")
    probe=Probe(a.out,response_filter=safe_fields)
    reports=[]
    def call(label,endpoint,fields):
        data=probe.call(label,endpoint,fields)
        item=summarize(label,data)
        item["observed_at_local"]=local_now().isoformat()
        reports.append(item)
        save(a.out/"service-probe-report.json",reports)
        print("BUSAE_SERVICE_RESULT",json.dumps(item,ensure_ascii=False),flush=True)
    try:
        # Run only during nominal service, and ask about today's actual local date.
        # The previous company query returned 00:00–23:59:59; no need to repeat.
        # passenger-arrivals/next returned 401 and is deliberately excluded.
        for lid,jid,sid in SAMPLES:
            if not eligible_sample(lid,local_now()):
                print(f"BUSAE_SAMPLE_SKIPPED {lid}: outside conservative nominal window",flush=True)
                continue
            day=local_now().date().isoformat()
            call(f"timing-{lid}-{day}","line/get-line-timing",{"line_id":lid,"device_date":day,"lang":"es"})
            if eligible_sample(lid,local_now()):
                call(f"synoptic-{jid}","line/synoptic-service",{"line_id":lid,"journey_id":jid})
            if eligible_sample(lid,local_now()):
                call(f"next-bus-{jid}","stops/next-bus",{"journey_id":jid,"stop_id":sid,"date_time":local_now().strftime("%Y-%m-%d %H:%M:%S"),"lang":"es"})
    except AccessDenied:
        print("BUSAE_ACCESS_BLOCKED: stop; no credentials or alternate access attempted",flush=True)
    finally:
        save(a.out/"service-probe-report.json",reports)
        print("BUSAE_SERVICE_SUMMARY",json.dumps({
            "requests_completed":len(reports),
            "http_attempts":len(probe.reports),
            "observed_at_local":local_now().isoformat(),
            "no_samples_in_nominal_window":not probe.reports,
            "json_results":sum(r["response_available"] for r in reports),
            "company_windows":[w for r in reports if r["label"]=="company" for w in r["service_windows"]],
            "timing_nonempty":[r["label"] for r in reports if r["label"].startswith("timing-") and r["nonempty_schedule_objects"]],
            "eta_results":[r["label"] for r in reports if r["eta_minutes"] or r["eta_seconds"] or r["next_bus_objects"]],
            "synoptic_vehicle_results":[r["label"] for r in reports if r["label"].startswith("synoptic-") and r["reported_vehicle_entries"]],
            "limitations":"One bounded snapshot per endpoint. No inferred or measured headways, no permission to redistribute."
        },ensure_ascii=False),flush=True)
if __name__=="__main__":main()
