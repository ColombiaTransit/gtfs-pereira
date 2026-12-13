"""Summarize official MobilityData JSON reports and fail on ERROR notices."""
import argparse,json
from pathlib import Path
from collections import Counter
def main():
    p=argparse.ArgumentParser();p.add_argument("reports",type=Path,nargs="+");a=p.parse_args()
    failed=False
    for folder in a.reports:
        report=json.loads((folder/"report.json").read_text())
        notices=report["notices"]
        counts=Counter()
        items=[]
        for n in notices:
            sev=n["severity"].upper();total=int(n["totalNotices"])
            counts[sev]+=total
            items.append({"code":n["code"],"severity":sev,"count":total})
        result={"input":folder.name,"counts":dict(counts),"notices":items}
        (folder/"notice-summary.json").write_text(json.dumps(result,indent=2))
        print("MOBILITYDATA_VALIDATION",json.dumps(result),flush=True)
        failed|=counts["ERROR"]>0
        # A system failure is not a clean validation.
        sysfile=folder/"system_errors.json"
        if sysfile.exists():
            data=json.loads(sysfile.read_text())
            system_notices=data.get("notices",data.get("systemErrors",[])) if isinstance(data,dict) else data
            if system_notices:
                print("MOBILITYDATA_SYSTEM_ERRORS",folder.name,json.dumps(system_notices)[:1000],flush=True);failed=True
    if failed:raise SystemExit(1)
if __name__=="__main__":main()
