"""Replay the captured route43 place evidence with manually resolved identities.
No broad rediscovery and no change to the previously selected 45 shapes.
"""
import argparse,json,hashlib
from pathlib import Path
from repair_tpc_priority_routes import pinned,reconstruct43,read,save,line,d
from reconstruct_tpc_gap_candidates import RoadIndex
from resolve_tpc_gap_anchors import bus_way
from audit_tpc_candidate_legs import ordered

def main():
    p=argparse.ArgumentParser()
    for k in ("nominal","capture","priority","plan","itineraries","out"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    ways={}
    for src in [a.capture/"original-roads.json",a.nominal/"west-north-overpass-original.json"]:
        for w in pinned(src)["elements"]:
            if bus_way(w):ways.setdefault(w["id"],w)
    nodes={n:[q["lon"],q["lat"]] for w in ways.values() for n,q in zip(w["nodes"],w["geometry"])}
    index=RoadIndex(list(ways.values()));places={}
    for f in sorted(a.priority.glob("target-*.json")):
        for el in read(f)["elements"]:places[(el["type"],el["id"])]=el
    if not places:raise ValueError("Captured place evidence missing")
    plan=read(a.plan);records=read(a.itineraries)["patterns"];reports=[];features=[]
    for r in records:
        if r["ref"] not in ("43","43A"):continue
        shape,report=reconstruct43(r,plan,places,nodes,index)
        if shape:
            hits=ordered(shape,report["anchors"]);count=sum(x["status"]=="matched" for x in hits)
            report.update(ordered_anchor_count=count,anchor_count=len(hits),ordered_anchor_review=hits)
            report["status"]="legal_landmark_loop_candidate" if count==len(hits) and report["end_gap_m"]<=25 else "requires_order_or_closure_review"
            features.append({"type":"Feature","properties":{"ref":r["ref"],"pattern":r["pattern"],"status":report["status"],"length_km":report["length_km"],"source_act":r["source_act"],"current_alignment_verified":False},"geometry":{"type":"LineString","coordinates":shape}})
        reports.append(report)
        print("TPC_43_RESOLVED",json.dumps({k:v for k,v in report.items() if k not in ("anchors","unresolved_places","unanchored_legal_occurrences","ordered_anchor_review","road_review")}|{"street_matches":report.get("road_review",{}).get("matched_in_order"),"street_occurrences":report.get("road_review",{}).get("expected_road_occurrences")},ensure_ascii=False),flush=True)
    save(a.out/"route43-candidates.geojson",{"type":"FeatureCollection","features":features});save(a.out/"route43-reports.json",reports)
    summary={"patterns":len(reports),"candidate_shapes":len(features),"missing_landmarks":[{"ref":r["ref"],"labels":r["missing_required_landmarks"]} for r in reports if r["missing_required_landmarks"]],"verified_current_alignments":0,"notes":"Curated OSM object identities from prior pinned capture; no full legal name verification or stop mapping. Old 43 is not silently replaced."}
    save(a.out/"summary.json",summary);print("TPC_43_RESOLUTION_SUMMARY",json.dumps(summary,ensure_ascii=False),flush=True)
if __name__=="__main__":main()
