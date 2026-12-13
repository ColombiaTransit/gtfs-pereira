"""Review the nine remaining length flags against original OSM route relations.

No generated road links, no stop reordering, and no inferred service schedule.
"""
import argparse, hashlib, json, math
from pathlib import Path
from private_overpass import query_overpass
from review_busae_directions import original_ways, ordered, source_segments, slice_path
from select_feeder_candidates import corridor_coverage, pair_from_loop
from collect_busae_feeders import xy

TARGETS={"C8":9628619,"C10":9689943,"C13":9695752,"C19":9696167,"C22":9696210,"C26":9701125,"C27":9701201,"D7":9711425,"D16":9833170}
UPIT={"C8":30,"C10":27,"C13":21,"C19":12,"C22":9,"C26":5,"C27":4,"D7":33,"D16":15}
SLUG_NAMES={"C8":"perla del sur","C10":"2500 lotes","C13":"villa ligia","C19":"montelíbano","C22":"altavista","C26":"salamanca","C27":"utp","D7":"calle 52","D16":"milán"}

def signature(r):return [(m["type"],m["ref"],m.get("role","")) for m in r["members"]]
def length(p):return source_segments(p)[1]
def stop_coords(s):return (float(s["longitude"]),float(s["latitude"]))
def join_gap(paths):
    a,b=paths
    return [math.dist(xy(a[-1]),xy(b[0])),math.dist(xy(b[-1]),xy(a[0]))]
def diagnose(path,stops):
    hits,failed=ordered(path,stops,50)
    if hits is None:return {"failed_sequence":failed,"failed_stop_id":stops[failed-1]["stop_id"]},None
    first,last=hits[0],hits[-1]
    if last[1]<=first[1]:return {"failed_sequence":"degenerate_slice"},None
    p=slice_path(path,first,last)
    return {"first_chainage_m":round(first[1],2),"last_chainage_m":round(last[1],2),"max_offset_m":round(max(h[0] for h in hits),2),"length_m":round(length(p),2)},p
