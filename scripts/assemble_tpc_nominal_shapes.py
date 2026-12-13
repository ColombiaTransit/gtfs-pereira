"""Assemble the entire nominal TPC geometry working set, without claiming legal equivalence.

Pinned originals, explicit parent selection, source-only path joins or bounded
GraphHopper connectors. Export standalone research shapes.txt and GeoJSON,
not a publishable GTFS. All remaining historical variants and fragments
are retained separately with their actual source identities.
"""
import argparse,csv,hashlib,json,math,copy
from pathlib import Path
from collections import Counter
from shapely.geometry import LineString,Point
import screen_tpc_historical_alignments as screen
from private_overpass import query_overpass
from reconstruct_tpc_gap_candidates import request_route

PINS={"routes":"91d3b823e7fe2789f6746b72e062cfd6f2267752be94f33deecb6d3685cd8f12","roads":"483e8030fa33d4fcb3a08d598c664097ad2ddb119272ca37373a482b7b421603","selected":"8a11c6d916eb34b1338ea55d4d0a7230bade12d4889f8d59a3918017f2c8c4f1"}
def read(p):return json.loads(p.read_text())
def pinned(p,key):
    b=p.read_bytes()
    if hashlib.sha256(b).hexdigest()!=PINS[key]:raise ValueError("Pinned artifact changed: "+p.name)
    return json.loads(b)
def save(p,obj):p.write_text(json.dumps(obj,ensure_ascii=False,indent=2))
def xy(p):return (p[0]*110806,p[1]*111195)
def d(a,b):return math.dist(xy(a),xy(b))
def length(p):return sum(d(a,b) for a,b in zip(p,p[1:]))
def clean(p):
    out=[]
    for v in p:
        v=list(v[:2])
        if len(v)!=2 or not all(math.isfinite(x) for x in v) or not -76.2<v[0]<-75.3 or not 4.3<v[1]<5.2:raise ValueError("Invalid coordinate")
        if not out or d(v,out[-1])>.001:out.append(v)
    return out
def insert_loop(path,loop,i):
    if path[i]!=loop[0] or loop[0]!=loop[-1]:raise ValueError("Loop not exactly attached to source vertex")
    return path[:i+1]+loop[1:]+path[i+1:]
def connect(a,b,router,max_gap=150,max_route=450):
    gap=d(a[-1],b[0]);item={"source_gap_m":round(gap,3)}
    if gap<=1:
        # Sub-metre GIS seam: use the original last coordinate, with no
        # material invented road segment. Both raw paths remain archived.
        return a+b[1:],{**item,"method":"submeter_source_seam"}
    if gap>max_gap:raise ValueError("Source gap exceeds bounded repair limit")
    result=router([a[-1],b[0]])
    line=clean(result["points"]["coordinates"]);route_len=length(line)
    snaps=[d(a[-1],line[0]),d(b[0],line[-1])]
    if len(line)<2 or max(snaps)>20 or route_len>max_route or route_len>max(65,4*gap):
        raise ValueError(f"Connector rejected: {route_len:.1f}m for {gap:.1f}m gap, snap {max(snaps):.1f}m")
    # Replace the two source seam endpoints by their bounded road snaps,
    # rather than insert an artificial straight segment through the gap.
    merged=clean(a[:-1]+line+b[1:])
    return merged,{**item,"method":"private_graphhopper_bus_connector","routed_m":round(route_len,2),"snap_offsets_m":[round(x,2) for x in snaps],"source_endpoints":[a[-1],b[0]],"routed_endpoints":[line[0],line[-1]]}
def orient(path,road_screen,min_gain=15):
    before=road_screen.check([path]);after=road_screen.check([path[::-1]])
    gain=(after["direction_plausible_pct_of_inside"] or 0)-(before["direction_plausible_pct_of_inside"] or 0)
    reverse=bool(gain>=min_gain and (after["direction_plausible_pct_of_inside"] or 0)>=85)
    return (path[::-1] if reverse else path),{"forward_direction_pct":before["direction_plausible_pct_of_inside"],"reverse_direction_pct":after["direction_plausible_pct_of_inside"],"reversed":reverse,"reason":"Direction screen candidate only; not a legal direction confirmation"}
def extend_roads(original,out):
    ways={w["id"]:w for w in original if w["type"]=="way"}
    # Extend only missing western/northern strips covering La Virginia.
    # Preserve exact previous data and log any refreshed overlaps.
    q='[out:json][timeout:120];(way["highway"](4.70,-75.93,4.94,-75.87);way["highway"](4.91,-75.87,4.94,-75.68););out body geom;'
    raw,data=query_overpass(q)
    (out/"west-north-overpass-original.json").write_bytes(raw)
    for w in data["elements"]:
        if w["type"]=="way" and w["id"] not in ways:ways[w["id"]]=w
    screen.BBOX=(-75.93,4.67,-75.60,4.94)
    return list(ways.values()),{"additional_elements":len(data["elements"]),"unique_ways":len(ways),"screen_bbox":screen.BBOX}
