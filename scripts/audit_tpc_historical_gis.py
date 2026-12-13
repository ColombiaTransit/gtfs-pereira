"""Audit the pinned 2016 municipal TPC geometries and 2021 AMCO stop inventory.

Keep all source IDs. Spatial proximity and historical refs are candidates,
not a verified modern alignment, stop assignment or authorization.
"""
import argparse,hashlib,json,math,re
from collections import Counter,defaultdict
from pathlib import Path
from shapely.geometry import LineString,Point
from shapely.ops import unary_union

ROUTE_SHA="91d3b823e7fe2789f6746b72e062cfd6f2267752be94f33deecb6d3685cd8f12"
STOP_SHA="ded5006e1033d9339e7b959858d0fd6348812467a50607aabaa85b9eb31921d7"
def xy(p):return p[0]*110806,p[1]*111195
def pinned(path,sha):
    raw=path.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=sha:raise ValueError("Pinned source changed: "+str(path))
    return json.loads(raw)
def ref_from_name(name):
    m=re.match(r"^TC R(\d+[A-Z]?)\b",name or "")
    return m.group(1) if m else None
def label_refs(value):
    # Only the actual observed syntax. Do not extract digits from place names.
    t=(value or "").strip()
    if t=="6 (Llano Grande-La Julita)":return ["6"]
    if re.fullmatch(r"[1-5](?:-[1-5])*-?",t):return sorted(set(t.strip("-").split("-")))
    return []
def main():
    p=argparse.ArgumentParser()
    p.add_argument("--source",type=Path,required=True)
    p.add_argument("--legal",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    def save(name,obj):(a.out/name).write_text(json.dumps(obj,ensure_ascii=False,indent=2))
    routes=pinned(a.source/"municipal-sitp/layer-2-features.json",ROUTE_SHA)["features"]
    original=pinned(a.source/"amco-stops-original/layer-0-features.json",STOP_SHA)["features"]
    updated=pinned(a.source/"amco-stops-updated/layer-0-features.json",STOP_SHA)["features"]
    if original!=updated:raise ValueError("Stop inventories differ")
    legal=json.loads(a.legal.read_text())["routes"]
    active={r["ref"]:r for r in legal if r["legal_status_2021"]!="suspended_article_2"}
    groups=defaultdict(list);geoms=defaultdict(list);duplicates=defaultdict(list)
    for f in routes:
        v=f["attributes"];ref=ref_from_name(v["Ruta"])
        if not ref:continue
        paths=f["geometry"]["paths"]
        lines=[LineString([xy(pt) for pt in path]) for path in paths if len(path)>=2]
        length=sum(l.length for l in lines)
        gap=math.dist(xy(paths[0][0]),xy(paths[-1][-1]))
        digest=hashlib.sha256(json.dumps(paths,separators=(",",":")).encode()).hexdigest()
        duplicates[digest].append(v["OBJECTID"])
        groups[ref].append({"object_id":v["OBJECTID"],"source_name":v["Ruta"],"path_count":len(paths),"length_m":round(length,2),"end_gap_m":round(gap,2),"classification":"short_fragment" if length<1000 else "multipart_review" if len(paths)>1 else "open_path_review" if gap>30 else "closed_loop_candidate","geometry_sha256":digest})
        geoms[ref].extend(lines)
    review=[]
    for ref,legalrow in active.items():
        rows=groups.get(ref,[])
        useful=[r for r in rows if r["length_m"]>=1000]
        review.append({"ref":ref,"source_act":legalrow["source_act"],"legal_title":legalrow["legal_title_abbreviated"],"operator":legalrow["operator"],"historical_features":rows,"status":"no_historical_geometry" if not rows else "fragment_only" if not useful else "historical_candidate_requires_itinerary_review","longest_candidate_m":max((r["length_m"] for r in rows),default=None),"current_alignment_verified":False})
    # Compute nearest distances against the original geometry collection,
    # including fragments: this is not ordered stop matching, nor direction.
    unions={r:unary_union(g) for r,g in geoms.items() if g}
    links=[];stops=[];label_unknown=[]
    for f in original:
        v=f["attributes"];points=f["geometry"]["points"]
        if len(points)!=1:raise ValueError("Unexpected multipoint stop")
        pnt=Point(xy(points[0]));refs=label_refs(v["Rutas_TPC"])
        if not refs and (v["Rutas_TPC"] or "").strip():label_unknown.append(v["FID"])
        stops.append({"source_fid":v["FID"],"source_stop_id":v["ID"],"municipality":v["MUNICIPIO"],"neighborhood":v["BARRIO"],"address":v["DIRECCION"],"class":v["CLASE"],"source_route_label":v["Rutas_TPC"],"coordinate":points[0],"label_refs":refs})
        for ref in refs:
            dist=unions[ref].distance(pnt) if ref in unions else None
            links.append({"source_fid":v["FID"],"source_stop_id":v["ID"],"ref":ref,"source_route_label":v["Rutas_TPC"],"nearest_offset_m":round(dist,2) if dist is not None else None,"status":"historical_label_near_geometry" if dist is not None and dist<=30 else "historical_label_requires_review","assigned_to_current_route":False})
    stats={}
    for ref in sorted({r["ref"] for r in links}):
        rows=[r for r in links if r["ref"]==ref];ds=[r["nearest_offset_m"] for r in rows if r["nearest_offset_m"] is not None]
        stats[ref]={"source_label_count":len(rows),"within_30m":sum(d<=30 for d in ds),"within_50m":sum(d<=50 for d in ds),"max_offset_m":max(ds,default=None)}
    summary={"route_layer_features":len(routes),"categories":dict(Counter(f["attributes"]["Categoria"] for f in routes)),"historical_tc_features":sum(map(len,groups.values())),"historical_tc_refs":len(groups),"historical_parent_refs":len({re.sub(r"[A-Z]+$","",ref) for ref in groups}),"non_suspended_legal_parent_refs":len(active),"non_suspended_refs_with_geometry":sum(bool(r["historical_features"]) for r in review),"non_suspended_refs_with_candidate_over_1km":sum(r["status"]=="historical_candidate_requires_itinerary_review" for r in review),"missing_refs":[r["ref"] for r in review if r["status"]=="no_historical_geometry"],"fragment_only_refs":[r["ref"] for r in review if r["status"]=="fragment_only"],"exact_duplicate_geometry_object_id_groups":[ids for ids in duplicates.values() if len(ids)>1],"stop_records":len(stops),"unique_stop_source_ids":len({r["source_stop_id"] for r in stops}),"unique_stop_coordinates":len({tuple(r["coordinate"]) for r in stops}),"stops_with_ref_labels":sum(bool(r["label_refs"]) for r in stops),"stops_without_ref_labels":sum(not r["label_refs"] for r in stops),"unknown_label_fids":label_unknown,"stop_ref_stats":stats,"limitations":"2016 municipal POT source, 2021 university-hosted stops. No confirmed current alignment or stop order. A >1km candidate is not proof of completeness. Route 6 label differs from legal and historical route title. No auto-stitching, nearest-only stop assignment, stop deduplication, or GTFS generation."}
    save("route-review.json",review);save("historical-feature-inventory.json",dict(groups));save("stop-inventory.json",stops);save("stop-label-distance-review.json",links);save("summary.json",summary)
    print("TPC_HISTORICAL_GIS_AUDIT",json.dumps(summary,ensure_ascii=False),flush=True)
if __name__=="__main__":main()
