"""Screen the remaining historical TPC shapes against a pinned modern road capture.

This is a bounded offline triage, not map matching or proof of a legal route.
Preserve separate multipart features, old IDs and every rejected candidate.
"""
import argparse,json,hashlib,math,re
from collections import defaultdict,Counter
from pathlib import Path
import numpy as np
from shapely.geometry import LineString,Point
from shapely.strtree import STRtree
from resolve_tpc_gap_anchors import bus_way,fold

PINS={"routes":"91d3b823e7fe2789f6746b72e062cfd6f2267752be94f33deecb6d3685cd8f12","roads":"483e8030fa33d4fcb3a08d598c664097ad2ddb119272ca37373a482b7b421603","stops":"ded5006e1033d9339e7b959858d0fd6348812467a50607aabaa85b9eb31921d7","selected":"8a11c6d916eb34b1338ea55d4d0a7230bade12d4889f8d59a3918017f2c8c4f1","selection":"19cc3d876a886ebbfbab9a66727f558a21b53b038a2b57df399b0d36efa7b290"}
BBOX=(-75.87,4.67,-75.60,4.91)
def read(p):return json.loads(p.read_text())
def pinned(p,key):
    raw=p.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=PINS[key]:raise ValueError("Pinned artifact changed: "+p.name)
    return json.loads(raw)
def xy(p):return (p[0]*110806,p[1]*111195)
def save(p,obj):p.write_text(json.dumps(obj,ensure_ascii=False,indent=2))
def ref_from_name(name):
    m=re.match(r"^TC R(\d+[A-Z]?)\b",name or "")
    return m.group(1) if m else None
def sample_path(path,step=25):
    arr=np.array([xy(v) for v in path],dtype=float)
    lens=np.linalg.norm(np.diff(arr,axis=0),axis=1)
    keep=np.r_[True,lens>1e-6]
    arr=arr[keep]
    if len(arr)<2:return np.empty((0,2)),np.empty((0,2)),np.empty(0)
    cum=np.r_[0,np.cumsum(np.linalg.norm(np.diff(arr,axis=0),axis=1))]
    cuts=np.r_[np.arange(0,cum[-1],step),cum[-1]]
    mid=(cuts[:-1]+cuts[1:])/2
    def interp(t):return np.stack([np.interp(t,cum,arr[:,i]) for i in (0,1)],axis=1)
    pts=interp(mid);directions=interp(np.minimum(cum[-1],mid+4))-interp(np.maximum(0,mid-4))
    return pts,directions,np.diff(cuts)
class RoadScreen:
    def __init__(self,ways):
        lines=[];vectors=[];modes=[];names=[]
        for w in ways:
            if not bus_way(w):continue
            t=w["tags"]
            # Do not silently interpret reversible or conditional access as
            # definitive. This is only a general direction plausibility test.
            mode=-1 if t.get("oneway")=="-1" else 1 if t.get("oneway")=="yes" or t.get("junction")=="roundabout" else 0
            if t.get("oneway:bus")=="no" or t.get("oneway:psv")=="no":mode=0
            pts=[xy([p["lon"],p["lat"]]) for p in w["geometry"]]
            for a,b in zip(pts,pts[1:]):
                v=np.subtract(b,a)
                if np.linalg.norm(v)<.01:continue
                lines.append(LineString([a,b]));vectors.append(v/np.linalg.norm(v));modes.append(mode);names.append(t.get("name") or "")
        self.lines=lines;self.tree=STRtree(lines);self.vectors=np.array(vectors);self.modes=np.array(modes);self.names=names
    def check(self,paths):
        all_samples=[];total=inside=near=directed=0.;observed=[]
        for path in paths:
            pts,dirs,weights=sample_path(path)
            if not len(pts):continue
            total+=sum(weights)
            lon,lat=pts[:,0]/110806,pts[:,1]/111195
            ok=(lon>=BBOX[0])&(lon<=BBOX[2])&(lat>=BBOX[1])&(lat<=BBOX[3])
            inside+=sum(weights[ok])
            for i,(p,v,m) in enumerate(zip(pts,dirs,weights)):
                if not ok[i]:continue
                point=Point(p);ids=self.tree.query(point,predicate="dwithin",distance=25)
                if len(ids):near+=m
                norm=np.linalg.norm(v)
                good=[]
                if norm>1e-6 and len(ids):
                    dots=self.vectors[ids]@(v/norm);modes=self.modes[ids]
                    keep=((modes==0)&(np.abs(dots)>=.707))|((modes==1)&(dots>=.707))|((modes==-1)&(dots<=-.707))
                    good=ids[keep]
                if len(good):
                    directed+=m
                    k=min(good,key=lambda k:self.lines[int(k)].distance(point))
                    name=self.names[int(k)]
                    if name and (not observed or observed[-1]!=name):observed.append(name)
        return {"length_km":round(total/1000,3),"inside_capture_pct":round(100*inside/total,1) if total else 0,"road_within_25m_pct_of_inside":round(100*near/inside,1) if inside else None,"direction_plausible_pct_of_inside":round(100*directed/inside,1) if inside else None,"nearest_compatible_street_names":observed}
