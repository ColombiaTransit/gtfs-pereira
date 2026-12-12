"""One documented, unauthenticated company-data request for timetable evidence."""
import argparse,json
from pathlib import Path
from collections import Counter
from probe_busae_public import Probe,AccessDenied,objects,save
def main():
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    probe=Probe(a.out)
    try:
        data=probe.call("company-offline","user/get-company-data-offline-v2",{"company_id":4257})
    except AccessDenied:
        print("BUSAE_ACCESS_BLOCKED: no further requests",flush=True);return
    rows=list(objects(data));counts=Counter(k for r in rows for k in ("working_time","schedule_time","working_weekdays","journey_id","line_id") if k in r)
    result={"response_available":data is not None,"field_occurrences":dict(counts),"nonempty_schedule_objects":sum(bool(r.get("schedule_time")) for r in rows),"nonzero_working_time_objects":sum(r.get("working_time") not in (None,"",0,"0",[],{}) for r in rows)}
    save(a.out/"company-summary.json",result);print("BUSAE_COMPANY_SUMMARY",json.dumps(result),flush=True)
if __name__=="__main__":main()
