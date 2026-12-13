"""Offline shape/stop detour diagnostics. No geometry changes or automatic repairs."""
import argparse,csv,io,json,math,zipfile
from collections import Counter,defaultdict
from pathlib import Path
from review_busae_directions import ordered
from collect_busae_feeders import xy

def length(p):return sum(math.dist(xy(a),xy(b)) for a,b in zip(p,p[1:]))
def stop_point(s):return float(s["stop_lon"]),float(s["stop_lat"])

def exact_loop_review(path,stops,jid):
    from shapely.geometry import LineString
    tol=100 if jid==9307 else 50
    old,failed=ordered(path,stops,tol)
    if old is None:raise ValueError(f"Input stop order not projectable: {jid}/{failed}")
    vertices=defaultdict(list)
    for i,p in enumerate(path):vertices[tuple(p)].append(i)
    result=[]
    for occurrences in vertices.values():
        for k,i in enumerate(occurrences):
            for j in occurrences[k+1:]:
                if i==0 or j==len(path)-1:continue
                removed=LineString([xy(q) for q in path[i:j+1]])
                if removed.length<100:continue
                candidate=path[:i+1]+path[j+1:]
                retained=LineString([xy(q) for q in candidate])
                cover=removed.intersection(retained.buffer(30)).length/removed.length
                if cover<.95:
                    status="retain_distinct_corridor"
                else:
                    new,failed=ordered(candidate,stops,tol)
                    status="candidate_for_manual_review" if new is not None and all(x[0]<=y[0]+1 for x,y in zip(new,old)) else "retain_stop_fit_worsens"
                result.append({"journey_id":jid,"first_vertex":i,"last_vertex":j,"loop_length_m":round(removed.length,2),"overlap_ratio":round(cover,4),"status":status})
    return result

def classify_segment(along,direct):
    if along>=1000 and along/max(direct,1)>2:return "detour_review"
    if along>=1500:return "long_spacing_review"
    return None

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--draft",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(a.draft/"pereira-feeders-research.zip") as z:
        tables={n:list(csv.DictReader(io.StringIO(z.read(n).decode("utf-8-sig")))) for n in z.namelist()}
    stops={s["stop_id"]:s for s in tables["stops.txt"]}
    routes={r["route_id"]:r["route_short_name"] for r in tables["routes.txt"]}
    trips={t["trip_id"]:t for t in tables["trips.txt"] if t["service_id"]=="megabus:weekday"}
    patterns=defaultdict(list);shapes=defaultdict(list)
    for s in tables["stop_times.txt"]:
        if s["trip_id"] in trips:patterns[s["trip_id"]].append(s)
    for s in tables["shapes.txt"]:shapes[s["shape_id"]].append(s)
    rows=[];loops=[]
    for tid,t in trips.items():
        jid=int(t["shape_id"].rsplit(":",1)[1])
        seq=sorted(patterns[tid],key=lambda s:int(s["stop_sequence"]))
        path=[(float(s["shape_pt_lon"]),float(s["shape_pt_lat"])) for s in sorted(shapes[t["shape_id"]],key=lambda s:int(s["shape_pt_sequence"]))]
        points=[{"longitude":stops[s["stop_id"]]["stop_lon"],"latitude":stops[s["stop_id"]]["stop_lat"]} for s in seq]
        loops.extend(exact_loop_review(path,points,jid))
        for x,y in zip(seq,seq[1:]):
            if not x["shape_dist_traveled"] or not y["shape_dist_traveled"]:continue
            along=float(y["shape_dist_traveled"])-float(x["shape_dist_traveled"])
            s1,s2=stops[x["stop_id"]],stops[y["stop_id"]]
            direct=math.dist(xy(stop_point(s1)),xy(stop_point(s2)))
            classification=classify_segment(along,direct)
            if classification:
                rows.append({"route_ref":routes[t["route_id"]],"journey_id":jid,"trip_id":tid,"from_stop_id":x["stop_id"],"to_stop_id":y["stop_id"],"from_sequence":int(x["stop_sequence"]),"to_sequence":int(y["stop_sequence"]),"from_name":s1["stop_name"],"to_name":s2["stop_name"],"shape_length_m":round(along,2),"direct_distance_m":round(direct,2),"ratio":round(along/max(direct,1),2),"classification":classification})
    rows.sort(key=lambda r:(r["classification"]!="detour_review",-r["ratio"]))
    summary={"patterns":len(trips),"segment_classifications":dict(Counter(r["classification"] for r in rows)),"closed_loop_review_count":len(loops),"additional_removable_loop_candidates":sum(r["status"]=="candidate_for_manual_review" for r in loops),"detour_routes":sorted({r["route_ref"] for r in rows if r["classification"]=="detour_review"}),"limitations":"Heuristics, not validator errors. Road layout and long rural sections may legitimately cause large ratios. No stop, shape, time or RT mapping changed."}
    for name,obj in (("interstop-geometry-review.json",rows),("closed-loop-review.json",loops),("geometry-review-summary.json",summary)):
        (a.out/name).write_text(json.dumps(obj,ensure_ascii=False,indent=2))
    print("GEOMETRY_OUTLIER_REVIEW",json.dumps(summary),flush=True)
if __name__=="__main__":main()
