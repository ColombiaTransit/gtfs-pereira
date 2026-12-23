"""Build the GTFS feed for Pereira, Dosquebradas and La Virginia from the tables in data/.

Feeders and city buses run as one loop. All passing times are estimates. See README.md.
"""
import argparse
import calendar
import csv
import io
import json
import zipfile
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import holidays

ROOT = Path(__file__).resolve().parents[1]
MONTHS = 3
AGENCY_URL = {"megabus": "https://megabus.gov.co/"}
AMCO_URL = "https://www.amco.gov.co/"
NOTES = {
    "trunk": "Servicio actual, adaptado después del terremoto del 10 de agosto de 2026. Frecuencias y horas de paso aproximadas.",
    "feeder": "Ruta alimentadora. Frecuencias y horas de paso aproximadas.",
    "cable": "Cable aéreo. Horas de paso aproximadas.",
    "tpc": "Recorrido y frecuencia autorizados por el AMCO. Puede haber desvíos en el centro después del terremoto del 10 de agosto de 2026. Muchos paraderos y todas las horas de paso son aproximados.",
}
DAY_NAMES = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
SERVICES = {"weekday": (1, 1, 1, 1, 1, 0, 0), "saturday": (0, 0, 0, 0, 0, 1, 0), "sunday": (0, 0, 0, 0, 0, 0, 1)}


def read(name):
    with (ROOT / "data" / f"{name}.csv").open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def clock(seconds):
    s = int(seconds)
    return f"{s // 3600:02d}:{s // 60 % 60:02d}:{s % 60:02d}"


def text_color(color):
    if not color:
        return ""
    r, g, b = (int(color[i:i + 2], 16) for i in (0, 2, 4))
    return "000000" if 0.299 * r + 0.587 * g + 0.114 * b > 140 else "FFFFFF"


def end_date(start, months):
    year, month = divmod(start.year * 12 + start.month - 1 + months, 12)
    return date(year, month + 1, min(start.day, calendar.monthrange(year, month + 1)[1])) - timedelta(days=1)


def build(start):
    end = end_date(start, MONTHS)
    code = lambda d: d.strftime("%Y%m%d")
    routes = {r["route_id"]: r for r in read("routes")}
    patterns, service, departures = defaultdict(list), defaultdict(list), defaultdict(list)
    for r in read("patterns"):
        patterns[r["pattern_id"]].append(r)
    for r in read("service"):
        service[r["pattern_id"]].append(r)
    for r in read("departures"):
        departures[r["pattern_id"]].append(r)
    if set(service) | set(departures) != set(patterns) or {p[0]["route_id"] for p in patterns.values()} != set(routes):
        raise ValueError("Every route needs stops and service")

    t = defaultdict(list)
    for a in read("agencies"):
        t["agency"].append(dict(agency_id=a["agency_id"], agency_name=a["name"], agency_url=AGENCY_URL.get(a["agency_id"], AMCO_URL), agency_timezone="America/Bogota", agency_lang="es"))
    for rid, r in routes.items():
        t["routes"].append(dict(route_id=rid, agency_id=r["agency_id"], route_short_name=r["short_name"], route_long_name=r["name"],
                                route_desc=NOTES[r["kind"]], route_type=r["type"], route_color=r["color"], route_text_color=text_color(r["color"])))
    for r in read("stops"):
        t["stops"].append(dict(stop_id=r["stop_id"], stop_name=r["stop_name"], stop_lat=r["lat"], stop_lon=r["lon"]))
    for r in read("shapes"):
        t["shapes"].append(dict(shape_id=r["pattern_id"], shape_pt_lat=r["lat"], shape_pt_lon=r["lon"],
                                shape_pt_sequence=r["sequence"], shape_dist_traveled=r["shape_dist_traveled"]))
    for name, days in SERVICES.items():
        t["calendar"].append(dict(service_id=name, **dict(zip(DAY_NAMES, days)), start_date=code(start), end_date=code(end)))
    for day in sorted(holidays.country_holidays("CO", years=range(start.year, end.year + 1))):
        if start <= day <= end and day.weekday() != 6:
            t["calendar_dates"].append(dict(service_id="saturday" if day.weekday() == 5 else "weekday", date=code(day), exception_type=2))
            t["calendar_dates"].append(dict(service_id="sunday", date=code(day), exception_type=1))

    for pid, stops in patterns.items():
        rid, loop = stops[0]["route_id"], stops[0]["headsign"] != stops[-1]["headsign"]

        def add_trip(trip, day, start=0):
            t["trips"].append(dict(route_id=rid, service_id=day, trip_id=trip, trip_headsign=stops[0]["headsign"],
                                   direction_id=stops[0]["direction_id"], shape_id=pid))
            for i, s in enumerate(stops, 1):
                time = clock(start + int(s["run_seconds"]))
                # On a loop the headsign changes at the far end.
                t["stop_times"].append(dict(trip_id=trip, arrival_time=time, departure_time=time, stop_id=s["stop_id"], stop_sequence=i,
                                            stop_headsign=s["headsign"] if loop else "", shape_dist_traveled=s["shape_dist_traveled"], timepoint=0))

        for day in SERVICES:
            bands = [r for r in service[pid] if r["service_id"] == day]
            if bands:
                add_trip(f"{pid}-{day}", day)
            for r in bands:
                t["frequencies"].append(dict(trip_id=f"{pid}-{day}", start_time=r["start_time"], end_time=r["end_time"],
                                             headway_secs=r["headway_secs"], exact_times=0))
        for r in departures[pid]:
            h, m, _ = map(int, r["departure_time"].split(":"))
            add_trip(f"{pid}-{r['service_id']}-{h:02d}{m:02d}", r["service_id"], h * 3600 + m * 60)
    t["feed_info"].append(dict(feed_publisher_name="ColombiaTransit", feed_publisher_url="https://colombiatransit.co", feed_lang="es",
                               feed_start_date=code(start), feed_end_date=code(end), feed_version=code(start),
                               feed_contact_url="https://github.com/ColombiaTransit/gtfs-pereira/issues"))
    t["attributions"] += [
        dict(attribution_id="megabus", organization_name="Megabús S.A. y Busae (datos usados con permiso)", is_producer="", is_authority=1,
             attribution_url=AGENCY_URL["megabus"]),
        dict(attribution_id="amco", organization_name="Área Metropolitana Centro Occidente (AMCO)", is_producer="", is_authority=1,
             attribution_url=AMCO_URL),
        dict(attribution_id="osm", organization_name="OpenStreetMap contributors (ODbL)", is_producer=1, is_authority="",
             attribution_url="https://www.openstreetmap.org/copyright")]
    return t


def write(tables, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for name, rows in sorted(tables.items()):
            f = io.StringIO(newline="")
            fields = list(dict.fromkeys(k for r in rows for k in r))
            writer = csv.DictWriter(f, fieldnames=fields, restval="", lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
            z.writestr(f"{name}.txt", f.getvalue())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", type=date.fromisoformat, default=datetime.now(ZoneInfo("America/Bogota")).date())
    parser.add_argument("--output", type=Path, default=ROOT / "build/gtfs-pereira.zip")
    args = parser.parse_args()
    tables = build(args.start)
    write(tables, args.output)
    print(json.dumps({k: len(v) for k, v in tables.items()}))


if __name__ == "__main__":
    main()