def main():
    parser=argparse.ArgumentParser()
    for arg in ("busae","selection","upit","pinned","detail","out"):parser.add_argument("--"+arg,type=Path,required=True)
    parser.add_argument("--osm-input",type=Path,help="Replay an already captured response without a network request.")
    a=parser.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    def read(p):return json.loads(p.read_text())
    def save(n,o):(a.out/n).write_text(json.dumps(o,ensure_ascii=False,indent=2))
    pinned_raw=a.pinned.read_bytes()
    if hashlib.sha256(pinned_raw).hexdigest()!="342b5b7b78d602e441df385e10a069f287faae9a97ea2d3096eabe9434e56d64":raise ValueError("Pinned route inventory changed")
    old={r["id"]:r for r in json.loads(pinned_raw)["elements"]}
    if a.osm_input:raw=a.osm_input.read_bytes();data=json.loads(raw)
    else:
        query="[out:json][timeout:90];relation(id:"+",".join(map(str,TARGETS.values()))+");out geom;"
        raw,data=query_overpass(query)
    (a.out/"original-relations.json").write_bytes(raw)
    rels={r["id"]:r for r in data["elements"] if r["type"]=="relation"}
    if set(rels)!=set(TARGETS.values()):raise ValueError("Missing or unexpected OSM relation")
    upraw=a.upit.read_bytes()
    if hashlib.sha256(upraw).hexdigest()!="7f70bbc3b25a29b64afc3d416f1d6b0fad873cab8ca370f17e5e66ec7a8ca7fa":raise ValueError("UPIT source changed")
    up={r["attributes"]["objectid"]:r["geometry"]["paths"] for r in json.loads(upraw)["features"]}
    desc=read(a.detail);selection=read(a.selection/"report.json")
    selected={f["properties"]["journey_id"]:f for f in read(a.selection/"selected-review-candidates.geojson")["features"]}
    rows={r["ref"]:r for r in read(a.busae/"feeder-report.json") if r["ref"] in TARGETS}
    alternatives=[];reports=[]
    for ref,rid in TARGETS.items():
        r=rels[rid]
        if r["tags"].get("ref")!=ref:raise ValueError("OSM identity mismatch")
        if signature(r)!=signature(old[rid]):raise ValueError("OSM relation changed since pinned inventory; review before selection")
        row=rows[ref];lid=row["line_id"]
        ids=[j["journey_id"] for j in row["journeys"]]
        patterns=[(j,read(a.busae/f"{lid}-{j}-stops.json")["data"]) for j in ids]
        source_text=[d for d in desc if SLUG_NAMES[ref] in d["title"].lower() and d["label"].startswith("Alimentadoras")]
        if len(source_text)!=1:raise ValueError(f"Unmatched official description {ref}")
        result={"ref":ref,"line_id":lid,"relation_id":rid,"official_description_url":source_text[0]["url"],"official_direction_text":source_text[0]["direction_text"],"source_member_signature_matches":True,"patterns":{},"pair_candidates":[],"status":"retain_previous_candidate_pending_review"}
        reports.append(result)
        for j,s in patterns:
            current=selected[j]["geometry"]["coordinates"]
            result["patterns"][str(j)]={"current_length_m":round(length(current),1),"stops":len(s),"alternatives":[]}
        try:osm_loop=original_ways(r)
        except ValueError as e:
            result["osm_geometry_error"]=str(e);osm_loop=None
        upit_paths=up[UPIT[ref]]
        if len(upit_paths)!=1:raise ValueError("Unexpected multipart UPIT loop")
        loops={"UPIT":upit_paths[0]}
        if osm_loop:loops["OSM"]=osm_loop
        result["loop_lengths_m"]={k:round(length(p),1) for k,p in loops.items()}
        if osm_loop:
            result["loop_corridor_coverage"]={"osm_in_upit":round(corridor_coverage(osm_loop,loops["UPIT"]),4),"upit_in_osm":round(corridor_coverage(loops["UPIT"],osm_loop),4)}
        for src,loop in loops.items():
            for j,stops in patterns:
                diag,p=diagnose(loop,stops)
                item={"source":src,**diag}
                if p:
                    item["source_slice_in_busae_corridor"]=round(corridor_coverage(p,selected[j]["geometry"]["coordinates"]),4)
                    item["busae_in_source_slice_corridor"]=round(corridor_coverage(selected[j]["geometry"]["coordinates"],p),4)
                    alternatives.append({"type":"Feature","properties":{"journey_id":j,"ref":ref,"source":src,"status":"individual_review_candidate"},"geometry":{"type":"LineString","coordinates":p}})
                result["patterns"][str(j)]["alternatives"].append(item)
            # Original recorded direction only. Never reverse a route relation to fill gaps.
            pair=pair_from_loop(loop,patterns)
            if pair:
                byid={p["journey_id"]:p for p in pair}
                paths=[byid[j]["path"] for j in ids]
                gaps=join_gap(paths)
                coverage={str(j):round(corridor_coverage(byid[j]["path"],selected[j]["geometry"]["coordinates"]),4) for j in ids}
                other_source="UPIT" if src=="OSM" else "OSM"
                other=loops.get(other_source)
                corroboration=round(min(corridor_coverage(p,other) for p in paths),4) if other else None
                # Criteria are diagnostics, not operational verification.
                strong=max(gaps)<=100 and min(coverage.values())>=.90 and corroboration is not None and corroboration>=.90
                pair_result={"source":src,"length_m":round(sum(length(p) for p in paths),1),"endpoint_gaps_m":[round(g,1) for g in gaps],"max_stop_offset_m":round(max(p["max_offset_m"] for p in pair),2),"coverage_in_busae":coverage,"minimum_cross_source_corridor_coverage":corroboration,"strong_geographic_candidate":strong}
                result["pair_candidates"].append(pair_result)
                if strong:
                    result["status"]="strong_cross_source_candidate_review_required"
                    for j in ids:alternatives.append({"type":"Feature","properties":{"journey_id":j,"ref":ref,"source":src,"status":"strong_cross_source_pair_candidate"},"geometry":{"type":"LineString","coordinates":byid[j]["path"]}})
        print("RESIDUAL_FEEDER",json.dumps(result,ensure_ascii=False),flush=True)
    save("report.json",reports)
    save("candidate-alternatives.geojson",{"type":"FeatureCollection","features":alternatives})
    summary={"routes":len(reports),"strong_pair_candidates":[r["ref"] for r in reports if r["status"].startswith("strong_")],"remaining_review":[r["ref"] for r in reports if r["status"].startswith("retain_")],"source_sha256":hashlib.sha256(raw).hexdigest(),"attribution":"© OpenStreetMap contributors, ODbL","limitations":"Historical source and corridor comparison only. No replacement applied to existing candidate dataset; no new roads, stop moves, schedules or publication."}
    save("summary.json",summary);print("RESIDUAL_FEEDER_SUMMARY",json.dumps(summary),flush=True)
if __name__=="__main__":main()
