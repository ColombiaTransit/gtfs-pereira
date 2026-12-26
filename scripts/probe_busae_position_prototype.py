"""Bounded public passenger calls; output only aggregate evidence and private in-memory protobuf."""
import sys,json,time,datetime,hashlib,secrets
from pathlib import Path
from urllib.request import Request,build_opener
from urllib.parse import urlencode
from urllib.error import HTTPError,URLError
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from scripts.probe_busae_realtime import NoRedirect,COT
from scripts.research_busae_vehicle_positions import shapes_by_route,validate,build_feed

def main():
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out-dir',type=Path,required=True)
    p.add_argument('--gtfs',type=Path,required=True)
    a=p.parse_args()
    out=a.out_dir
    out.mkdir(parents=True,exist_ok=True)
    result={'requests':[]};records=[];stop=False
    def call(endpoint,fields,route):
     nonlocal stop
     if result['requests']:time.sleep(2)
     assert endpoint in ('line/synoptic-service','buses/get-bus-details')
     r={'endpoint':endpoint,'route_id_candidate':route,'observed_at':datetime.datetime.now(COT).isoformat()}
     result['requests'].append(r)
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
      if e.code in (401,403,429) or 300<=e.code<400:stop=True
      return None
     except (URLError,TimeoutError,ValueError,RuntimeError) as e:
      r['error']=type(e).__name__
      if isinstance(e,RuntimeError):stop=True
      return None
    shapes=shapes_by_route(a.gtfs)
    try:
     # Explicit source lines and journeys already obtained; route-family mappings
     # previously verified against names and ordered stops (C4 previous archive).
     for lid,jid,rid in [(7996,9861,'mb-centro'),(7967,9762,'mb-r1'),(5628,9261,'mb-c4')]:
      if stop:break
      data=call('line/synoptic-service',{'line_id':lid,'journey_id':jid},rid)
      ids=[str(r['bus_id']) for r in data if isinstance(r,dict) and str(r.get('bus_id','')).isdigit() and str(r['bus_id'])!='0'] if isinstance(data,list) else []
      result['requests'][-1]['source_vehicle_count']=len(set(ids))
      if not ids:continue
      # Only one returned vehicle ID per route, never saved to public evidence.
      bid=ids[0]
      data=call('buses/get-bus-details',{'bus_ids':bid,'lang':'es'},rid)
      matched=[r for r in data if isinstance(r,dict) and str(r.get('bus_id'))==bid] if isinstance(data,list) else []
      result['requests'][-1]['matched_count']=len(matched)
      if len(matched)!=1:continue
      record={k:matched[0].get(k) for k in ('latitude','longitude','log_time')}
      record.update(route_id=rid,vehicle_id=bid)
      reason,dist=validate(record,shapes,int(time.time()))
      result['requests'][-1]['immediate_gate']=reason
      result['requests'][-1]['distance_metres']=round(dist,1) if dist is not None else None
      ts=record.get('log_time')
      result['requests'][-1]['age_seconds']=int(time.time())-ts if isinstance(ts,int) else None
      records.append(record)
      print(rid,reason,'distance',result['requests'][-1]['distance_metres'],'age',result['requests'][-1]['age_seconds'],flush=True)
    finally:
     from google.transit import gtfs_realtime_pb2 as pb
     feed,audit=build_feed(records,shapes,int(time.time()),secrets.token_bytes(32))
     payload=feed.SerializeToString();decoded=pb.FeedMessage.FromString(payload)
     result['prototype']={'entity_count':len(decoded.entity),'byte_count':len(payload),'roundtrip_initialized':decoded.IsInitialized(),'audit':audit,'no_raw_payload_saved':True}
     (out/'position-prototype-sample.json').write_text(json.dumps(result,indent=2)+'\n')
     print(json.dumps(result['prototype'],indent=2))

if __name__ == '__main__':
    main()
