"""Review direction-specific slices of source paths; preserve original stops and coordinates."""
import argparse, csv, hashlib, json, math
from pathlib import Path
from audit_busae_patterns import geometry
from collect_busae_feeders import xy

UPIT_SHA="7f70bbc3b25a29b64afc3d416f1d6b0fad873cab8ca370f17e5e66ec7a8ca7fa"
FALLBACKS={9305:23,9307:19}
# Review proposals only. Values are original 1-based stop sequence numbers.
PROPOSALS={
    9275:[*range(1,41),42,41,*range(43,49)],
    9281:[1,2,3,4,5,22,6,21,*range(7,21),23],
    9299:[*range(1,12),13,14,15,16,12,*range(17,21)],
}
def distance(a,b):return math.dist(xy(a),xy(b))
def stop_point(s):return (float(s["longitude"]),float(s["latitude"]))
def source_segments(path):
    chain=0.;out=[]
    for i,(a,b) in enumerate(zip(path,path[1:])):
        x,y=xy(a),xy(b);length=math.dist(x,y)
        if length:
            out.append((i,x,y,length,chain));chain+=length
    return out,chain

def ordered(path,stops,tol=50,first_end=False,last_end=False):
    """Minimum squared offsets, monotonically increasing chainage; no stop rearrangement."""
    segs,length=source_segments(path);states=[]
    for i,s in enumerate(stops):
        x,y=xy(stop_point(s));cand=[]
        for n,a,b,d,chain in segs:
            dx=b[0]-a[0];dy=b[1]-a[1]
            t=max(0,min(1,((x-a[0])*dx+(y-a[1])*dy)/d**2))
            offset=math.hypot(x-a[0]-t*dx,y-a[1]-t*dy)
            along=chain+t*d
            if offset>tol or (first_end and i==0 and along>150) or (last_end and i==len(stops)-1 and along<length-150):continue
            cand.append((offset,along,n,t))
        cand.sort(key=lambda v:v[1])
        if i==0:
            states=[(v[1],v[0]**2,[v]) for v in cand]
        else:
            nxt=[];k=0;best=None
            for v in cand:
                while k<len(states) and states[k][0]<=v[1]+.01:
                    if best is None or states[k][1]<best[1]:best=states[k]
                    k+=1
                if best is not None:nxt.append((v[1],best[1]+v[0]**2,best[2]+[v]))
            states=nxt
        if not states:return None,i+1
    return min(states,key=lambda x:x[1])[2],None

def slice_path(path,first,last):
    """Clip only on existing source segments; keep original interior vertices."""
    _,_,i,t=first;_,_,j,u=last
    def coord(n,f):
        return [path[n][k]+f*(path[n+1][k]-path[n][k]) for k in (0,1)]
    points=[coord(i,t),*[list(p[:2]) for p in path[i+1:j+1]],coord(j,u)]
    out=[]
    for p in points:
        if not out or p!=out[-1]:out.append(p)
    if len(out)<2:raise ValueError("Degenerate direction slice")
    return out

def inspect(path,stops,fmt,tol=50):
    segs,length=source_segments(path)
    first_end=distance(path[0],stop_point(stops[0]))<100
    last_end=distance(path[-1],stop_point(stops[-1]))<100
    matched,failed=ordered(path,stops,tol,first_end,last_end)
    report={"source_length_m":round(length,1),"source_start_to_first_stop_m":round(distance(path[0],stop_point(stops[0])),1),"source_end_to_last_stop_m":round(distance(path[-1],stop_point(stops[-1])),1),"failed_at_sequence":failed}
    if not matched:return report,None
    report.update(max_offset_m=round(max(v[0] for v in matched),1),first_chainage_m=round(matched[0][1],1),last_chainage_m=round(matched[-1][1],1),projections=[{"original_sequence":s["sequance"],"stop_id":s["stop_id"],"name":s["stop_name"],"chainage_m":round(v[1],2),"offset_m":round(v[0],2)} for s,v in zip(stops,matched)])
    # Keep a source endpoint when it already serves the expected end; slice only the surplus.
    first=(0.,0.,0,0.) if first_end else matched[0]
    last=(0.,length,len(path)-2,1.) if last_end else matched[-1]
    clipped=slice_path(path,first,last)
    report["direction_length_m"]=round(source_segments(clipped)[1],1)
    report["trimmed"]=not(first_end and last_end)
    return report,clipped

