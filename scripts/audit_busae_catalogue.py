"""Offline Busae route-family and ordered stop audit against current GTFS."""
import argparse
import csv
import io
import json
from pathlib import Path
import zipfile

# Reviewed by current catalogue line names, previous December source mapping
# and published static route names. These are route-family candidates, NOT
# source journey => GTFS trip instance assignments.
FEEDERS = {
    **{5628+i:f"mb-c{4+i}" for i in range(15)},
    **{5644+i:f"mb-c{20+i}" for i in range(9)},
    **{5664+i:f"mb-d{4+i}" for i in range(13)},
    7986:"mb-c19",7984:"mb-d17",5654:"mb-30",7983:"mb-31",
    5659:"mb-32",5660:"mb-33",5661:"mb-34",5662:"mb-35",7982:"mb-llano-grande",
}
TRUNKS = {7967:"mb-r1",7994:"mb-r1",7965:"mb-r3",7995:"mb-r3",
          7996:"mb-centro",7964:"megacable"}
EXCLUDED = {7966:"R2 absent from current post-earthquake GTFS",
            7977:"generic contingency; no verified identity",
            7989:"field test line"}
MAPPING = {**FEEDERS, **TRUNKS}


def lcs(a, b):
    memo = [0] * (len(b)+1)
    for x in a:
        prev = 0
        for j,y in enumerate(b,1):
            old = memo[j]
            memo[j] = prev + 1 if x==y else max(memo[j],memo[j-1])
            prev = old
    return memo[-1]


def audit(catalogue, samples, path):
    with zipfile.ZipFile(path) as z:
        def rows(n):
            return list(csv.DictReader(io.StringIO(z.read(n).decode("utf-8-sig"))))
        routes, trips, stops, times = [rows(n) for n in ("routes.txt","trips.txt","stops.txt","stop_times.txt")]
    route_map={r["route_id"]:r for r in routes if r["agency_id"]=="megabus"}
    stop_ids={r["stop_id"] for r in stops}
    output=[]
    seen=set()
    for line in catalogue["lines"]:
        lid=int(line["id"])
        if lid in seen: raise ValueError("duplicate source line")
        seen.add(lid)
        rid=MAPPING.get(lid)
        output.append({**line,"route_id_candidate":rid,"static_route_exists":rid in route_map,
                       "status":("route_family_candidate" if rid else EXCLUDED.get(lid,"unreviewed")),
                       "source_service_variant":("contingency" if lid in (7994,7995,7996)
                              else "nominal" if lid in (7967,7965,7966) else None)})
    if seen != set(MAPPING)|set(EXCLUDED):raise ValueError("catalogue changed; review mapping")
    if set(MAPPING.values())!=set(route_map):raise ValueError("static route coverage changed")
    by_trip={}
    for t in times: by_trip.setdefault(t["trip_id"],[]).append((int(t["stop_sequence"]),t["stop_id"]))
    patterns=[]
    for r in samples:
        if not r.get("stops"):continue
        lid=r["fields"]["line_id"];rid=MAPPING[lid]
        src=["b"+str(s["stop_id"]) for s in r["stops"]]
        candidates=[]
        for t in trips:
            if t["route_id"]!=rid or t["service_id"]!="saturday":continue
            target=[s for _,s in sorted(by_trip[t["trip_id"]])]
            candidates.append({"trip_template":t["trip_id"],"source_count":len(src),
                               "ordered_exact_matches":lcs(src,target),
                               "missing_source_ids_in_static":sorted(set(src)-stop_ids),
                               "source_ids_absent_from_trip":sorted(set(src)-set(target))})
        patterns.append({"line_id":lid,"journey_id":r["fields"]["journey_id"],"route_id_candidate":rid,"patterns":candidates})
    return {"source_lines":len(seen),"mapped_source_lines":sum(bool(r["route_id_candidate"]) for r in output),
            "distinct_static_routes":len(set(MAPPING.values())),"lines":output,"sampled_ordered_joins":patterns}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--catalogue",type=Path,required=True)
    p.add_argument("--sample",type=Path,required=True)
    p.add_argument("--gtfs",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    result=audit(json.loads(a.catalogue.read_text()),json.loads(a.sample.read_text()),a.gtfs)
    a.out.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n")
    print(result["source_lines"],result["mapped_source_lines"],result["distinct_static_routes"])
