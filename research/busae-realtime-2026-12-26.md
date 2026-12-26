# Pereira: GTFS-Realtime source assessment — 26 Dec 2026

## Sources and scope

Existing research was recovered from the repository's [December history](https://github.com/ColombiaTransit/gtfs-pereira/tree/b6b6954):
- [APK analysis](https://github.com/ColombiaTransit/gtfs-pereira/blob/b6b6954/research/busae-apk-analysis.md)
- [Service API follow-up](https://github.com/ColombiaTransit/gtfs-pereira/blob/b6b6954/research/busae-service-api-followup.md)
- [Previous identity contract](https://github.com/ColombiaTransit/gtfs-pereira/blob/b6b6954/research/gtfs-realtime-identity-contract.md)

The supplied APK was previously analyzed: package `com.busae.pasajero.pereira`, version 3.3.0, SHA256 `d3d8b5b096756479a586b857a0e01749b7723d45255a76f351ae8b9fd4a72cff`. The same APK filename is still present in the user's Library; it was not re-extracted in this round. The public [Google Play listing](https://play.google.com/store/apps/details?id=com.busae.pasajero.pereira) confirms route planning and operator notifications of changes/contingencies. The newer app is distinct from the generic Busae Passenger app. [Busae privacy policy](https://www.busae.com/busae-privacy-policy) identifies Megabús as the operator for Pereira. Busae [describes its project](https://es.linkedin.com/posts/busae_tecnolog%C3%ADa-busae-en-pereira-colombia-activity-7539653212862177280-NOlH) as including real-time fleet GPS, passenger information and the cable car, but this does not establish that the public passenger API exposes valid GPS.

Static data permission is documented in the current repository. Realtime redistribution permission has not been established. Only pre-confirmed public read-only transport endpoints were queried, without credentials, no account/payment requests or access bypass. The protected `passenger-arrivals/next` endpoint returned 401 in the earlier study and was not retested. No plates, vehicle IDs, coordinates or raw payloads are committed; the sample contains counts, transport stop IDs and payload hashes only.

## APK-confirmed endpoints

Base: `https://pereira.busae.com/service_v5/`, company ID 4257.

| Form POST endpoint | Fields | Evidence |
|---|---|---|
| line/synoptic-service | line_id, journey_id | HTTP 200; bus_id and stop_id |
| stops/next-bus | journey_id, stop_id, date_time, lang | HTTP 200; vehicle metadata fields; no proven ETA |
| line/get-line-timing | line_id, device_date, lang | Earlier probe: schedule type 3, empty schedule arrays |
| passenger-arrivals/next | stop_ids[] | Earlier HTTP 401; excluded |
| stops/stops-journey | line_id, journey_id | Previously used for static pattern data |

The sample was collected on Saturday 26 Dec 2026 at 16:21–16:22 COT (UTC-5). Three previously confirmed line/journey/stop triples from the historical feeder research; at most six requests, serial, at least two seconds pacing, no future dates. C4 was also used for one initial connectivity/synoptic check and two follow-up field inspections. No persistent polling.

| Route | line_id | journey_id | queried stop_id | synoptic bus count | synoptic source stop | next-bus count | current stop_id |
|---|---:|---:|---:|---:|---:|---:|---:|
| C4 Altagracia | 5628 | 9261 | 18432 | 1 | 18444 | 1 | 19865 |
| D7 Calle 52 | 5667 | 9300 | 18343 | 1 | 18352 | 1 | 19007 |
| C24 Puerto Caldas | 5648 | 9831 | 19360 | 2 | 19787 | 0 | — |

Six HTTP 200 responses. Four synoptic vehicle entries after within-response deduplication (not proven unique across routes); C24's two entries reported the same stop. Empty next-bus does not prove suspended service. Next-bus exposed coordinate and log_time fields for C4 and D7, but no eta_minutes/eta_seconds or usable arrival time was observed. Do not equate any source row with a physical moving bus without timestamp and semantics validation.

Extra C4 inspection at 16:22:44 returned exactly the same payload SHA256 as 16:21:40. Field types showed latitude/longitude/log_time as integers; coordinates were not regional decimal degrees. At 16:23:29 C4 returned a different payload and both coordinates were exactly zero (no regional coordinate scaling from 1, 1e5, 1e6 or 1e7). The log_time interpreted as Unix seconds would be 14,551 seconds in the future; timestamp semantics/clock offset unverified. These are not verified GPS positions or reliable observation timestamps. No exact location can be inferred from them. D7 presence of coordinate fields is not equivalent to valid coordinates.

## Current static GTFS join

Release [v2026.12.24-3](https://github.com/ColombiaTransit/gtfs-pereira/releases/tag/v2026.12.24-3), SHA256 `9c83dc56565785decf20c28b110fb979939474287c834806cb30e00d19526bf7`, valid 2026-12-24 through 2027-03-23. 97 routes (50 Megabús/Megacable, 47 TPC), 716 trip templates/records, 2,107 stops, 56,040 stop_times, 578 frequency rows, all exact_times=0.

The old identity contract is historical, not the current release: actual route IDs are `mb-c4`, `mb-d7`, `mb-c24`; stop IDs use `b<source ID>`; trip IDs use e.g. `mb-c4-saturday`. Feeders use a joined loop, not separate source journey directions. Some stops were merged or moved in static preparation; source ID aliases must be explicitly reviewed and preserved.

Eight route/stop checks (three requested, three synoptic, two current) yielded seven exact route/stop joins (87.5%). Five of the seven matched stop IDs have multiple stop_sequence occurrences per static trip. The Saturday examples:

| Route | Role | Source stop | GTFS stop_sequence |
|---|---|---:|---|
| C4 | requested | 18432 | 2 |
| C4 | synoptic | 18444 | 14 |
| C4 | current | 19865 | 1, 44 |
| D7 | requested | 18343 | 11, 15 |
| D7 | synoptic | 18352 | 2, 24 |
| D7 | current | 19007 | not found in current stops.txt |
| C24 | requested | 19360 | 2, 40 |
| C24 | synoptic | 19787 | 1, 41 |

An exact numeric stop join is not proof of actual position. Stop 19007 may have been merged, omitted, or superseded; no alias guessed. Need source-journey and occurrence crosswalk, validate source sequence semantics and capture actual run start time before any frequency instance matching.

## ServiceAlerts

The operator web page [routes and schedules](https://megabus.gov.co/rutas/) publishes static route information. The public WordPress endpoint `https://megabus.gov.co/wp-json/wp/v2/posts?per_page=5&_fields=id,date,link,title` returned HTTP 200 on 26 Dec, with three notices (latest 12 Nov 2026), including [earthquake recovery status](https://megabus.gov.co/megabus-presento-balance-de-gestion-y-avances-en-la-recuperacion-de-los-sistemas-de-transporte-tras-el-sismo-del-10-de-agosto/) and [Megacable maintenance](https://megabus.gov.co/megacable-avanza-en-el-mantenimiento-de-sus-balancines-para-garantizar-la-seguridad-de-los-usuarios/). News alone is not a verified live service-status source. The app advertises operator notifications; the notification transport/API is not yet identified in this round.

## Assessment

- **VehiclePositions**: source vehicle/stop associations confirmed in all three synoptic calls; no validated GPS or timestamp. Do not represent a stop as actual vehicle coordinates. Explore stop-only tracking and valid position/timestamp fields first.
- **TripUpdates**: endpoint exists and returned vehicle objects for two stops, but no ETA or actual trip start was established. No GTFS-RT trip updates from this sample. Earlier timing arrays empty; protected arrival endpoint remains out of scope.
- **ServiceAlerts**: official news and app notifications are candidates; no live alert payload or verified freshness yet.
- **Megacable and troncales**: vendor covers these systems, but their public live endpoints were not sampled. TPC is not established as part of this source.
- **Native GTFS-RT endpoint**: not identified. No production publication or automated monitoring performed.

## Reproducibility

```sh
python scripts/probe_busae_realtime.py --out /tmp/pereira-realtime.json
python scripts/audit_busae_realtime_join.py --gtfs build/gtfs-pereira.zip \
  --sample research/busae-realtime-sample-2026-12-26.json \
  --out /tmp/pereira-realtime-join.json
python -m unittest discover -s tests -p test_busae_realtime_research.py -v
```

Local test run: 5 passed. Sample and audit JSON are included. Additional C4 field/coordinate checks record only keys/types/validity; no raw identifying values. Next: verify current Busae journey mapping from permitted static data, recover missing alias IDs, compare same-vehicle stop transitions and timestamp semantics with a bounded study, inspect the app notification implementation, and test explicitly confirmed trunk/cable journey IDs. Obtain authorization for ongoing data collection/redistribution before production.
