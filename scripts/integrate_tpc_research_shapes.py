"""Integrate legal landmark candidates, retain historical alternatives, audit stops.
Research only: spatial matches are not verified boarding permissions or stop times.
"""
import argparse,csv,copy,json,math
from collections import Counter,defaultdict
from pathlib import Path
from shapely.geometry import LineString,Point
from audit_tpc_historical_gis import pinned,STOP_SHA,label_refs,xy

def read(p):return json.loads(p.read_text())
def save(p,v):p.write_text(json.dumps(v,ensure_ascii=False,indent=2))
def length(points):return sum(math.dist(xy(a),xy(b)) for a,b in zip(points,points[1:]))
def combine(features,register,candidates,reports):
    features=copy.deepcopy(features);register=copy.deepcopy(register)
    if len(features)!=len(register):raise ValueError("Shape/register mismatch")
    old=[f for f in features if f["properties"]["ref"]=="43"]
    if len(old)!=1:raise ValueError("Expected one historical 43")
    byid={r["shape_id"]:r for r in register}
    if len(byid)!=len(features) or set(byid)!={f["properties"]["shape_id"] for f in features}:raise ValueError("Inconsistent source IDs")
    expected={("43","main"),("43A","congolo")}
    if {(f["properties"]["ref"],f["properties"]["pattern"]) for f in candidates}!=expected or len(candidates)!=2:raise ValueError("Missing or duplicate new candidates")
    rr={(r["ref"],r["pattern"]):r for r in reports}
    if set(rr)!=expected or len(reports)!=2:raise ValueError("Missing or duplicate reports")
    oldid=old[0]["properties"]["shape_id"];archived=copy.deepcopy(old[0])
    archived["properties"].update(shape_id="tpc:historical:43:prior-main",status="historical_alignment_conflicts_with_2024_179")
    archived_register=copy.deepcopy(byid[oldid]);archived_register.update(shape_id=archived["properties"]["shape_id"],status=archived["properties"]["status"])
    features=[f for f in features if f["properties"]["shape_id"]!=oldid]
    register=[v for v in register if v["shape_id"]!=oldid]
    for f in copy.deepcopy(candidates):
        p=f["properties"];r=rr[(p["ref"],p["pattern"])];pts=f["geometry"]["coordinates"]
        if (r["status"]!="legal_landmark_loop_candidate" or r["missing_required_landmarks"] or r["anchor_count"]<1 or r["ordered_anchor_count"]!=r["anchor_count"] or r["end_gap_m"]>25 or len(pts)<2 or math.dist(xy(pts[0]),xy(pts[-1]))>25):raise ValueError("Candidate failed landmark/closure gate")
        if p["source_act"]!="2024:179":raise ValueError("Unexpected legal source")
        sid="tpc:research:"+p["ref"]+":"+p["pattern"]
        p.update(shape_id=sid,parent_ref="43",status="legal_landmark_candidate_street_review_pending",current_alignment_verified=False)
        register.append({**p,"source":"reviewed_legal_landmarks_graphhopper","source_artifact":16677105120,"length_km":round(length(pts)/1000,3),"end_gap_m":r["end_gap_m"],"road_review":r["road_review"],"ordered_anchor_count":r["ordered_anchor_count"],"anchor_count":r["anchor_count"],"remaining":"Unmatched legal street occurrences; service and stops not verified"})
        features.append(f)
    if len(features)!=46 or len({v["parent_ref"] for v in register})!=40:raise ValueError("Unexpected nominal coverage")
    return features,register,archived,archived_register

def positions(points,point,radius=30):
    """Retain distinct along-route visits, not just first projection on loops."""
    chain=0;hits=[]
    for a,b in zip(points,points[1:]):
        dx=b[0]-a[0];dy=b[1]-a[1];l2=dx*dx+dy*dy
        if not l2:continue
        l=math.sqrt(l2)
        t=max(0,min(1,((point[0]-a[0])*dx+(point[1]-a[1])*dy)/l2))
        off=math.hypot(point[0]-a[0]-t*dx,point[1]-a[1]-t*dy)
        if off<=radius:hits.append((chain+t*l,off))
        chain+=l
    groups=[]
    for hit in hits:
        if not groups or hit[0]-groups[-1][-1][0]>2*radius:groups.append([])
        groups[-1].append(hit)
    return [{"chainage_m":round(s,2),"offset_m":round(d,2)} for s,d in (min(g,key=lambda h:h[1]) for g in groups)]