def special(ref,byid,road_screen):
    paths=lambda oid:[clean(p) for p in byid[oid]["geometry"]["paths"]]
    report={"ref":ref,"operations":[],"unresolved_source_paths":[]}
    if ref=="9":
        p=paths(634)
        # Exact source vertex indices, before deduplicating duplicate points.
        raw=byid[634]["geometry"]["paths"]
        main=raw[3]
        for j,i in [(373,0),(177,2)]:main=insert_loop(main,raw[i],j)
        # The two seam endpoints are on OSM Calle17 way458346200,
        # which is directed from the start of path3 toward the end of path1.
        # Test reversed full source order, retaining every original loop.
        first=clean(main)[::-1];second=clean(raw[1])[::-1]
        joined,op=connect(first,second,request_route)
        report["operations"].append({"method":"reverse_entire_source_sequence","road_way_id":458346200,"road_name":"Calle 17","source_path_order":[3,1],"reason":"Original seam would route 755.5m for 103.7m gap; current one-way topology favors opposite source direction. Historical alignment only."})
        report["operations"].append(op)
        report["operations"].append({"method":"insert_source_loops_at_exact_vertices","loops":[0,2],"main_path":3})
        return joined,[634],report
    if ref=="20":
        a,oa=orient(paths(677)[0],road_screen);b,ob=orient(paths(657)[0],road_screen)
        report["operations"] += [{"object_id":677,**oa},{"object_id":657,**ob}]
        # Preserve consistent direction across the two complementary paths.
        if d(a[-1],b[0])>d(b[-1],a[0]):a,b=b,a
        joined,op=connect(a,b,request_route)
        report["operations"].append(op)
        return joined,[677,657],report
    if ref=="42":
        joined,op=connect(paths(714)[0],paths(750)[0],request_route)
        report["operations"].append(op)
        return joined,[714,750],report
    if ref=="43":
        raw=byid[665]["geometry"]["paths"]
        main=clean(insert_loop(raw[3],raw[0],165))
        report["operations"].append({"method":"insert_source_loop_at_exact_vertex","path":0,"main_path":3,"vertex":165})
        report["unresolved_source_paths"]=[1,2]
        return main,[665],report
    raise ValueError(ref)
def feature(id,ref,pattern,line,props):
    return {"type":"Feature","properties":{"shape_id":id,"ref":ref,"pattern":pattern,**props},"geometry":{"type":"LineString","coordinates":line}}
