"""Targeted source corridor repairs for 27/37, and updated 43 legal candidates.

Do not turn road-network improvement into an assertion of current service.
Only replace bounded historical subsegments where routing improves the
network fit without leaving the original corridor; keep source endpoints.
"""
import argparse,copy,csv,hashlib,json,math
from pathlib import Path
from collections import defaultdict
import numpy as np
from shapely.geometry import LineString,Point
from shapely.strtree import STRtree
import screen_tpc_historical_alignments as screen
from resolve_tpc_gap_anchors import bus_way,fold,names
from reconstruct_tpc_gap_candidates import RoadIndex,request_route,road_review,get_source
from private_overpass import query_overpass

PINS={"nominal-shapes.geojson":"e0f5f5b79edc7cc726877f26843523d3ba3f743b72673d76934740e7a0a19853","shape-register.json":"5cba7507dd1bc3c01341177d82772bb9acbcf36a7489c291001ce2e4ca5e72d0","west-north-overpass-original.json":"e53b4a00f8e14afa44037736481dcb7ff6522290bf9eb5012d6c2cb4ec772e80","original-roads.json":"483e8030fa33d4fcb3a08d598c664097ad2ddb119272ca37373a482b7b421603"}
def read(p):return json.loads(p.read_text())
def save(p,obj):p.write_text(json.dumps(obj,ensure_ascii=False,indent=2))
def pinned(p):
    b=p.read_bytes()
    if hashlib.sha256(b).hexdigest()!=PINS[p.name]:raise ValueError("Pinned artifact changed: "+p.name)
    return json.loads(b)
def xy(p):return (p[0]*110806,p[1]*111195)
def d(a,b):return math.dist(xy(a),xy(b))
def line(p):return LineString([xy(q) for q in p])
def pct(m,key):return float(m[key] or 0)
def patch(old,rule,index,rs):
    # Choose source vertices as waypoints with a minimum 100m spacing,
    # snapping each to an actual public road within the bounded tolerance.
    pts=[];snaps=[]
    for i,p in enumerate(old):
        if i not in (0,len(old)-1) and pts and d(p,pts[-1])<100:continue
        snap=index.snap(p,rule["max_offset_m"])
        if not snap:
            return None,{"reason":"source_waypoint_not_resolved","vertex":i}
        q=snap["coordinate"]
        if pts and d(q,pts[-1])<2:continue
        pts.append(q);snaps.append({"vertex":i,"source":p,**snap})
    if len(pts)<2:return None,{"reason":"too_few_waypoints"}
    result=request_route(pts)
    new=result["points"]["coordinates"]
    if len(new)<2:return None,{"reason":"empty_route"}
    # Keep exact old splice endpoints; require the router geometry starts
    # and ends close to those points. Short source-side seams are retained
    # and logged, never called an independently routed road.
    end=[d(old[0],new[0]),d(old[-1],new[-1])]
    oldline=line(old);new_line=line(new)
    delta=oldline.hausdorff_distance(new_line)
    oldlen=oldline.length;newlen=new_line.length
    prior=rs.check([old]);after=rs.check([new])
    checks={"endpoint_offsets_le_25m":max(end)<=25,"within_source_corridor":delta<=rule["max_deviation_m"],"length_preserved":.70<=newlen/max(oldlen,1)<=1.35,"road_fit_improvement":pct(after,"road_within_25m_pct_of_inside")>=pct(prior,"road_within_25m_pct_of_inside")+5,"direction_not_degraded":pct(after,"direction_plausible_pct_of_inside")>=pct(prior,"direction_plausible_pct_of_inside")-2}
    report={"old_m":round(oldlen,2),"new_m":round(newlen,2),"hausdorff_m":round(delta,2),"endpoint_offsets_m":[round(x,2) for x in end],"source_waypoints":snaps,"checks":checks,"old_screen":prior,"new_screen":after,"accepted":all(checks.values())}
    return new if report["accepted"] else None,report
def local_intersections(plan,ways):
    idx=defaultdict(dict);b=plan["bbox"]
    for w in ways:
        for name in names(w):
            for n,p in zip(w["nodes"],w["geometry"]):
                x,y=p["lon"],p["lat"]
                if b[0]<=x<=b[2] and b[1]<=y<=b[3]:idx[name][n]=[x,y]
    out={}
    for direction in ("outbound","return"):
        out[direction]=[]
        for a,b in zip(plan[direction],plan[direction][1:]):
            aa=idx[fold(a)];bb=idx[fold(b)]
            out[direction].append({"from":a,"to":b,"nodes":[{"id":n,"coordinate":aa[n]} for n in sorted(aa.keys()&bb.keys())]})
    return out
