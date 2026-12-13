"""Targeted offline evidence checks and a single carriageway experiment.
Use v2 geometry as baseline, never adopt a longer candidate simply for an
extra text match. V3 26A is geometrically unchanged and supplies the extra
Calle17 anchor. All outputs remain nominal research candidates.
"""
import argparse,json,hashlib,copy,math
from pathlib import Path
from shapely.geometry import LineString,Point
from audit_tpc_candidate_legs import ordered,audit
from reconstruct_tpc_gap_candidates import request_route,road_review

PINS={"v2":{"route-reports.json":"dab4abd82c1393eba3b804d49e7171011132a5a4cd20ec9d53f5e0cf86d0a4c2","candidate-shapes.geojson":"6f38a1694b8e6a4842f01a30d3e91f10da844f5ee84b78c7efb975841177d11c"},"v3":{"route-reports.json":"8a5050c908c07c553d88175bf0b6453ed8fa34aa008e1f0c25bbdd8da7c9fb13","candidate-shapes.geojson":"f6cf2b61ea2651007bd24aa24cb68123f11e061276c92e470d232d2a5e910763"}}
ROAD_SHA="483e8030fa33d4fcb3a08d598c664097ad2ddb119272ca37373a482b7b421603"
def pinned(path,sha):
    b=path.read_bytes()
    if hashlib.sha256(b).hexdigest()!=sha:raise ValueError("Pinned artifact changed: "+path.name)
    return json.loads(b)
def xy(p):return (p[0]*110806,p[1]*111195)
def save(p,obj):p.write_text(json.dumps(obj,ensure_ascii=False,indent=2))
def key(row):return (row["ref"],row["pattern"])
def load_version(folder,version):
    reports=pinned(folder/"route-reports.json",PINS[version]["route-reports.json"])
    shapes=pinned(folder/"candidate-shapes.geojson",PINS[version]["candidate-shapes.geojson"])["features"]
    return {key(r):r for r in reports},{key(f["properties"]):f for f in shapes}
def node_index(ways):
    nodes={};members={}
    for w in ways:
        if w.get("type")!="way" or not w.get("geometry"):continue
        for n,p in zip(w["nodes"],w["geometry"]):
            nodes[n]=[p["lon"],p["lat"]]
            members.setdefault(n,[]).append({"id":w["id"],"name":w["tags"].get("name"),"oneway":w["tags"].get("oneway"),"bridge":w["tags"].get("bridge"),"layer":w["tags"].get("layer")})
    return nodes,members
def witness(line,report,nodes,members,node_id,street,after_seq,before_seq):
    """Confirm real node on the required section of the ordered shape."""
    hits=ordered(line,report["anchors"])
    a=[h["chainage_m"] for h in hits if h["status"]=="matched" and h["sequence"]==after_seq]
    b=[h["chainage_m"] for h in hits if h["status"]=="matched" and h["sequence"]==before_seq]
    if not a or not b:raise ValueError("Missing bounding anchor")
    ls=LineString([xy(p) for p in line]);pt=Point(xy(nodes[node_id]))
    chain=ls.project(pt);offset=ls.distance(pt)
    matching=[w for w in members[node_id] if w["name"]==street]
    ok=bool(matching) and offset<=5 and max(a)-2<=chain<=min(b)+2
    return {"node_id":node_id,"street":street,"chainage_m":round(chain,2),"offset_m":round(offset,2),"bounding_sequences":[after_seq,before_seq],"bounding_chainage_m":[max(a),min(b)],"source_ways":matching,"confirmed_geometric_passage":ok}
def assess_repeated(report,line,nodes,members):
    if report["ref"]=="26":
        return [witness(line,report,nodes,members,4974402095,"Avenida 30 de Agosto",4,6),witness(line,report,nodes,members,4974401445,"Avenida 30 de Agosto",6,8)]
    if report["ref"]=="26A":
        return [witness(line,report,nodes,members,5242996865,"Calle 17",8,10),witness(line,report,nodes,members,881263565,"Calle 17",10,12),witness(line,report,nodes,members,12168942880,"Conexión vial Álamos – Pinares",7,8)]
    return []
