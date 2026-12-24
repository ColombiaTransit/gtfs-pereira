"""Check the built feed and print the release notes in Markdown."""
import csv
import io
import json
import sys
import zipfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = "https://github.com/ColombiaTransit/gtfs-pereira"


def main(directory):
    notices = json.loads((directory / "validation/report.json").read_text())["notices"]
    count = lambda level: sum(n.get("totalNotices", 0) for n in notices if n.get("severity") == level)
    if count("ERROR"):
        raise SystemExit("Validator errors; refusing release")
    with zipfile.ZipFile(directory / "gtfs-pereira.zip") as z:
        rows = lambda name: list(csv.DictReader(io.StringIO(z.read(name + ".txt").decode())))
        routes, stops, info, bands, trips = rows("routes"), rows("stops"), rows("feed_info")[0], rows("frequencies"), rows("trips")
        agencies = {a["agency_id"]: a["agency_name"] for a in rows("agency")}
    table = lambda name: list(csv.DictReader((ROOT / f"data/{name}.csv").open(encoding="utf-8", newline="")))
    source = Counter(r["source"] for r in table("stops"))
    kind = {r["route_id"]: r["kind"] for r in table("routes")}
    day = lambda d: f"{d[:4]}-{d[4:6]}-{d[6:]}"

    def cell(rid):
        on = lambda d: [f for f in bands if f["trip_id"] in {t["trip_id"] for t in trips if t["route_id"] == rid and t["service_id"] == d and t["shape_id"] in (rid, rid + "-0")}]
        if not on("weekday"):
            return "fixed times, see below | - | -"
        hours = lambda b: f"{min(f['start_time'] for f in b)[:5]}-{max(f['end_time'] for f in b)[:5]}" if b else "-"
        every = " / ".join(f"{s / 60:g}" for s in sorted({int(f["headway_secs"]) for f in on("weekday")}))
        return f"{hours(on('weekday'))} | {hours(on('sunday'))} | {every}"

    def lines(*kinds):
        return "\n".join(f"| {r['route_short_name'] or '-'} | {r['route_long_name']} | " + (f"{agencies[r['agency_id']]} | " if "tpc" in kinds else "")
                         + f"{cell(r['route_id'])} |" for r in routes if kind[r["route_id"]] in kinds)

    fixed, windows = table("departures"), table("service")
    days = {("weekday",): "weekdays", ("weekday", "saturday"): "weekdays and Saturdays", ("saturday", "sunday"): "weekends and holidays",
            ("weekday", "saturday", "sunday"): "daily", ("weekday", "sunday"): "weekdays, Sundays and holidays", ("saturday",): "Saturdays"}

    def plan(pid):
        groups = {}
        for d in ("weekday", "saturday", "sunday"):
            times = [r["departure_time"][:5] for r in fixed if r["pattern_id"] == pid and r["service_id"] == d]
            times += [f"{r['start_time'][:5]}-{r['end_time'][:5]} every {int(r['headway_secs']) // 60} min" for r in windows if r["pattern_id"] == pid and r["service_id"] == d]
            if times:
                groups.setdefault(", ".join(times), []).append(d)
        return "; ".join(f"{t} ({days[tuple(d)]})" for t, d in groups.items())

    def variant(v):
        pid, out = v["pattern_id"], []
        for end, start, to in (("", v["from"], v["to"]), ("-ida", v["from"], v["to"]), ("-regreso", v["to"], v["from"])):
            if plan(pid + end):
                out.append(f"| {v['route']} | {start} | {to} | {plan(pid + end)} |")
        return "\n".join(out)

    variants = "\n".join(map(variant, [dict(pattern_id="tpc-26A", route="26A", **{"from": "Puente Gaitán", "to": "UTP"})] + table("variants")))
    print(f"""GTFS feed for public transport in Pereira, Dosquebradas and La Virginia: Megabús with its feeders, the Megacable and the city buses (TPC). Unofficial: made by ColombiaTransit, not by Megabús S.A. or the Área Metropolitana Centro Occidente (AMCO).

**Megabús is shown as it runs now, after the earthquake of 10 August 2026: with the changed Ruta 3 and without Ruta 2. The city buses are shown as authorised. All passing times are estimates.**

**Download:** {REPO}/releases/latest/download/gtfs-pereira.zip

Valid from {day(info['feed_start_date'])} to {day(info['feed_end_date'])}. {len(routes)} routes, {len(agencies)} companies, {len(stops)} stops. MobilityData validator: errors 0, warnings {count('WARNING')}.

## From published sources

- **Megabús, feeders and Megacable:** stops and their order come from Busae, the passenger information system of Megabús, read on 23 December 2026. Used with permission.
- **City buses:** streets and headways come from the resolutions of the AMCO. For each route the latest one was used, from 2021 to 2025. The [street list](../blob/main/research/amco_itineraries.csv) names the resolution.
- **Stops of the city buses:** where a feeder stop is in the same street and direction, the city bus uses the same stop. {source['amco']} more stops come from the inventory of the AMCO.

## After the earthquake

- **Ruta 1** runs between Cuba and Dosquebradas.
- **Ruta 3** runs between Cuba and Parque Olaya. *Ruta Centro* connects Parque Olaya with the centre.
- **Ruta 2** is suspended. No date for its return is known, so it is not in the feed.
- **City buses** can have detours in the centre. The AMCO allows these without a published list. They are not in this feed.

## Assumptions

- **Headways of Megabús and the feeders:** estimated from a count of the buses on one day. See below.
- **Hours of Megabús:** 05:00-22:00, and from 05:30 on Sundays and public holidays. These are the normal hours. C24 only runs in the morning and the afternoon.
- **Megacable:** a cabin every minute from 05:00 to 20:00. The feed cannot show that boarding is continuous.
- **Hours of the city buses:** 05:00-22:00. The resolutions give no hours for most routes.
- **Peak of the city buses:** 06:00-08:30 and 16:30-19:30 on weekdays. The resolutions do not say which hours are peak. At weekends and on public holidays the off-peak headway is used.
- **Estimated stops:** {source['estimated']} stops of the city buses are placed near street crossings, where no known stop was found.
- **Travel time:** 16 to 18 km/h in the city, 21 km/h for Ruta 1 and Ruta 3, and up to 36 km/h on main roads outside the city.
- **Variants with fixed times:** where the resolution does not name the days, the trips are shown on weekdays and Saturdays only.
- **Alternating variants:** routes 6, 13, 15, 29, 32 and 42 send every other bus to another end point. Each variant has twice the headway of the resolution.
- **14 to Montelargo:** the resolution says 12:35 a.m. from Los Pinos. This was read as 12:35 in the afternoon. The same was done with 11:06 p.m. from El Retiro (35), which became 11:06 in the morning.
- **Turning point:** every feeder and city bus route is one loop. The bus shows another destination from the far end.

{(ROOT / 'data/headway_note.md').read_text(encoding='utf-8').strip()}

## Known limits

- **Villages that are not on the map:** the trips to *El Gurrio* (35) are shown up to La Estrella and those to *Río Barbas* (35) up to La Palmilla. Trips to *La Suecia* (32) are not included, and those from *San Marino* and *La Bodega* (32) only towards the city, because the resolution gives no other times.
- **Variants that are missing:** 24 to Combia at weekends (no times are given), four school trips in La Virginia (27), 28 to San José at weekends, 20A and a variant of 18 (both wait for a new road), and small differences in the streets of 4, 14 and 17.
- **Routes 7, 7A and 30** are suspended by the resolution of 2021 and are not included.
- **Route 12:** the last trip at 22:00 from UTP is missing. **Route 27** stops short of the last streets in La Virginia, which are not on the map.
- **Routes 30 to 35** exist twice: as a feeder of Megabús and as a city bus. The name of the company shows the difference.
- **Fares** are not included.

## Megabús

The shortest headway is for the busiest hours, the longest for the evening. At weekends the headway of the daytime is used.

| Route | Name | Weekday | Sunday | Every (min) |
|---|---|---|---|---|
{lines("trunk", "cable", "feeder")}

## City buses

Main itinerary of each route.

| Route | Name | Company | Weekday | Sunday | Every (min) |
|---|---|---|---|---|---|
{lines("tpc")}

## Variants of the city buses

| Route | From | To | Departures |
|---|---|---|---|
{variants}

Corrections are welcome as an [issue]({REPO}/issues), in Spanish or English. [PROVENANCE.md]({REPO}/blob/main/data/PROVENANCE.md) describes how the data was made.

Contains data © OpenStreetMap contributors, available under the [ODbL](https://www.openstreetmap.org/copyright).

> **En español:** feed no oficial. Megabús aparece como opera hoy, después del terremoto del 10 de agosto de 2026: con la Ruta 3 adaptada y sin la Ruta 2. Los buses urbanos siguen los recorridos y frecuencias autorizados por el AMCO y pueden tener desvíos en el centro. Los horarios de los buses urbanos, muchos de sus paraderos y todas las horas de paso son aproximados. Datos de Busae usados con permiso.""".replace("](../blob/main/", f"]({REPO}/blob/main/"))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