def endpoint_gap(paths):
    return round(math.dist(xy(paths[0][0]),xy(paths[-1][-1])),2)
def legal_road_match(pattern,observed):
    expected=[(i+1,fold(x)) for i,x in enumerate(pattern["itinerary"]) if re.match(r"^(calle|carrera|avenida|variante|via)\b",fold(x))]
    obs=[fold(s) for s in observed]
    # Compare circular loops under arbitrary start point: test rotations
    # only at occurrences of the first prescribed named street, not reverse.
    # This is a coarse name-match screen; not an approved dispatch location.
    def lcs(a,b):
        dp=[0]*(len(b)+1)
        for x in a:
            prev=0
            for j,y in enumerate(b,1):
                old=dp[j]
                dp[j]=prev+1 if x==y else max(dp[j],dp[j-1])
                prev=old
        return dp[-1]
    rotations=[0]+[i for i,v in enumerate(obs) if expected and v==expected[0][1] and i]
    best=max((lcs([v for _,v in expected],obs[i:]+obs[:i]) for i in rotations),default=0)
    return {"matched_named_occurrences":best,"expected_named_occurrences":len(expected),"method":"ordered LCS on nearest direction-compatible street samples, candidate loop rotation only; no verified alignment"}
def stop_refs(value):
    v=(value or "").strip()
    if v=="6 (Llano Grande-La Julita)":return {"6"}
    if re.fullmatch(r"[1-5](?:-[1-5])*-?",v):return set(v.strip("-").split("-"))
    return set()
def stop_review(paths,stops,ref):
    lines=[LineString([xy(p) for p in q]) for q in paths if len(q)>1]
    out=[]
    for f in stops:
        a=f["attributes"]
        if ref not in stop_refs(a["Rutas_TPC"]):continue
        point=Point(xy(f["geometry"]["points"][0]))
        dist=min(l.distance(point) for l in lines)
        out.append({"source_fid":a["FID"],"source_stop_id":a["ID"],"distance_m":round(dist,2),"candidate_near_30m":dist<=30,"current_assignment":False})
    return out
def topology_review(data,ways):
    byid={w["id"]:w for w in ways if w["type"]=="way"}
    results=[]
    for c in data["cases"]:
        checks=[]
        for e in c["evidence"]:
            w=byid.get(e["way_id"])
            checks.append({"way_id":e["way_id"],"present":bool(w),"tags_match":bool(w) and all(w["tags"].get(k)==e[k] for k in ("name","oneway","highway") if k in e),"observed_tags":{k:w["tags"].get(k) for k in ("name","highway","oneway","bus","psv") } if w else {}})
        results.append({"id":c["id"],"all_source_tags_match":all(x["tags_match"] for x in checks),"checks":checks,"decision":c["decision"]})
    return results