def fetch_places(out):
    boxes=[("dosquebradas","4.81,-75.70,4.86,-75.64","Frailes|Montebonito|Monte Bonito|Sultana|Santa M[oó]nica|La Popa"),("south","4.70,-75.81,4.83,-75.68","Villa ?Nova|Nuevo Sol|San Joaqu[ií]n|Cardal|C[oó]ngolo|Corales|San Fernando|La Isla|Terminal de Transport"),("la-virginia","4.88,-75.92,4.94,-75.86","Cody|Cementerio|San Carlos")]
    places={}
    for slug,bbox,regex in boxes:
        raw,data=query_overpass(f'[out:json][timeout:60];(nwr["name"~"{regex}",i]({bbox});nwr["alt_name"~"{regex}",i]({bbox}););out center;',allow_empty=True)
        (out/f"target-{slug}.json").write_bytes(raw)
        for el in data["elements"]:places[(el["type"],el["id"])]=el
    return places
def reconstruct43(record,plan,places,nodes,index):
    seq=record["itinerary"];specs=plan["place_specs"];junc={tuple(x["junction"]):x["id"] for x in plan["junction_nodes"]}
    anchors=[];missing=[];covered=set()
    for i,label in enumerate(seq):
        matches=[s for s in specs if s["label"]==label and (not s.get("occurrence") or seq[:i+1].count(label)==s["occurrence"]) and (not s.get("patterns") or record["pattern"] in s["patterns"])]
        if matches:
            if len(matches)!=1:raise ValueError("Ambiguous curated rule: "+label)
            s=matches[0]
            spec=s.get("source") or {"type":"unique_target","names":s["aliases"],"bbox":s["bbox"]}
            p,prov=get_source(spec,nodes,places,{})
            snapped=index.snap(p,s["max_snap"],s.get("road_names")) if p else None
            if snapped:anchors.append({"sequence":i+1,"label":label,"source":prov,**snapped});covered.add(i+1)
            else:missing.append({"sequence":i+1,"label":label,"source":prov})
        ident=junc.get(tuple(seq[i:i+2])) or junc.get(tuple(reversed(seq[i:i+2])))
        if ident and ident in nodes:
            anchors.append({"sequence":i+1,"label":label,"junction":seq[i:i+2],"source":{"type":"osm_node","id":ident},"coordinate":nodes[ident]});covered.update([i+1,i+2])
    required=plan["required43"]+(["Vereda El Cóngolo"] if record["ref"]=="43A" else [])
    absent=[v for v in required if not any(a["label"]==v for a in anchors)]
    report={"ref":record["ref"],"pattern":record["pattern"],"anchors":anchors,"unresolved_places":missing,"unanchored_legal_occurrences":[{"sequence":i+1,"label":v} for i,v in enumerate(seq) if i+1 not in covered],"missing_required_landmarks":absent,"status":"blocked_missing_landmarks","current_alignment_verified":False}
    if absent:return None,report
    pts=[a["coordinate"] for a in anchors];pts=[p for i,p in enumerate(pts) if i==0 or d(p,pts[i-1])>1]
    result=request_route(pts);shape=result["points"]["coordinates"]
    report.update(status="new_legal_itinerary_exploratory_candidate",length_km=round(line(shape).length/1000,3),end_gap_m=round(d(shape[0],shape[-1]),2),road_review=road_review(seq,result))
    return shape,report
