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
    p.add_argument('--catalogue',type=Path,required=True)
    a=p.parse_args()
    out=a.out_dir
    out.mkdir(parents=True,exist_ok=True)
    cat=json.loads(a.catalogue.read_text())
    known={int(x['id']):x for x in cat['lines']}
    # All IDs explicitly present in today's catalogue.
    targets=[7994,7995,7996,7964,7967,7965,7966]
    report=[]
    allowed={'line/get-line-timing':{'line_id','device_date','lang'},'line/synoptic-service':{'line_id','journey_id'},'stops/stops-journey':{'line_id','journey_id'},'stops/next-bus':{'journey_id','stop_id','date_time','lang'}}
    def call(endpoint,fields):
     assert endpoint in allowed and set(fields)==allowed[endpoint]
     if report:time.sleep(2)
     now=datetime.datetime.now(COT)
     if not 360<=now.hour*60+now.minute<1200:raise RuntimeError('outside conservative window')
     r={'endpoint':endpoint,'fields':fields,'observed_at':now.isoformat()}
     report.append(r)
     try:
      req=Request('https://pereira.busae.com/service_v5/'+endpoint,data=urlencode(fields).encode(),headers={'Accept':'application/json','User-Agent':'ColombiaTransit public transport research/1.0'})
      with build_opener(NoRedirect()).open(req,timeout=18) as res:
       raw=res.read(2*1024*1024+1);r['http_status']=res.status
      if len(raw)>2*1024*1024:raise RuntimeError('response too large')
      val=json.loads(raw);r['sha256']=hashlib.sha256(raw).hexdigest();r['bytes']=len(raw)
      if not isinstance(val,dict):raise RuntimeError('unexpected JSON')
      msg=str(val.get('message','')).lower()
      if any(s in msg for s in ('unauthor','token','forbidden','no autoriz','rate limit')):raise RuntimeError('access denied')
      return val
     except HTTPError as e:
      r['http_status']=e.code
      if e.code in (401,403,429) or 300<=e.code<400:raise RuntimeError('access denied or redirect')
      return None
     except (URLError,TimeoutError,ValueError) as e:
      r['error']=type(e).__name__
      return None
    def save(): (out/'trunk-cable-sample.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    def rows(v):
     if isinstance(v,dict):
      yield v
      for x in v.values():yield from rows(x)
     elif isinstance(v,list):
      for x in v:yield from rows(x)
    try:
     journeys={}
     for lid in targets:
      assert lid in known
      val=call('line/get-line-timing',{'line_id':lid,'device_date':datetime.datetime.now(COT).date().isoformat(),'lang':'es'})
      entries=[]
      for row in rows(val):
       jid=row.get('journey_id')
       if str(jid).isdigit():
        entries.append({'journey_id':int(jid),'journey_name':row.get('journey_name'),'schedule_time_type':row.get('schedule_time_type'),'schedule_rows':len(row['schedule_time']) if isinstance(row.get('schedule_time'),list) else None})
      journeys[lid]=list({j['journey_id']:j for j in entries}.values())
      report[-1]['journeys']=journeys[lid];save()
      print('timing',lid,journeys[lid],flush=True)
     for lid in targets[:4]:
      for j in journeys[lid][:2]:
       jid=j['journey_id']
       val=call('line/synoptic-service',{'line_id':lid,'journey_id':jid})
       report[-1]['summary']=summarize(val) if val else None;save();print('synoptic',lid,jid,report[-1]['summary'],flush=True)
       # Only first explicitly returned journey per line: obtain ordered stops and one next-bus result.
       if j != journeys[lid][0]:continue
       val=call('stops/stops-journey',{'line_id':lid,'journey_id':jid})
       data=val.get('data') if isinstance(val,dict) else None
       stops=[{'stop_id':str(s['stop_id']),'sequence':s.get('sequance')} for s in data if isinstance(s,dict) and str(s.get('stop_id','')).isdigit()] if isinstance(data,list) else []
       report[-1]['stops']=stops;save();print('stops',lid,jid,len(stops),flush=True)
       if stops:
        sid=stops[min(2,len(stops)-1)]['stop_id']
        val=call('stops/next-bus',{'journey_id':jid,'stop_id':sid,'date_time':datetime.datetime.now(COT).strftime('%Y-%m-%d %H:%M:%S'),'lang':'es'})
        report[-1]['summary']=summarize(val) if val else None
        # Inspect validity only; no coordinate values/vehicle identities retained.
        checks=[]
        for row in rows(val.get('data') if isinstance(val,dict) else None):
         if 'latitude' not in row or 'longitude' not in row:continue
         try:
          lat=float(row['latitude']);lon=float(row['longitude'])
          checks.append({'zero_pair':lat==0 and lon==0,'regional_scales':[s for s in (1,100000,1000000,10000000) if 4.5<=lat/s<=5.2 and -76.2<=lon/s<=-75.3], 'log_time_type':type(row.get('log_time')).__name__})
         except (ValueError,TypeError):checks.append({'unparseable_coordinates':True})
        report[-1]['coordinate_checks']=checks;save();print('next',lid,jid,report[-1]['summary'],checks,flush=True)
    finally:save()

if __name__ == '__main__':
    main()