def original_ways(rel):
    stop_roles={"stop","stop_entry_only","stop_exit_only","platform","platform_entry_only","platform_exit_only"}
    ways=[[(p["lon"],p["lat"]) for p in m["geometry"]] for m in rel["members"] if m["type"]=="way" and m.get("role","") not in stop_roles]
    if not ways or any(len(w)<2 for w in ways):raise ValueError("Missing or short original way")
    states=[(0.,[ways[0]]),(0.,[ways[0][::-1]])]
    for w in ways[1:]:
        states=[min(((cost+distance(path[-1][-1],v[0]),path+[v]) for cost,path in states),key=lambda t:t[0]) for v in (w,w[::-1])]
    gaps,paths=min(states,key=lambda t:t[0])
    # Never bridge a missing segment with a straight line.
    if gaps>0.1:raise ValueError("Original relation ways do not join exactly")
    return [p for i,w in enumerate(paths) for p in (w if i==0 else w[1:])]

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--source",type=Path,required=True)
    parser.add_argument("--upit",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--osm",action="store_true")
    args=parser.parse_args();args.out.mkdir(parents=True,exist_ok=True)
    raw=args.upit.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=UPIT_SHA:raise ValueError("UPIT checksum mismatch")
    upit={f["attributes"]["objectid"]:f for f in json.loads(raw)["features"]}
    def read(name):return json.loads((args.source/name).read_text())
    rows=[];features=[]
    for line in read("feeder-report.json"):
        for j in line["journeys"]:
            jid=j["journey_id"];prefix=f"{line['line_id']}-{jid}"
            stops=read(prefix+"-stops.json")["data"]
            if [int(s["sequance"]) for s in stops]!=list(range(1,len(stops)+1)):raise ValueError("Original sequence changed")
            fmt,paths=geometry(read(prefix+"-shape.json")["data"])
            if fmt=="missing" and jid in FALLBACKS:
                fmt="upit_original_loop";paths=upit[FALLBACKS[jid]]["geometry"]["paths"]
            item={"ref":line["ref"],"name":line["name"],"line_id":line["line_id"],"journey_id":jid,"scope":line["scope"],"source_format":fmt,"stops":len(stops)}
            rows.append(item)
            if len(paths)!=1:
                item["status"]="missing_or_multipart_review";continue
            path=paths[0];rep,clipped=inspect(path,stops,fmt)
            item.update(rep)
            if clipped:
                item["status"]="direction_candidate" if rep["trimmed"] or fmt=="upit_original_loop" else "original_direction_geometry"
                features.append({"type":"Feature","properties":{"journey_id":jid,"ref":line["ref"],"source":fmt,"status":item["status"]},"geometry":{"type":"LineString","coordinates":clipped}})
            elif jid in PROPOSALS:
                order=PROPOSALS[jid]
                if sorted(order)!=list(range(1,len(stops)+1)):raise ValueError("Stop proposal does not preserve all original occurrences")
                proposal,shape=inspect(path,[stops[i-1] for i in order],fmt)
                item.update(status="stop_order_review",proposed_original_sequences=order,proposed_projection=proposal)
                if shape:features.append({"type":"Feature","properties":{"journey_id":jid,"ref":line["ref"],"source":fmt,"status":"unapproved_stop_order_proposal"},"geometry":{"type":"LineString","coordinates":shape}})
            else:
                item["status"]="geometry_review"
                if jid==9307:
                    relaxed,_=inspect(path,stops,fmt,100)
                    item["upit_diagnostic_100m"]=relaxed
            print("BUSAE_DIRECTION_REVIEW",json.dumps({k:v for k,v in item.items() if k not in {"projections","proposed_projection","upit_diagnostic_100m"}},ensure_ascii=False),flush=True)
    assert len(rows)==92
    def save(name,obj):(args.out/name).write_text(json.dumps(obj,ensure_ascii=False,indent=2))
    save("review.json",rows)
    save("direction-candidates.geojson",{"type":"FeatureCollection","features":features})
    summary={"patterns":len(rows),"original_direction_geometry":sum(r["status"]=="original_direction_geometry" for r in rows),"direction_candidates":sum(r["status"]=="direction_candidate" for r in rows),"order_review":[r["journey_id"] for r in rows if r["status"]=="stop_order_review"],"geometry_review":[r["journey_id"] for r in rows if r["status"]=="geometry_review"],"limitations":"Source slices and proposals only; no stop reordering applied, no GTFS or publication, no inferred schedules."}
    save("summary.json",summary)
    print("BUSAE_DIRECTION_SUMMARY",json.dumps(summary),flush=True)
    if args.osm:
        # Exact identified D14 relation only, private server, no routing or road generation.
        from private_overpass import query_overpass
        raw,result=query_overpass("[out:json][timeout:60];relation(id:9833023);out geom;")
        (args.out/"d14-osm-original.json").write_bytes(raw)
        rels=[r for r in result["elements"] if r["type"]=="relation" and r["id"]==9833023]
        if len(rels)!=1 or rels[0]["tags"].get("ref")!="D14":raise ValueError("Unexpected OSM route")
        path=original_ways(rels[0]);stops=read("5674-9307-stops.json")["data"]
        rep,shape=inspect(path,stops,"osm_original_loop")
        if not shape:rep["diagnostic_100m"],_=inspect(path,stops,"osm_original_loop",100)
        rep.update(relation_id=9833023,sha256=hashlib.sha256(raw).hexdigest(),attribution="© OpenStreetMap contributors, ODbL")
        save("d14-osm-review.json",rep)
        if shape:save("d14-osm-direction-candidate.geojson",{"type":"Feature","properties":{"journey_id":9307,"source":"OSM","status":"direction_candidate"},"geometry":{"type":"LineString","coordinates":shape}})
        print("BUSAE_D14_OSM",json.dumps(rep,ensure_ascii=False),flush=True)
if __name__=="__main__":main()
