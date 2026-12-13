"""Offline monotone anchor and detour comparison of candidate shapes.
A closed loop or global nearest distance alone does not establish a correct route.
"""
import argparse,json,math
from pathlib import Path
from collections import Counter
import numpy as np

def load(p):return json.loads(p.read_text())
def xy(p):return [p[0]*110806,p[1]*111195]
def projection_options(line,point):
    arr=np.asarray([xy(p) for p in line],dtype=float)
    delta=np.diff(arr,axis=0);length=np.linalg.norm(delta,axis=1)
    cum=np.r_[0,np.cumsum(length)]
    q=np.asarray(xy(point))
    t=np.clip(np.sum((q-arr[:-1])*delta,axis=1)/np.maximum(length**2,1e-12),0,1)
    d=np.linalg.norm(arr[:-1]+t[:,None]*delta-q,axis=1)
    return cum[:-1]+t*length,d
def ordered(line,anchors,tol=25):
    """Earliest valid chainage preserves future options; repeated origin at end
    must use the final endpoint, not the initial occurrence."""
    last=0;rows=[]
    for i,a in enumerate(anchors):
        ds,d=projection_options(line,a["coordinate"])
        candidates=np.flatnonzero((ds>=last-1e-6)&(d<=tol))
        if i==len(anchors)-1:
            end=math.dist(xy(line[-1]),xy(a["coordinate"]))
            if end<=tol:
                candidates=np.array([len(ds)-1]) if ds[-1]>=last-1e-6 else np.array([],dtype=int)
                if len(candidates):
                    ds[-1]=sum(math.dist(xy(x),xy(y)) for x,y in zip(line,line[1:]));d[-1]=end
        if not len(candidates):
            rows.append({"sequence":a["sequence"],"label":a["label"],"status":"no_ordered_projection"});continue
        # Prefer close fits within 8m, then earliest chainage. If no close
        # option exists use earliest within tolerance, not global nearest.
        close=candidates[d[candidates]<=8]
        k=(close if len(close) else candidates)[0]
        chain=max(last,float(ds[k]))
        rows.append({"sequence":a["sequence"],"label":a["label"],"chainage_m":round(chain,2),"offset_m":round(float(d[k]),2),"coordinate":a["coordinate"],"status":"matched"})
        last=chain
    return rows
def audit(report,line):
    hits=ordered(line,report["anchors"])
    legs=[]
    for a,b in zip(hits,hits[1:]):
        if a["status"]!="matched" or b["status"]!="matched":continue
        along=b["chainage_m"]-a["chainage_m"];direct=math.dist(xy(a["coordinate"]),xy(b["coordinate"]))
        ratio=along/max(direct,1)
        if along>=400 and ratio>=2.5:
            legs.append({"from_sequence":a["sequence"],"to_sequence":b["sequence"],"from":a["label"],"to":b["label"],"along_m":round(along,2),"direct_m":round(direct,2),"ratio":round(ratio,2)})
    return {"ref":report["ref"],"pattern":report["pattern"],"length_km":report["length_km"],"matched_anchors":sum(x["status"]=="matched" for x in hits),"anchor_count":len(hits),"unmatched_anchors":[x for x in hits if x["status"]!="matched"],"ordered_projections":hits,"detour_candidates":sorted(legs,key=lambda x:-x["along_m"]),"matched_named_roads":report["road_review"]["matched_in_order"],"expected_named_roads":report["road_review"]["expected_road_occurrences"],"unmatched_named_roads":report["road_review"]["unmatched_road_occurrences"],"unanchored_legal_occurrences":report["unanchored_legal_occurrences"]}
def from_dir(folder):
    reports=load(folder/"route-reports.json")
    features=load(folder/"candidate-shapes.geojson")["features"]
    shapes={(f["properties"]["ref"],f["properties"]["pattern"]):f["geometry"]["coordinates"] for f in features}
    return {(r["ref"],r["pattern"]):audit(r,shapes[(r["ref"],r["pattern"])]) for r in reports if (r["ref"],r["pattern"]) in shapes}
def main():
    p=argparse.ArgumentParser()
    for arg in ("prior","candidate","out"):p.add_argument("--"+arg,type=Path,required=True)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    before=from_dir(a.prior);after=from_dir(a.candidate)
    results=[]
    for key,r in after.items():
        prev=before.get(key)
        r["previous_length_km"]=prev["length_km"] if prev else None
        r["length_delta_km"]=round(r["length_km"]-prev["length_km"],3) if prev else None
        r["previous_detour_count"]=len(prev["detour_candidates"]) if prev else None
        r["previous_matched_named_roads"]=prev["matched_named_roads"] if prev else None
        r["candidate_not_verified"]=True
        results.append(r)
    (a.out/"ordered-leg-audit.json").write_text(json.dumps(results,ensure_ascii=False,indent=2))
    for r in results:
        print("TPC_ORDERED_AUDIT",json.dumps({k:v for k,v in r.items() if k not in ("ordered_projections","unanchored_legal_occurrences","unmatched_named_roads")},ensure_ascii=False),flush=True)
if __name__=="__main__":main()
