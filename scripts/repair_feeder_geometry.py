"""Two bounded, auditable geometry refinements on the pinned candidate evidence.

No new roads, no stop coordinate or source sequence changes, no live API.
"""
import argparse,copy,hashlib,json,math
from pathlib import Path
from review_busae_directions import ordered,source_segments
from collect_busae_feeders import xy
from select_feeder_candidates import corridor_coverage

# Calle 45 approach and existing directed OSM road segments, from the pinned
# local-road capture. The first and last coordinate are exact old shape vertices.
HOTEL_PATCH=[
    (-75.6694389,4.8377522),(-75.6690133,4.8381189),(-75.6684204,4.8374718),
    (-75.668621,4.8372973),(-75.6686748,4.8372486),(-75.6687894,4.8371487),
    (-75.6688355,4.8371102),(-75.6691986,4.8367454),(-75.6692072,4.8367164),
    (-75.6692079,4.8366897),(-75.669194,4.8366597),(-75.6690994,4.8365401),
    (-75.6675042,4.8354794),
]
HOTEL_WAYS=[75264950,185329302,685758043,685758043,685758043,685758043,548906573,548906573,548906573,548906573,413694386,413694386]
LOCAL_SHA="377c974412dfc564da53a610cd6feb6475ee985709a516d2f8b263c723194199"

def length(path):return source_segments(path)[1]

def remove_exact_loop(path,i,j):
    if not 0<i<j<len(path)-1 or path[i]!=path[j]:
        raise ValueError("Not an exact closed interior loop")
    return path[:i+1]+path[j+1:]

def verify_edges(ways,patch,ids):
    for a,b,wid in zip(patch,patch[1:],ids):
        w=ways[wid];tags=w.get("tags",{})
        access=tags.get("bus",tags.get("psv",tags.get("motor_vehicle",tags.get("vehicle",tags.get("access","yes")))))
        if access in ("no","private","customers","destination"):raise ValueError("Restricted way")
        if tags.get("highway") in ("footway","steps","path","cycleway","pedestrian"):raise ValueError("Non-road way")
        p=[(v["lon"],v["lat"]) for v in w["geometry"]]
        one=tags.get("oneway","yes" if tags.get("junction")=="roundabout" else "no")
        forward=(a,b) in list(zip(p,p[1:])) and one!="-1"
        backward=(b,a) in list(zip(p,p[1:])) and one not in ("yes","1","true")
        if not (forward or backward):raise ValueError(f"Unverified directed edge {wid}")

def diagnostics(path,stops,jid):
    hits,failed=ordered(path,stops,100 if jid==9307 else 50)
    if hits is None:raise ValueError(f"Stop projection failed {jid} {failed}")
    return {"length_m":round(length(path),2),"max_offset_m":round(max(h[0] for h in hits),2),"stop_offsets_m":[{"stop_id":int(s["stop_id"]),"sequence":int(s["sequance"]),"offset_m":round(h[0],2)} for s,h in zip(stops,hits)],"max_interstop_chainage_m":round(max(b[1]-a[1] for a,b in zip(hits,hits[1:])),2)}

def main():
    parser=argparse.ArgumentParser()
    for arg in ("busae","evidence","local_roads","out"):parser.add_argument("--"+arg.replace("_","-"),type=Path,required=True)
    a=parser.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    def read(p):return json.loads(p.read_text())
    def save(n,obj):(a.out/n).write_text(json.dumps(obj,ensure_ascii=False,indent=2))
    collection=read(a.evidence/"geometry-candidates.geojson")
    features={f["properties"]["journey_id"]:f for f in collection["features"]}
    patterns=read(a.evidence/"pattern-evidence.json")
    by_jid={r["journey_id"]:r for r in patterns}
    service=read(a.evidence/"service-evidence.json")
    by_lid={r["line_id"]:r for r in service}
    raw=a.local_roads.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=LOCAL_SHA:raise ValueError("Local-road source checksum mismatch")
    ways={w["id"]:w for w in json.loads(raw)["elements"] if w["type"]=="way"}
    changes=[]
    for jid in (9837,9307):
        row=by_jid[jid];lid=row["line_id"];f=features[jid]
        stops=read(a.busae/f"{lid}-{jid}-stops.json")["data"]
        stops=[stops[i-1] for i in row["candidate_stop_order"]]
        old=f["geometry"]["coordinates"]
        before=diagnostics(old,stops,jid)
        if jid==9837:
            # Remove exact closed duplicated corridor, not all self intersections.
            i,j=64,180
            new=remove_exact_loop(old,i,j)
            overlap=corridor_coverage(old[i:j+1],new)
            if overlap<.95 or length(old)-length(new)<9000:raise ValueError("UTP duplicate corridor evidence changed")
            evidence={"removed_vertex_interval":[i,j],"removed_length_m":round(length(old)-length(new),2),"removed_corridor_covered_by_retained_shape":round(overlap,4),"method":"exact_closed_redundant_loop_removal"}
            status="duplicate_corridor_removed_review_candidate"
        else:
            verify_edges(ways,HOTEL_PATCH,HOTEL_WAYS)
            i,j=78,89
            if tuple(old[i])!=HOTEL_PATCH[0] or tuple(old[j])!=HOTEL_PATCH[-1]:raise ValueError("D14 source anchors changed")
            new=old[:i]+[list(p) for p in HOTEL_PATCH]+old[j+1:]
            evidence={"replaced_vertex_interval":[i,j],"osm_way_ids":list(dict.fromkeys(HOTEL_WAYS)),"source_description":"official return via Calle 45 then Avenida Simón Bolívar","method":"local_existing_directed_road_candidate","limitations":"No turn-restriction/vehicle clearance verification; not confirmed operational routing."}
            status="calle45_local_candidate_los_reyes_unresolved"
        after=diagnostics(new,stops,jid)
        if jid==9307:
            prev={s["stop_id"]:s["offset_m"] for s in before["stop_offsets_m"]}
            curr={s["stop_id"]:s["offset_m"] for s in after["stop_offsets_m"]}
            if curr[19164]>5 or any(curr[k]>prev[k]+1 for k in prev if k!=19164):
                raise ValueError("Local D14 candidate worsens another stop")
        if jid==9837 and after["max_offset_m"]>before["max_offset_m"]+.1:raise ValueError("UTP stop fit worsened")
        f["geometry"]["coordinates"]=new
        f["properties"]["status"]=status
        f["properties"]["source"]+=(" + duplicate corridor review" if jid==9837 else " + pinned OSM Calle 45 local ways")
        row["candidate_length_m"]=after["length_m"]
        by_lid[lid]["candidate_pair_km"]=round(sum(length(v["geometry"]["coordinates"]) for j,v in features.items() if by_jid[j]["line_id"]==lid)/1000,3)
        changes.append({"journey_id":jid,"line_id":lid,"before":before,"after":after,**evidence})
    save("geometry-candidates.geojson",collection)
    save("pattern-evidence.json",patterns)
    save("service-evidence.json",service)
    save("geometry-repairs.json",changes)
    print("GEOMETRY_REPAIR_SUMMARY",json.dumps([{"journey_id":x["journey_id"],"before_m":x["before"]["length_m"],"after_m":x["after"]["length_m"],"before_offset_m":x["before"]["max_offset_m"],"after_offset_m":x["after"]["max_offset_m"],"method":x["method"]} for x in changes]),flush=True)
if __name__=="__main__":main()