def main():
    p=argparse.ArgumentParser()
    for arg in ("gis","capture","selected","legal","itineraries","conflicts","out"):p.add_argument("--"+arg,type=Path,required=True)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    ways=pinned(a.capture/"original-roads.json","roads")["elements"]
    screen=RoadScreen(ways)
    routes=pinned(a.gis/"municipal-sitp/layer-2-features.json","routes")["features"]
    stops=pinned(a.gis/"amco-stops-updated/layer-0-features.json","stops")["features"]
    new=pinned(a.selected/"candidate-shapes.geojson","selected")["features"]
    selection=pinned(a.selected/"selection-review.json","selection")
    legal=read(a.legal)["routes"]
    patterns=read(a.itineraries)["patterns"]
    byref=defaultdict(list)
    for f in routes:
        ref=ref_from_name(f["attributes"]["Ruta"])
        if ref:byref[ref].append(f)
    inventory=[];all_metrics=[]
    for r in legal:
        ref=r["ref"]
        if r["legal_status_2021"]=="suspended_article_2":continue
        features=[]
        for f in byref[ref]:
            paths=f["geometry"]["paths"];oid=f["attributes"]["OBJECTID"]
            metrics=screen.check(paths);gap=endpoint_gap(paths)
            s=stop_review(paths,stops,ref)
            matches=[{"pattern":p["pattern"],**legal_road_match(p,metrics["nearest_compatible_street_names"])} for p in patterns if p["ref"]==ref]
            result={"object_id":oid,"historical_name":f["attributes"]["Ruta"],"path_count":len(paths),"end_gap_m":gap,**metrics,"source_stop_links":s,"legal_name_screen":matches}
            all_metrics.append({"ref":ref,**result})
            if metrics["length_km"]>=1:features.append(result)
        selected_features=[f["properties"] for f in new if f["properties"]["ref"]==ref or ref=="26" and f["properties"]["ref"]=="26A"]
        # Use reproducible classes, not an automatic winning shape. Candidate
        # can fail because capture is geographically incomplete, not route error.
        closed=[f for f in features if f["path_count"]==1 and f["end_gap_m"]<=50]
        plausible=[f for f in closed if f["inside_capture_pct"]>=95 and (f["road_within_25m_pct_of_inside"] or 0)>=90 and (f["direction_plausible_pct_of_inside"] or 0)>=80]
        if selected_features:status="reconstructed_research_patterns_reviewed_not_verified"
        elif not features:status="no_complete_historical_candidate"
        elif plausible:status="historical_closed_road_screen_candidate"
        elif closed:status="historical_closed_requires_network_or_coverage_review"
        else:status="historical_open_or_multipart_requires_review"
        inventory.append({"ref":ref,"source_act":r["source_act"],"operator":r["operator"],"legal_title":r["legal_title_abbreviated"],"status":status,"historical_candidate_ids":[f["object_id"] for f in features],"road_screen_candidate_ids":[f["object_id"] for f in plausible],"new_selected_patterns":selected_features,"current_alignment_verified":False})
    conflicts=topology_review(read(a.conflicts),ways)
    save(a.out/"route-worklist.json",inventory);save(a.out/"historical-geometry-screen.json",all_metrics);save(a.out/"route14-topology-review.json",conflicts)
    save(a.out/"selected-gap-patterns.json",selection)
    summary={"route_families":len(inventory),"status_counts":dict(Counter(r["status"] for r in inventory)),"historical_features_screened":len(all_metrics),"transcribed_new_patterns":len(patterns),"verified_topology_evidence_cases":sum(x["all_source_tags_match"] for x in conflicts),"ready_for_current_release":0}
    save(a.out/"summary.json",summary)
    print("TPC_WORKLIST",json.dumps(summary),flush=True)
    for r in inventory:print("TPC_ROUTE_SCREEN",json.dumps(r,ensure_ascii=False),flush=True)
    for f in all_metrics:
        if f["ref"] in {"4","5"}:print("TPC_FIRST_BATCH",json.dumps({k:v for k,v in f.items() if k not in ("nearest_compatible_street_names","source_stop_links")}|{"near_labeled_stops":sum(s["candidate_near_30m"] for s in f["source_stop_links"]),"labeled_stops":len(f["source_stop_links"])},ensure_ascii=False),flush=True)
if __name__=="__main__":main()
