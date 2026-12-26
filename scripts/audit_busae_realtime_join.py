"""Audit exact Busae stop/route joins against a pinned GTFS release, offline."""
import argparse
import csv
import io
import json
from pathlib import Path
import zipfile


def audit(gtfs, observations):
    with zipfile.ZipFile(gtfs) as z:
        def rows(name):
            return list(csv.DictReader(io.StringIO(z.read(name).decode("utf-8-sig"))))
        routes, trips, stops, times = (rows(n) for n in ("routes.txt", "trips.txt", "stops.txt", "stop_times.txt"))
        frequencies = rows("frequencies.txt")
        info = rows("feed_info.txt")[0]
    route_ids = {r["route_id"] for r in routes}
    stop_ids = {r["stop_id"] for r in stops}
    trip_routes = {r["trip_id"]:r["route_id"] for r in trips}
    # Each source ID can have multiple occurrences in a GTFS loop.
    index = {}
    for r in times:
        if r["trip_id"] in trip_routes:
            key = (trip_routes[r["trip_id"]], r["stop_id"])
            index.setdefault(key, {}).setdefault(r["trip_id"], []).append(int(r["stop_sequence"]))
    result = []
    for obs in observations:
        route = obs["route_id_candidate"]
        summary = obs.get("summary", {})
        query = obs.get("fields", {}).get("stop_id")
        groups = {"requested": [str(query)] if query is not None else [],
                  "synoptic": summary.get("stop_ids", []),
                  "current": summary.get("current_stop_ids", [])}
        for role, ids in groups.items():
            for sid in ids:
                if not str(sid).isdigit():
                    raise ValueError("Invalid source stop ID")
                static = "b" + str(sid)
                matches = index.get((route, static), {})
                result.append({"route_id":route,"role":role,"source_stop_id":str(sid),
                               "route_exists":route in route_ids,"stop_exists":static in stop_ids,
                               "trip_stop_sequences":matches,
                               "ambiguous_occurrence":any(len(v)>1 for v in matches.values())})
    return {"feed_info":info,"routes":len(routes),"trips":len(trips),"stops":len(stops),
            "stop_times":len(times),"frequency_rows":len(frequencies),
            "non_exact_frequency_rows":sum(r.get("exact_times")=="0" for r in frequencies),
            "joins":result}


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--gtfs",type=Path,required=True)
    p.add_argument("--sample",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    result=audit(a.gtfs,json.loads(a.sample.read_text()))
    a.out.write_text(json.dumps(result,indent=2)+"\n")
    print(f"{len(result['joins'])} joins, {sum(bool(r['trip_stop_sequences']) for r in result['joins'])} exact route/stop matches")