def stop_audit(features,stops):
    shapes=[(f["properties"],[xy(p) for p in f["geometry"]["coordinates"]]) for f in features]
    shapes=[(p,pts,LineString(pts)) for p,pts in shapes]
    links=[];inventory=[];stats=defaultdict(Counter)
    for f in stops:
        a=f["attributes"];pts=f["geometry"]["points"]
        if len(pts)!=1:raise ValueError("Unexpected stop geometry")
        p=xy(pts[0]);point=Point(p);refs=label_refs(a["Rutas_TPC"])
        inventory.append({"fid":a["FID"],"source_stop_id":a["ID"],"coordinate":pts[0],"municipality":a["MUNICIPIO"],"address":a["DIRECCION"],"label":a["Rutas_TPC"],"label_refs":refs})
        for shape,coords,line in shapes:
            ref=shape["ref"];dist=line.distance(point)
            labeled=ref in refs
            if dist>30 and not labeled:continue
            visits=positions(coords,p) if dist<=30 else []
            if labeled and ref=="6":status="label_title_conflict"
            elif labeled and not visits:status="label_geometry_conflict"
            elif labeled:status="historical_label_and_proximity_candidate"
            elif refs:status="near_other_shape_not_labeled"
            else:status="unlabeled_spatial_candidate_only"
            links.append({"fid":a["FID"],"source_stop_id":a["ID"],"shape_id":shape["shape_id"],"ref":ref,"status":status,"nearest_offset_m":round(dist,2),"visits":visits,"assigned_to_current_route":False})
            stats[shape["shape_id"]][status]+=1
            if len(visits)>1:stats[shape["shape_id"]]["multiple_possible_visits"]+=1
    return inventory,links,{p["shape_id"]:dict(stats[p["shape_id"]]) for p,_,_ in shapes}

def schedule_register(legal):
    out=[]
    for r in legal:
        if r["legal_status_2021"]=="suspended_article_2":continue
        fields={k:r.get(k) for k in ("peak_headway_min","offpeak_headway_min","general_headway_min","explicit_windows","variant_windows")}
        status="explicit_windows_need_review" if fields["explicit_windows"] else "headway_present_windows_pending" if any(fields[k] is not None for k in ("peak_headway_min","offpeak_headway_min","general_headway_min")) else "missing_headway"
        out.append({"ref":r["ref"],"source_act":r["source_act"],"operator":r["operator"],**fields,"variant_refs_prior":r.get("variant_refs_2022",[]),"status":status,"current_operation_verified":False})
    return out

def main():
    p=argparse.ArgumentParser()
    for k in ("priority","route43","gis","legal","out"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    fs,rows,old,oldrow=combine(read(a.priority/"nominal-shapes.geojson")["features"],read(a.priority/"shape-register.json"),read(a.route43/"route43-candidates.geojson")["features"],read(a.route43/"route43-reports.json"))
    save(a.out/"nominal-shapes.geojson",{"type":"FeatureCollection","features":fs});save(a.out/"shape-register.json",rows)
    save(a.out/"archived-route43.geojson",{"type":"FeatureCollection","features":[old]});save(a.out/"archived-route43-register.json",oldrow)
    with (a.out/"research-shapes.txt").open("w",newline="",encoding="utf-8") as fh:
        writer=csv.writer(fh);writer.writerow(["shape_id","shape_pt_lat","shape_pt_lon","shape_pt_sequence","shape_dist_traveled"])
        for f in fs:
            chain=0;pts=f["geometry"]["coordinates"]
            for i,pt in enumerate(pts):
                if i:chain+=math.dist(xy(pts[i-1]),xy(pt))
                writer.writerow([f["properties"]["shape_id"],f"{pt[1]:.8f}",f"{pt[0]:.8f}",i+1,f"{chain:.3f}"])
    stops=pinned(a.gis/"amco-stops-original/layer-0-features.json",STOP_SHA)["features"]
    inv,links,stats=stop_audit(fs,stops)
    save(a.out/"stop-inventory.json",inv);save(a.out/"stop-candidates.json",links);save(a.out/"stop-coverage-by-shape.json",stats)
    schedules=schedule_register(read(a.legal)["routes"]);save(a.out/"schedule-evidence-register.json",schedules)
    summary={"parent_families":len({r["parent_ref"] for r in rows}),"shapes":len(fs),"stop_records":len(inv),"stop_candidate_counts":dict(Counter(r["status"] for r in links)),"shapes_with_labeled_candidates":sum(bool(v.get("historical_label_and_proximity_candidate")) for v in stats.values()),"shapes_with_any_spatial_candidate":sum(any(k not in ("label_geometry_conflict","label_title_conflict") for k in v) for v in stats.values()),"schedule_status_counts":dict(Counter(r["status"] for r in schedules)),"verified_current_alignments":0,"verified_stop_assignments":0}
    save(a.out/"summary.json",summary);print("TPC_INTEGRATED_RESEARCH",json.dumps(summary,ensure_ascii=False),flush=True)
    for sid,v in stats.items():print("TPC_STOP_COVERAGE",json.dumps({"shape_id":sid,**v},ensure_ascii=False),flush=True)
if __name__=="__main__":main()
