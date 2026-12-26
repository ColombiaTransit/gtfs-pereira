import sys,json,time,datetime,hashlib
from pathlib import Path
from urllib.request import Request,build_opener
from urllib.parse import urlencode
from urllib.error import HTTPError,URLError
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from scripts.probe_busae_realtime import NoRedirect, COT, summarize

def main():
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out-dir',type=Path,required=True)
    a=p.parse_args()
    out=a.out_dir
    out.mkdir(parents=True,exist_ok=True)
    report=[]; calls=0
    def call(endpoint, fields, confidential=False):
     nonlocal calls
     allow={'line/synoptic-service':{'line_id','journey_id'},'line/get-line-timing':{'line_id','device_date','lang'},'buses/get-bus-details':{'bus_ids','lang'}}
     assert endpoint in allow and set(fields)==allow[endpoint]
     if calls:time.sleep(2)
     calls+=1
     r={'endpoint':endpoint,'fields':{k:v for k,v in fields.items() if k!='bus_ids'},'observed_at':datetime.datetime.now(COT).isoformat()}
     if confidential:r['requested_vehicle_count']=1
     report.append(r)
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
      if e.code in (401,403,429) or 300<=e.code<400:raise RuntimeError('access denied or redirect')
      return None
     except (URLError,TimeoutError,ValueError) as e:
      r['error']=type(e).__name__
      return None
    def save(): (out/'final-sample.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    def ids(data):
     return {str(r['bus_id']):str(r.get('stop_id','')) for r in data if isinstance(r,dict) and str(r.get('bus_id','')).isdigit() and str(r.get('bus_id'))!='0'} if isinstance(data,list) else {}
    try:
     for lid,jid in [(7967,9762),(7967,9763),(7965,9758)]:
      data=call('line/synoptic-service',{'line_id':lid,'journey_id':jid});report[-1]['summary']=summarize(data);save();print('nominal',lid,jid,report[-1]['summary'],flush=True)
     data=call('line/get-line-timing',{'line_id':7964,'device_date':datetime.datetime.now(COT).date().isoformat(),'lang':'es'})
     report[-1]['schedule']=[{'journey_id':r.get('journey_id'),'schedule_time_type':r.get('schedule_time_type'),'schedule_time':[{k:s[k] for k in ('from_time','to_time','each') if k in s} for s in r.get('schedule_time',[]) if isinstance(s,dict)],'working_weekdays':{k:v for k,v in r.get('working_weekdays',{}).items() if k in ('mon','tue','wed','thu','fri','sat','sun')} if isinstance(r.get('working_weekdays'),dict) else None} for r in data if isinstance(r,dict)] if isinstance(data,list) else []
     save();print('cable timing',report[-1]['schedule'],flush=True)
     data=call('line/synoptic-service',{'line_id':7996,'journey_id':9861}); first=ids(data);report[-1]['summary']=summarize(data);save();print('centro A',len(first),flush=True)
     if first:
      data=call('buses/get-bus-details',{'bus_ids':next(iter(first)),'lang':'es'},confidential=True)
      report[-1]['summary']=summarize(data)
      checks=[]
      for row in data if isinstance(data,list) else []:
       if not isinstance(row,dict):continue
       if 'latitude' in row and 'longitude' in row:
        try:
         lat=float(row['latitude']);lon=float(row['longitude'])
         checks.append({'zero_pair':lat==0 and lon==0,'regional':4.5<=lat<=5.2 and -76.2<=lon<=-75.3})
        except (ValueError,TypeError):checks.append({'unparseable':True})
      report[-1]['coordinate_checks']=checks
      save();print('details',report[-1]['summary'],checks,flush=True)
      time.sleep(20)
      data=call('line/synoptic-service',{'line_id':7996,'journey_id':9861});second=ids(data)
      report[-1]['summary']=summarize(data);common=set(first)&set(second);report[-1]['comparison']={'first_count':len(first),'second_count':len(second),'common_ids':len(common),'changed_stop_ids':sum(first[i]!=second[i] for i in common),'unchanged_stop_ids':sum(first[i]==second[i] for i in common)}
      save();print('centro B',report[-1]['comparison'],flush=True)
    finally:save()

if __name__ == '__main__':
    main()