def repair(report,line,itinerary,nodes,members):
    candidate=copy.deepcopy(report)
    # The old node is on northbound Calle17. The source Carrera15 segment
    # coming from Calle18 actually connects to southbound node 921748702.
    matching=[a for a in candidate["anchors"] if a.get("junction")==["Carrera 15","Calle 17"]]
    if len(matching)!=1:raise ValueError("Expected one Carrera15 / Calle17 junction")
    a=matching[0];old=a["coordinate"];new=nodes[921748702]
    if not any(w["id"]==541181972 and w["oneway"]=="yes" for w in members[921748702]):raise ValueError("Expected directed Carrera15 approach missing")
    if not any(w["id"]==907982449 and w["oneway"]=="yes" for w in members[921748702]):raise ValueError("Expected directed Calle17 departure missing")
    a.update(coordinate=new,source_coordinate=new,offset_m=0,osm_way=907982449,road_name="Calle 17",source={"type":"osm_node","id":921748702},note="Verified southbound junction topology; experimental replacement")
    points=[a["coordinate"] for a in candidate["anchors"]]
    points=[v for i,v in enumerate(points) if not i or math.dist(xy(v),xy(points[i-1]))>1]
    result=request_route(points);new_line=result["points"]["coordinates"]
    ls=LineString([xy(p) for p in new_line])
    candidate.update(length_km=round(ls.length/1000,3),graphhopper_minutes=round(result["time"]/60000,2),road_review=road_review(itinerary,result),end_gap_m=round(math.dist(xy(new_line[0]),xy(new_line[-1])),2))
    before=audit(report,line);after=audit(candidate,new_line)
    old_w=assess_repeated(report,line,nodes,members);new_w=assess_repeated(candidate,new_line,nodes,members)
    # Select only a genuine improvement without introducing a lost
    # ordered anchor, named street regression or new witness failure.
    accepted=(after["matched_anchors"]==after["anchor_count"] and candidate["end_gap_m"]<=10 and candidate["length_km"]<report["length_km"]-.05 and after["matched_named_roads"]>=before["matched_named_roads"] and all(w["confirmed_geometric_passage"] for w in new_w))
    return candidate,new_line,{"old_junction":old,"new_junction":new,"old_length_km":report["length_km"],"new_length_km":candidate["length_km"],"old_named_road_matches":before["matched_named_roads"],"new_named_road_matches":after["matched_named_roads"],"ordered_anchors":after["matched_anchors"],"anchor_count":after["anchor_count"],"old_detour_count":len(before["detour_candidates"]),"new_detour_count":len(after["detour_candidates"]),"candidate_witnesses":new_w,"accepted_research_improvement":accepted}
def main():
    p=argparse.ArgumentParser()
    for name in ("v2","v3","capture","itineraries","out"):p.add_argument("--"+name,type=Path,required=True)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    r2,f2=load_version(a.v2,"v2");r3,f3=load_version(a.v3,"v3")
    nodes,members=node_index(pinned(a.capture/"original-roads.json",ROAD_SHA)["elements"])
    routes={key(r):r for r in json.loads(a.itineraries.read_text())["routes"]}
    selected=[];reports=[];features=[];experiments=[]
    for k,report in r2.items():
        ref,pattern=k;version="v2";line=f2[k]["geometry"]["coordinates"]
        if ref=="26A":
            if line!=f3[k]["geometry"]["coordinates"]:raise ValueError("26A geometry changed unexpectedly")
            report=r3[k];version="v3_same_geometry"
        else:
            c,cl,comparison=repair(report,line,routes[k]["itinerary"],nodes,members)
            experiments.append({"ref":ref,"pattern":pattern,**comparison})
            if comparison["accepted_research_improvement"]:report,line,version=c,cl,"v2_southbound_calle17"
        proof=assess_repeated(report,line,nodes,members)
        r=audit(report,line)
        row={"ref":ref,"pattern":pattern,"selected_version":version,"length_km":report["length_km"],"ordered_anchor_count":r["matched_anchors"],"anchor_count":r["anchor_count"],"matched_named_roads":r["matched_named_roads"],"expected_named_roads":r["expected_named_roads"],"repeated_street_witnesses":proof,"detour_candidates":r["detour_candidates"],"status":"nominal_research_candidate_not_verified","limitations":"Landmark and rural area waypoints approximate; no actual stop sequence or operating confirmation. All residual legal road mismatches retained."}
        if ref in {"26","26A"}:
            row["repeated_street_passages_confirmed"]=all(w["confirmed_geometric_passage"] for w in proof)
        if ref=="26A":
            row["utp_alamos_review"]="Current shape traverses Conexión vial Álamos – Pinares; OSM way1314728271 is a bridge at the grade-separated crossing. The indirect connection is geographically plausible, not evidence of an incorrect route. No forced shortcut."
        selected.append(row);reports.append(report)
        features.append({"type":"Feature","properties":{"ref":ref,"pattern":pattern,"selected_version":version,"length_km":report["length_km"],"status":row["status"]},"geometry":{"type":"LineString","coordinates":line}})
        print("TPC_SELECTED",json.dumps({k:v for k,v in row.items() if k not in ("detour_candidates","repeated_street_witnesses")},ensure_ascii=False),flush=True)
    save(a.out/"selection-review.json",selected);save(a.out/"experiments.json",experiments);save(a.out/"route-reports.json",reports);save(a.out/"candidate-shapes.geojson",{"type":"FeatureCollection","features":features})
    summary={"selected_research_patterns":len(selected),"accepted_targeted_improvements":sum(e["accepted_research_improvement"] for e in experiments),"confirmed_repeated_street_patterns":[r["ref"] for r in selected if r.get("repeated_street_passages_confirmed")],"verified_current_routes":0}
    save(a.out/"summary.json",summary);print("TPC_SELECTION_SUMMARY",json.dumps(summary),flush=True)
if __name__=="__main__":main()
