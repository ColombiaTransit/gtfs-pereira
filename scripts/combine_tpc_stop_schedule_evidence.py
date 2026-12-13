"""Join stop evidence without silently merging distinct boarding sides.
Produce ranked geometric passage candidates and explicit legal schedule blocks.
No passenger timetable or operating days inferred.
"""
import argparse,json,math,bisect,re
from pathlib import Path
from collections import Counter,defaultdict
from shapely.geometry import LineString
from integrate_tpc_research_shapes import read,save,xy

def side_at(line,chain,point):
    # Local tangent spans 8m, avoiding unstable individual tiny segments.
    a=line.interpolate(max(0,chain-4));b=line.interpolate(min(line.length,chain+4))
    c=line.interpolate(chain);dx=b.x-a.x;dy=b.y-a.y
    norm=math.hypot(dx,dy)
    if norm<1:return {"side":"uncertain","signed_offset_m":None,"bearing_deg":None}
    offset=(dx*(point[1]-c.y)-dy*(point[0]-c.x))/norm
    return {"side":"right" if offset<-3 else "left" if offset>3 else "center_or_uncertain","signed_offset_m":round(offset,2),"bearing_deg":round(math.degrees(math.atan2(dx,dy))%360,1)}

def collect(features,amco,osm,alinks,olinks,pairs):
    stops={}
    for s in amco:stops["amco:"+str(s["fid"])]={**s,"source":"AMCO","id":"amco:"+str(s["fid"])}
    for s in osm:stops["osm:"+s["id"]]={**s,"source":"OSM","id":"osm:"+s["id"]}
    shapes={f["properties"]["shape_id"]:LineString([xy(p) for p in f["geometry"]["coordinates"]]) for f in features}
    links=[];by=defaultdict(list)
    for source,rows in [("amco",alinks),("osm",olinks)]:
        for r in rows:
            sid=source+":"+str(r["fid"] if source=="amco" else r["osm_id"])
            stop=stops[sid];line=shapes[r["shape_id"]]
            for v in r["visits"]:
                if not 0<=v["chainage_m"]<=line.length+.02:raise ValueError("Invalid chainage")
                p=side_at(line,v["chainage_m"],xy(stop["coordinate"]))
                evidence=r["status"]
                eligible=evidence in ("historical_label_and_proximity_candidate","bus_stop_proximity_candidate","ref_membership_candidate_network_review","unlabeled_spatial_candidate_only","near_other_shape_not_labeled")
                rank="review_only"
                if eligible and p["side"]=="right":
                    rank="right_side_labeled_candidate" if evidence in ("historical_label_and_proximity_candidate","ref_membership_candidate_network_review") else "right_side_spatial_candidate"
                row={"shape_id":r["shape_id"],"stop_source_id":sid,"source_status":evidence,"rank":rank,**v,**p,"verified":False}
                links.append(row);by[r["shape_id"]].append(row)
    # Pairs are kept separate; same-side on a shared shape is supporting evidence,
    # opposite-side passages are a reason not to deduplicate.
    bystop=defaultdict(list)
    for row in links:bystop[row["stop_source_id"]].append(row)
    review=[]
    for p in pairs:
        aid="amco:"+str(p["amco_fid"]);oid="osm:"+p["osm_id"]
        same=opposite=0
        for a in bystop[aid]:
            for o in bystop[oid]:
                if a["shape_id"]!=o["shape_id"] or abs(a["chainage_m"]-o["chainage_m"])>30:continue
                if a["side"] in ("left","right") and o["side"] in ("left","right"):
                    if a["side"]==o["side"]:same+=1
                    else:opposite+=1
        status="opposite_side_conflict" if opposite else "same_side_candidate_review" if same else "insufficient_direction_evidence"
        review.append({**p,"amco_id":aid,"osm_id":oid,"same_side_visits":same,"opposite_side_visits":opposite,"review":status,"merged":False})
    gaps={}
    for sid,line in shapes.items():
        rows=sorted(by[sid],key=lambda x:x["chainage_m"])
        ranked=[v for v in rows if v["rank"]!="review_only"]
        bounds=[0]+[v["chainage_m"] for v in ranked]+[line.length]
        gaps[sid]={"passage_counts":dict(Counter(v["rank"] for v in rows)),"right_side_candidate_stops":len({v["stop_source_id"] for v in ranked}),"max_candidate_gap_m":round(max(b-a for a,b in zip(bounds,bounds[1:])),2),"gaps_over_1000m":[{"from_m":round(a,2),"to_m":round(b,2),"length_m":round(b-a,2)} for a,b in zip(bounds,bounds[1:]) if b-a>1000]}
    return list(stops.values()),links,review,gaps

