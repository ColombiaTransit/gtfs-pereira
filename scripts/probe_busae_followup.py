"""Follow up the successful public stop catalogue using only returned stop/line IDs."""
import argparse, datetime, json
from pathlib import Path
from probe_busae_public import Probe, AccessDenied, objects, intid, save

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--catalogue",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    data=json.loads(args.catalogue.read_text())
    stops={intid(s["stop_id"]):s for s in data["data"]}
    assert len(stops)==1028 and None not in stops
    p=Probe(args.out);pairs=set();lines=set()
    def collect(data):
        for x in objects(data):
            l,j=intid(x.get("line_id")),intid(x.get("journey_id"))
            if l:lines.add(l)
            if l and j:pairs.add((l,j))
            if l:
                for y in objects(x.get("journeys")):
                    jj=intid(y.get("journey_id"))
                    if jj:pairs.add((l,jj))
    try:
        # Returned IDs from the public catalogue: interchange, named D7 stop, D13 stop.
        for sid in (18262,18343,19118):
            assert sid in stops
            collect(p.call(f"stop-{sid}-info","line/get-lines-info",{"stop_id":sid,"lang":"es"}))
        # Date format is a probe assumption, not a confirmed API requirement.
        local=datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=-5)))
        for sid in (18262,18343):
            collect(p.call(f"stop-{sid}-lines","line/get-lines",{"stop_id":sid,"date_time":local.strftime("%Y-%m-%d %H:%M:%S"),"lang":"es"}))
        # company_id empty tests the documented unfiltered passenger nearby-lines request.
        # No company IDs are guessed or enumerated.
        collect(p.call("nearby-lines","line/get-nearby-lines",{"latitude":4.80435316,"longitude":-75.73949495,"lang":"es","company_id":""}))
        for l in sorted(lines)[:3]:
            p.call(f"{l}-timing","line/get-line-timing",{"line_id":l,"device_date":local.date().isoformat(),"lang":"es"})
        for l,j in sorted(pairs)[:3]:
            p.call(f"{l}-{j}-stops","stops/stops-journey",{"line_id":l,"journey_id":j})
            p.call(f"{l}-{j}-shape","line/journey-polyline-v2",{"line_id":l,"journey_id":j})
    except AccessDenied:
        print("BUSAE_ACCESS_BLOCKED: stop; no credential or alternate access attempted",flush=True)
    finally:
        save(args.out/"discovered-ids.json",{"line_ids":sorted(lines),"journey_pairs":sorted(pairs)})
        save(args.out/"summary.json",p.reports)
        print("BUSAE_DISCOVERY",json.dumps({"lines":len(lines),"journey_pairs":len(pairs)}),flush=True)
if __name__=="__main__":main()