def build(args):
    byid={r["attributes"]["OBJECTID"]:r for r in pinned(args.gis/"municipal-sitp/layer-2-features.json","routes")["features"]}
    ways,coverage=extend_roads(pinned(args.capture/"original-roads.json","roads")["elements"],args.out)
    rs=screen.RoadScreen(ways)
    legal={r["ref"]:r for r in read(args.legal)["routes"] if r["legal_status_2021"]!="suspended_article_2"}
    plan=read(args.plan)
    src=pinned(args.selected/"candidate-shapes.geojson","selected")["features"]
    shapes=[];rows=[];fail=[];used=set()
    for ref,law in legal.items():
        candidates=[f for f in src if f["properties"]["ref"]==ref or ref=="26" and f["properties"]["ref"]=="26A"]
        if candidates:
            for f in candidates:
                p=f["properties"];line=clean(f["geometry"]["coordinates"]);sid="tpc:research:"+p["ref"]+":"+p["pattern"]
                metrics=rs.check([line]);row={"shape_id":sid,"parent_ref":ref,"ref":p["ref"],"pattern":p["pattern"],"source_act":law["source_act"],"source":"reconstruction_2026","source_artifact":16674257675,"length_km":round(length(line)/1000,3),"end_gap_m":round(d(line[0],line[-1]),2),"current_alignment_verified":False,"status":"reconstructed_research_candidate","road_metrics":metrics,"remaining":"Current operation and exact local/rural waypoints unverified"}
                shapes.append(feature(sid,p["ref"],p["pattern"],line,{"parent_ref":ref,"status":row["status"],"source_act":law["source_act"]}));rows.append(row)
            continue
        oid=plan["historical_main_object_ids"][ref];ops={}
        try:
            if ref in {"9","20","42","43"}:
                line,oids,ops=special(ref,byid,rs);used.update(oids)
            else:
                paths=byid[oid]["geometry"]["paths"]
                if len(paths)!=1:raise ValueError("Unexpected multipart source")
                line=clean(paths[0]);oids=[oid]
                if ref in plan["direction_review_refs"]:
                    line,ops=orient(line,rs)
            if len(line)<2:raise ValueError("Empty primary shape")
            used.update(oids)
            metrics=rs.check([line]);gap=round(d(line[0],line[-1]),2)
            conflict=plan["explicit_source_title_conflicts"].get(ref)
            status="historical_nominal_candidate"
            if gap>50:status="historical_open_endpoint_review"
            if (metrics["direction_plausible_pct_of_inside"] or 0)<80 or (metrics["road_within_25m_pct_of_inside"] or 0)<90 or metrics["inside_capture_pct"]<95:status="historical_network_review"
            if conflict:status="historical_legal_alignment_review"
            if ref=="43":status="historical_partial_variant_and_legal_review"
            sid="tpc:research:"+ref+":main"
            row={"shape_id":sid,"parent_ref":ref,"ref":ref,"pattern":"main","source_act":law["source_act"],"source":"municipal_POT_2016","source_object_ids":oids,"source_names":[byid[i]["attributes"]["Ruta"] for i in oids],"length_km":round(length(line)/1000,3),"end_gap_m":gap,"current_alignment_verified":False,"status":status,"road_metrics":metrics,"operations":ops,"legal_title_conflict":conflict,"remaining_variant_notes":law.get("variant_notes_preliminary"),"legal_variant_refs":law.get("variant_refs_2022",[])}
            shapes.append(feature(sid,ref,"main",line,{"parent_ref":ref,"status":status,"source_act":law["source_act"],"source_object_ids":oids}));rows.append(row)
        except Exception as exc:
            fail.append({"ref":ref,"source_object_id":oid,"reason":str(exc)[:300]})
    # Every remaining non-degenerate TPC historical source path is archived
    # separately, including old variants and unresolved multipart fragments.
    archive=[]
    for oid,f in sorted(byid.items()):
        ref=screen.ref_from_name(f["attributes"]["Ruta"])
        if not ref:continue
        parent=ref.rstrip("ABCDEFGHIJKLMNOPQRSTUVWXYZ")
        if parent not in legal:continue
        if oid in used and oid!=665:continue
        for i,p in enumerate(f["geometry"]["paths"]):
            if oid==665 and i not in (1,2):continue
            line=clean(p)
            if len(line)<2 or length(line)<1:continue
            archive.append(feature(f"tpc:historical:{oid}:{i}",ref,"source_path",line,{"source_object_id":oid,"source_path_index":i,"parent_ref":parent,"source_name":f["attributes"]["Ruta"],"length_km":round(length(line)/1000,3),"status":"unassigned_historical_variant_or_fragment","current_alignment_verified":False}))
    save(args.out/"nominal-shapes.geojson",{"type":"FeatureCollection","features":shapes})
    save(args.out/"historical-variant-fragments.geojson",{"type":"FeatureCollection","features":archive})
    save(args.out/"shape-register.json",rows)
    save(args.out/"unresolved-primary-shapes.json",fail)
    with (args.out/"research-shapes.txt").open("w",newline="",encoding="utf-8") as fh:
        writer=csv.writer(fh);writer.writerow(["shape_id","shape_pt_lat","shape_pt_lon","shape_pt_sequence","shape_dist_traveled"])
        for f in shapes:
            chain=0
            for i,p in enumerate(f["geometry"]["coordinates"]):
                if i:chain+=d(f["geometry"]["coordinates"][i-1],p)
                writer.writerow([f["properties"]["shape_id"],f"{p[1]:.8f}",f"{p[0]:.8f}",i+1,f"{chain:.3f}"])
    covered={r["parent_ref"] for r in rows}
    summary={"legal_parent_families":len(legal),"families_with_nominal_geometry":len(covered),"research_shapes":len(shapes),"archive_paths":len(archive),"missing_primary_families":sorted(set(legal)-covered,key=int),"status_counts":dict(Counter(r["status"] for r in rows)),"coverage_extension":coverage,"current_alignment_verified":0,"limitations":"Standalone research geometry only; historical and reconstructed sources not proof of present service. No route/trip/stop-time generation or release."}
    save(args.out/"summary.json",summary);print("TPC_NOMINAL_SHAPES",json.dumps(summary,ensure_ascii=False),flush=True)
    for r in rows:print("TPC_NOMINAL_ROW",json.dumps({k:v for k,v in r.items() if k not in ("road_metrics","remaining_variant_notes")}|{"road_proximity_pct":r["road_metrics"]["road_within_25m_pct_of_inside"],"direction_pct":r["road_metrics"]["direction_plausible_pct_of_inside"],"capture_pct":r["road_metrics"]["inside_capture_pct"]},ensure_ascii=False),flush=True)
    for f in fail:print("TPC_PRIMARY_FAILURE",json.dumps(f),flush=True)
def main():
    p=argparse.ArgumentParser()
    for k in ("gis","capture","selected","legal","plan","out"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True);build(a)
if __name__=="__main__":main()
