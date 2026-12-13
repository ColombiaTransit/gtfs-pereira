"""Select review candidates for all feeder directions, preferring intact source loops.

No source mutation, road routing, stop coordinate changes or implicit schedule generation.
"""
import argparse,json,math
from pathlib import Path
from collections import Counter
from audit_busae_patterns import geometry
from review_busae_directions import ordered,slice_path,source_segments
from refine_busae_candidates import ORDERS
from collect_busae_feeders import xy

def length(p):return source_segments(p)[1]

def pair_from_loop(path,patterns,tol=50):
    out=[]
    for jid,stops in patterns:
        hits,failed=ordered(path,stops,tol)
        if hits is None:return None
        first,last=hits[0],hits[-1]
        if last[1]<=first[1]:return None
        out.append({"journey_id":jid,"first_chainage":first[1],"last_chainage":last[1],"max_offset_m":max(v[0] for v in hits),"path":slice_path(path,first,last)})
    out.sort(key=lambda x:x["first_chainage"])
    if len(out)!=2:return None
    gap=out[1]["first_chainage"]-out[0]["last_chainage"]
    if abs(gap)>50:return None
    return out

def corridor_coverage(reference,other):
    from shapely.geometry import LineString
    a=LineString([xy(p) for p in reference])
    b=LineString([xy(p) for p in other])
    return a.intersection(b.buffer(30)).length/a.length if a.length else 0

def feature(jid,ref,path,source,status):
    return {"type":"Feature","properties":{"journey_id":jid,"ref":ref,"source":source,"status":status},"geometry":{"type":"LineString","coordinates":path}}

def main():
    p=argparse.ArgumentParser()
    for arg in ("busae","directions","refinement","length_review","out"):p.add_argument("--"+arg.replace("_","-"),type=Path,required=True)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    def read(path):return json.loads(path.read_text())
    def feats(path):return read(path)["features"]
    original={f["properties"]["journey_id"]:f for f in feats(a.directions/"direction-candidates.geojson")}
    original.update({f["properties"]["journey_id"]:f for f in feats(a.refinement/"candidates/candidate-shapes.geojson")})
    alternatives=feats(a.length_review/"source-alternatives.geojson")
    refs={r["ref"]:r for r in read(a.length_review/"report.json")}
    selected=[];report=[]
    for row in read(a.busae/"feeder-report.json"):
        ref=row["ref"];lid=row["line_id"]
        ids=[j["journey_id"] for j in row["journeys"]]
        patterns=[]
        for jid in ids:
            stops=read(a.busae/f"{lid}-{jid}-stops.json")["data"]
            stops=[stops[i-1] for i in ORDERS.get(jid,range(1,len(stops)+1))]
            patterns.append((jid,stops))
        chosen={};meta={"ref":ref,"name":row["name"],"line_id":lid,"patterns":ids}
        # A complete Busae loop is preferable to a separate, potentially inflated polyline.
        for jid in ids:
            fmt,paths=geometry(read(a.busae/f"{lid}-{jid}-shape.json")["data"])
            if fmt!="geojson" or len(paths)!=1:continue
            pair=pair_from_loop(paths[0],patterns)
            if pair is None:continue
            chosen={v["journey_id"]:feature(v["journey_id"],ref,v["path"],f"Busae {jid} original GeoJSON loop","shared_source_loop_candidate") for v in pair}
            meta.update(method="shared_busae_loop",source_journey_id=jid,loop_length_m=round(length(paths[0]),1),max_stop_offset_m=round(max(v["max_offset_m"] for v in pair),2),junction_gap_m=round(pair[1]["first_chainage"]-pair[0]["last_chainage"],2))
            break
        # Compare alternatives only on the same recorded direction of the original UPIT loop.
        if not chosen and ref in refs and refs[ref]["length_review"]:
            candidates={}
            for f in alternatives:
                prop=f["properties"]
                if prop.get("ref")==ref and prop.get("reversed_source_order") is False and prop.get("source")=="UPIT":
                    candidates[prop["journey_id"]]=f
            if set(candidates)==set(ids) and all(j in original for j in ids):
                coverage={str(j):corridor_coverage(candidates[j]["geometry"]["coordinates"],original[j]["geometry"]["coordinates"]) for j in ids}
                meta["upit_candidate_coverage"]={k:round(v,4) for k,v in coverage.items()}
                if min(coverage.values())>=.90:
                    chosen={j:feature(j,ref,candidates[j]["geometry"]["coordinates"],"UPIT original loop","corroborated_upit_candidate") for j in ids}
                    meta["method"]="corroborated_upit_pair"
        if not chosen:
            meta["method"]="retain_busae_direction_candidate"
            for jid in ids:
                if jid in original:chosen[jid]=original[jid]
                elif jid==9307:
                    f=next(f for f in alternatives if f["properties"]["journey_id"]==jid and f["properties"]["status"]=="unresolved_stop_offsets_over_50m")
                    chosen[jid]=f
                    meta["method"]="retain_d14_flagged_candidate"
        if set(chosen)!=set(ids):raise ValueError(f"Missing pattern candidate {lid}")
        selected.extend(chosen.values())
        new=sum(length(f["geometry"]["coordinates"]) for f in chosen.values())
        meta["candidate_pair_length_m"]=round(new,1)
        if ref in refs:
            old=refs[ref]
            meta["previous_pair_length_m"]=old["busae_pair_m"]
            meta["reference_loop_m"]=old["reference_loop_m"]
            meta["candidate_ratio"]=round(new/old["reference_loop_m"],3)
            meta["length_review_remaining"]=new/old["reference_loop_m"]>1.3
        p1,p2=(chosen[i]["geometry"]["coordinates"] for i in ids)
        meta["endpoint_gaps_m"]=[round(math.dist(xy(p1[-1]),xy(p2[0])),1),round(math.dist(xy(p2[-1]),xy(p1[0])),1)]
        report.append(meta)
        print("FEEDER_SELECTION",json.dumps(meta,ensure_ascii=False),flush=True)
    assert len(report)==46 and len(selected)==92
    summary={"lines":len(report),"patterns":len(selected),"selection_methods":dict(Counter(r["method"] for r in report)),"remaining_length_flags":[r["ref"] for r in report if r.get("length_review_remaining")],"unresolved_stop_geometry":[9307],"candidate_only":True,"limitations":"Source slices are geometric candidates, not current schedule or publication approval. Original stop order alternatives and C24 omissions remain unapproved. No routing, interpolation or frequency assumption."}
    for n,obj in (("report.json",report),("summary.json",summary),("selected-review-candidates.geojson",{"type":"FeatureCollection","features":selected})):
        (a.out/n).write_text(json.dumps(obj,ensure_ascii=False,indent=2))
    print("FEEDER_SELECTION_SUMMARY",json.dumps(summary),flush=True)
if __name__=="__main__":main()
