"""One synoptic lookup, then two single-vehicle details calls; no raw identifiers retained."""
import sys,json,time,datetime,hashlib,math
from pathlib import Path
from urllib.request import Request,build_opener
from urllib.parse import urlencode
from urllib.error import HTTPError,URLError
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from scripts.probe_busae_realtime import NoRedirect,COT

def main():
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out-dir',type=Path,required=True)
    a=p.parse_args()
    out=a.out_dir
    out.mkdir(parents=True,exist_ok=True)
    result={'observations':[]}
    def call(endpoint,fields):
     assert endpoint in ('line/synoptic-service','buses/get-bus-details')
     r={'endpoint':endpoint,'observed_at':datetime.datetime.now(COT).isoformat()}
     result['observations'].append(r)
     try:
      req=Request('https://pereira.busae.com/service_v5/'+endpoint,data=urlencode(fields).encode(),headers={'Accept':'application/json','User-Agent':'ColombiaTransit public transport research/1.0'})
      with build_opener(NoRedirect()).open(req,timeout=18) as res:
       raw=res.read(1024*1024+1);r['http_status']=res.status
      if len(raw)>1024*1024:raise RuntimeError('oversize')
      d=json.loads(raw)
      if not isinstance(d,dict):raise RuntimeError('unexpected JSON')
      msg=str(d.get('message','')).lower()
      if any(s in msg for s in ('unauthor','token','forbidden','no autoriz','rate limit')):raise RuntimeError('access denied')
      r['sha256']=hashlib.sha256(raw).hexdigest();r['bytes']=len(raw)
      return d.get('data')
     except HTTPError as e:
      r['http_status']=e.code
      if e.code in (401,403,429) or 300<=e.code<400:raise RuntimeError('access denied')
      return None
     except (URLError,TimeoutError,ValueError) as e:
      r['error']=type(e).__name__
      return None
    def check(rows,bid):
     now=datetime.datetime.now(COT)
     meta=result['observations'][-1]
     valid=[]
     for r in rows if isinstance(rows,list) else []:
      if not isinstance(r,dict) or str(r.get('bus_id'))!=bid:continue
      t=r.get('log_time')
      try:
       lat,lon=float(r['latitude']),float(r['longitude'])
       region=4.5<=lat<=5.2 and -76.2<=lon<=-75.3
      except (KeyError,ValueError,TypeError):
       lat=lon=None;region=False
      age=round(now.timestamp()-t) if isinstance(t,(int,float)) and not isinstance(t,bool) and t>0 else None
      meta['vehicle_id_matches_request']=True
      meta['coordinate_region_valid']=region
      meta['coordinate_zero_pair']=lat==0 and lon==0
      meta['log_time_unit_app']='Unix seconds'
      meta['age_seconds']=age
      meta['time_not_future']=age is not None and age>=0
      meta['fresh_within_90_seconds']=age is not None and 0<=age<=90
      meta['current_stop_id']=str(r.get('current_stop_id')) if str(r.get('current_stop_id')).isdigit() else None
      meta['eta_field_present']=any(k in r and r[k] is not None for k in ('eta_minutes','eta_seconds'))
      if region:valid.append((lat,lon,t))
     return valid[0] if valid else None
    def distance(a,b):
     phi=math.radians((a[0]+b[0])/2)
     return round(111195*math.hypot(a[0]-b[0],(a[1]-b[1])*math.cos(phi)),1)
    try:
     data=call('line/synoptic-service',{'line_id':7996,'journey_id':9861})
     ids=[str(r['bus_id']) for r in data if isinstance(r,dict) and str(r.get('bus_id','')).isdigit() and str(r['bus_id'])!='0'] if isinstance(data,list) else []
     result['observations'][-1]['source_route_id']=7996;result['observations'][-1]['journey_id']=9861
     result['observations'][-1]['vehicle_count']=len(set(ids))
     if ids:
      bid=ids[0];time.sleep(2)
      a=check(call('buses/get-bus-details',{'bus_ids':bid,'lang':'es'}),bid)
      time.sleep(20)
      b=check(call('buses/get-bus-details',{'bus_ids':bid,'lang':'es'}),bid)
      if a and b:result['comparison']={'same_vehicle':True,'coordinate_change_metres':distance(a,b),'log_time_change_seconds':b[2]-a[2] if isinstance(a[2],(int,float)) and isinstance(b[2],(int,float)) else None}
    finally:
     (out/'gps-age-sample.json').write_text(json.dumps(result,indent=2)+'\n')
     print(json.dumps(result,indent=2))

if __name__ == '__main__':
    main()
