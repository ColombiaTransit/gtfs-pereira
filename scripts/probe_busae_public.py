"""Small unauthenticated read-only test of passenger transport data. No credential extraction."""
import argparse
import datetime
import hashlib
import json
from pathlib import Path
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, build_opener, HTTPRedirectHandler

BASE="https://pereira.busae.com/service_v5/"
FIELDS={
    "user/get-company-data":{"company_id"},
    "line/synoptic-service":{"line_id","journey_id"},
    "stops/next-bus":{"journey_id","stop_id","date_time","lang"},
    "passenger-arrivals/next":{"stop_ids[]"},
    "user/get-company-data-offline-v2":{"company_id"},
    "stops/nearer-stops":{"latitude","longitude","lang"},
    "line/get-lines-info":{"stop_id","lang"},
    "line/get-lines":{"stop_id","date_time","lang"},
    "line/get-nearby-lines":{"latitude","longitude","lang","company_id"},
    "stops/stops-journey":{"line_id","journey_id"},
    "line/journey-polyline-v2":{"line_id","journey_id"},
    "line/get-line-timing":{"line_id","device_date","lang"},
}
PLACES={"cuba":(4.80435316,-75.73949495),"dosquebradas":(4.83561485,-75.66836168)}
class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None
class AccessDenied(RuntimeError):pass
def save(p,obj):p.write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding="utf-8")
def objects(x):
    if isinstance(x,dict):
        yield x
        for v in x.values():yield from objects(v)
    elif isinstance(x,list):
        for v in x:yield from objects(v)
def intid(x):
    if isinstance(x,bool):return None
    if isinstance(x,(int,str)) and str(x).isdigit() and 0<int(x)<=2147483647:return int(x)
    return None
def public_fields(x):
    # Restrict artifacts to transport fields; no account or credential values.
    allowed={"success","error_code","data","lines","line","journeys","journey","companies","company","stops","stop_id","stop_name","stop_code","latitude","longitude","sequance","line_id","line_code","line_name","line_color_code","journey_id","journey_code","journey_name","working_time","working_weekdays","mon","tue","wed","thu","fri","sat","sun","stops_data","polyline","geojson","last_route_update","schedule_time","schedule_time_type","time_control","from_time","to_time","each","stop_time","company_id","company_name","type","coordinates","geometry","features","properties","id"}
    if isinstance(x,dict):return {k:public_fields(v) for k,v in x.items() if k in allowed}
    if isinstance(x,list):return [public_fields(v) for v in x]
    return x
class Probe:
    def __init__(self,out,response_filter=public_fields):
        self.out=out;out.mkdir(parents=True,exist_ok=True);self.reports=[];self.response_filter=response_filter
    def call(self,label,endpoint,fields):
        if endpoint not in FIELDS or set(fields)!=FIELDS[endpoint]:raise ValueError("Non-whitelisted request")
        if self.reports:time.sleep(2)
        report={"label":label,"endpoint":endpoint,"fields":fields};self.reports.append(report)
        req=Request(BASE+endpoint,data=urlencode(fields).encode(),headers={"User-Agent":"ColombiaTransit public transport research/1.0","Accept":"application/json","Content-Type":"application/x-www-form-urlencoded"},method="POST")
        try:
            with build_opener(NoRedirect()).open(req,timeout=25) as r:
                raw=r.read(8*1024*1024+1);report.update(status=r.status,content_type=r.headers.get("Content-Type",""),bytes=len(raw))
            if len(raw)>8*1024*1024:raise ValueError("Response too large")
            data=json.loads(raw)
            if not isinstance(data,(dict,list)):raise ValueError("Unexpected JSON type")
            report.update(sha256=hashlib.sha256(raw).hexdigest(),success=data.get("success") if isinstance(data,dict) else None,error_code=data.get("error_code") if isinstance(data,dict) else None)
            if isinstance(data,dict):
                msg=str(data.get("message","")).lower()
                if any(x in msg for x in ("token","unauthoriz","autorizaci","authentication","autenticaci","forbidden","credencial","access denied","acceso denegado","api key")) or str(data.get("error_code")) in {"401","403"}:
                    raise AccessDenied("API indicates authentication/access requirement")
                if data.get("success") in (0,False,"0","false"):
                    report["result"]="application_rejected"
                    return None
            filtered=self.response_filter(data)
            save(self.out/(label+".json"),filtered)
            report["result"]="json"
            return filtered
        except HTTPError as e:
            report.update(status=e.code,result="http_error")
            if e.code in (401,403,429) or 300<=e.code<400:raise AccessDenied("Server denied, redirected or rate-limited the probe")
            return None
        except (URLError,TimeoutError,ValueError) as e:
            report.update(result="unavailable_or_invalid",error_type=type(e).__name__)
            return None
        finally:
            save(self.out/"summary.json",self.reports)
            print("BUSAE_PROBE",json.dumps(report,ensure_ascii=False),flush=True)
def main():
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    probe=Probe(a.out);pairs=set()
    try:
        for place,(lat,lon) in PLACES.items():
            nearby=probe.call(place+"-nearby","stops/nearer-stops",{"latitude":lat,"longitude":lon,"lang":"es"})
            if nearby is None:continue
            ids=list(dict.fromkeys(i for x in objects(nearby) if (i:=intid(x.get("stop_id"))) is not None))
            if not ids:continue
            # One returned stop per interchange; no guessed IDs or enumeration.
            info=probe.call(place+"-lines","line/get-lines-info",{"stop_id":ids[0],"lang":"es"})
            for obj in objects(info):
                l,j=intid(obj.get("line_id")),intid(obj.get("journey_id"))
                if l and j:pairs.add((l,j))
        for l,j in sorted(pairs)[:3]:
            for kind,endpoint,fields in [
                ("stops","stops/stops-journey",{"line_id":l,"journey_id":j}),
                ("shape","line/journey-polyline-v2",{"line_id":l,"journey_id":j}),
                ("timing","line/get-line-timing",{"line_id":l,"device_date":datetime.date.today().isoformat(),"lang":"es"})]:
                probe.call(f"{l}-{j}-{kind}",endpoint,fields)
    except AccessDenied:
        print("BUSAE_ACCESS_BLOCKED: stop; no token, account, redirect or alternate endpoint used",flush=True)
    finally:
        save(a.out/"summary.json",probe.reports)
if __name__=="__main__":main()