def main():
    p=argparse.ArgumentParser()
    for k in ("nominal","capture","plan","itineraries","out"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    features=pinned(a.nominal/"nominal-shapes.geojson")["features"];register=pinned(a.nominal/"shape-register.json")
    plan=read(a.plan);records=read(a.itineraries)["patterns"];legal={r["ref"]:r for r in records if r["pattern"]=="main"}
    waydict={}
    for src in [a.capture/"original-roads.json",a.nominal/"west-north-overpass-original.json"]:
        for w in pinned(src)["elements"]:
            if bus_way(w):waydict.setdefault(w["id"],w)
    ways=list(waydict.values());nodes={n:[p["lon"],p["lat"]] for w in ways for n,p in zip(w["nodes"],w["geometry"])}
    screen.BBOX=(-75.93,4.67,-75.60,4.94);rs=screen.RoadScreen(ways);index=RoadIndex(ways)
    byid={r["shape_id"]:r for r in register};repairs=[]
    for f in features:
        ref=f["properties"]["ref"]
        if ref not in ("27","37"):continue
        old=f["geometry"]["coordinates"];line2=old[:];report={"ref":ref,"operations":[],"original_length_km":round(line(old).length/1000,3)}
        # Descending original vertex index means preceding splice indices
        # stay unchanged. Failed local repairs leave exact original source.
        for rule in sorted([x for x in plan["patches"] if x["ref"]==ref],key=lambda x:-x["start"]):
            i,j=rule["start"],rule["end"]
            try:new,r=patch(old[i:j+1],rule,index,rs)
            except Exception as exc:new,r=None,{"error":str(exc)[:200],"accepted":False}
            report["operations"].append({**rule,**r})
            if new:
                # Endpoint offsets bounded above; retain original endpoints,
                # no modification outside this local region.
                replacement=[old[i]]+new+[old[j]]
                replacement=[v for k,v in enumerate(replacement) if not k or d(v,replacement[k-1])>.001]
                line2=line2[:i]+replacement+line2[j+1:]
        forward=rs.check([line2]);reverse=rs.check([line2[::-1]])
        # For circular source shape compare ordered legal street names
        # under rotations as well as road direction. 37 original orientation
        # only reversed if both measures favor it, no forced reversal for 27.
        before_names=screen.legal_road_match(legal[ref],forward["nearest_compatible_street_names"])
        reverse_names=screen.legal_road_match(legal[ref],reverse["nearest_compatible_street_names"])
        reversed_=bool(ref=="37" and pct(reverse,"direction_plausible_pct_of_inside")>=pct(forward,"direction_plausible_pct_of_inside")+5 and reverse_names["matched_named_occurrences"]>=before_names["matched_named_occurrences"]+2)
        if reversed_:line2=line2[::-1]
        metrics=rs.check([line2])
        report.update(selected_length_km=round(line(line2).length/1000,3),reversed=reversed_,forward_legal_names=before_names,reverse_legal_names=reverse_names,original_screen=rs.check([old]),selected_screen=metrics)
        f["geometry"]["coordinates"]=line2
        row=byid[f["properties"]["shape_id"]];row.update(length_km=report["selected_length_km"],road_metrics=metrics,local_repair_review={"accepted_repairs":sum(bool(x.get("accepted")) for x in report["operations"]),"reversed":reversed_},current_alignment_verified=False)
        repairs.append(report)
        print("TPC_LOCAL_REPAIR",json.dumps({"ref":ref,"accepted":sum(bool(x.get("accepted")) for x in report["operations"]),"original_km":report["original_length_km"],"selected_km":report["selected_length_km"],"reversed":reversed_,"road_pct":metrics["road_within_25m_pct_of_inside"],"direction_pct":metrics["direction_plausible_pct_of_inside"],"name_matches_forward":before_names["matched_named_occurrences"],"name_matches_reverse":reverse_names["matched_named_occurrences"]}),flush=True)
    save(a.out/"nominal-shapes.geojson",{"type":"FeatureCollection","features":features});save(a.out/"shape-register.json",register);save(a.out/"local-repair-review.json",repairs)
    with (a.out/"research-shapes.txt").open("w",newline="",encoding="utf-8") as fh:
        writer=csv.writer(fh);writer.writerow(["shape_id","shape_pt_lat","shape_pt_lon","shape_pt_sequence","shape_dist_traveled"])
        for f in features:
            chain=0;pts=f["geometry"]["coordinates"]
            for i,p in enumerate(pts):
                if i:chain+=d(pts[i-1],p)
                writer.writerow([f["properties"]["shape_id"],f"{p[1]:.8f}",f"{p[0]:.8f}",i+1,f"{chain:.3f}"])
    lv=local_intersections(plan["la_virginia"],ways);save(a.out/"route27-la-virginia-intersections.json",lv)
    places=fetch_places(a.out);reports=[];new=[]
    for record in records:
        if record["ref"] not in ("43","43A"):continue
        try:shape,report=reconstruct43(record,plan,places,nodes,index)
        except Exception as exc:shape,report=None,{"ref":record["ref"],"pattern":record["pattern"],"status":"routing_failed","error":str(exc)[:200]}
        reports.append(report)
        if shape:new.append({"type":"Feature","properties":{"ref":record["ref"],"pattern":record["pattern"],"status":report["status"]},"geometry":{"type":"LineString","coordinates":shape}})
        print("TPC_43_RECONSTRUCTION",json.dumps({k:v for k,v in report.items() if k not in ("anchors","unresolved_places","unanchored_legal_occurrences","road_review")},ensure_ascii=False),flush=True)
    save(a.out/"new-route43-candidates.geojson",{"type":"FeatureCollection","features":new});save(a.out/"new-route43-reports.json",reports)
    summary={"retained_nominal_shapes":len(features),"parent_families":len({r["parent_ref"] for r in register}),"local_repairs_accepted":sum(bool(x.get("accepted")) for r in repairs for x in r["operations"]),"la_virginia_intersections_with_candidates":sum(bool(r["nodes"]) for rows in lv.values() for r in rows),"la_virginia_intersections_total":sum(map(len,lv.values())),"new_43_exploratory_shapes":len(new),"legal_patterns_transcribed":len(records),"verified_current_alignments":0}
    save(a.out/"summary.json",summary);print("TPC_TARGETED_REPAIR_SUMMARY",json.dumps(summary),flush=True)
if __name__=="__main__":main()