def minute(t):
    if not re.fullmatch(r"[0-2][0-9]:[0-5][0-9]",t) or int(t[:2])>23:raise ValueError("Invalid source time "+t)
    return int(t[:2])*60+int(t[3:])

def schedule(legal):
    out=[]
    for r in legal:
        if r["legal_status_2021"]=="suspended_article_2":continue
        row={"ref":r["ref"],"source_act":r["source_act"],"pdf_pages":r.get("pdf_pages"),"operator":r["operator"],"day_types":None,"current_operation_verified":False}
        for k in ("peak_headway_min","offpeak_headway_min","general_headway_min"):row[k]=r.get(k)
        blocks=[]
        for field in ("explicit_windows","variant_windows"):
            for w in r.get(field,[]):
                if minute(w["end"])<=minute(w["start"]) or w["headway_min"]<=0:raise ValueError("Invalid legal window")
                blocks.append({**w,"source_field":field,"scope":"variant_identity_review" if field=="variant_windows" else "parent_route_window","day_types":None})
        departures=[]
        for field in ("explicit_departures","explicit_variant_departures"):
            for v in r.get(field,[]):
                for t in v["times"]:minute(t)
                departures.append({**v,"source_field":field,"day_types":None})
        row.update(windows=blocks,departures=departures,notes=r.get("variant_notes_preliminary"),main_window_status="explicit_partial_windows" if r.get("explicit_windows") else "not_transcribed",variant_refs=r.get("variant_refs_2022",[]))
        out.append(row)
    return out

def main():
    p=argparse.ArgumentParser()
    for k in ("integrated","osm","legal","out"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    f=read(a.integrated/"nominal-shapes.geojson")["features"]
    if len(f)!=46:raise ValueError("Unexpected shape count")
    s,l,d,g=collect(f,read(a.integrated/"stop-inventory.json"),read(a.osm/"osm-stops.json"),read(a.integrated/"stop-candidates.json"),read(a.osm/"osm-stop-candidates.json"),read(a.osm/"possible-amco-osm-duplicates.json"))
    w=schedule(read(a.legal)["routes"])
    for name,val in [("combined-stop-inventory",s),("directional-passage-candidates",l),("duplicate-review",d),("shape-gap-review",g),("legal-schedule-blocks",w)]:save(a.out/(name+".json"),val)
    summary={"source_stop_objects":len(s),"passages":len(l),"passage_rank_counts":dict(Counter(v["rank"] for v in l)),"duplicate_review":dict(Counter(v["review"] for v in d)),"shapes_with_right_side_candidates":sum(bool(v["right_side_candidate_stops"]) for v in g.values()),"shapes_with_gaps_over_1km":sum(bool(v["gaps_over_1000m"]) for v in g.values()),"parent_routes":len(w),"main_routes_with_explicit_windows":sum(v["main_window_status"]=="explicit_partial_windows" for v in w),"explicit_window_blocks":sum(len(v["windows"]) for v in w),"explicit_departure_groups":sum(len(v["departures"]) for v in w),"verified_stop_assignments":0,"notes":"Right-side is geometric only; no road/carriageway or current operating permission confirmed. No deduplication or invented schedules."}
    save(a.out/"summary.json",summary);print("TPC_COMBINED_EVIDENCE",json.dumps(summary,ensure_ascii=False),flush=True)
if __name__=="__main__":main()
