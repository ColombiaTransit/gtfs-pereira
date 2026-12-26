# Pereira GTFS-RT research conclusion — 26 Dec 2026

This completes the city-level discovery and proof-of-concept phase following
[PR 44](https://github.com/ColombiaTransit/gtfs-pereira/pull/44).
Production deployment is **not** authorized or performed; static data use
permission documented in the repository does not establish realtime
redistribution or continuous API polling rights.

## 1. Confirmed APK definitions and semantics

Re-extracted maintainer-supplied Busae Pasajeros Pereira APK from the user's
Library. SHA256 matches earlier analysis:
`d3d8b5b096756479a586b857a0e01749b7723d45255a76f351ae8b9fd4a72cff`.
Package `com.busae.pasajero.pereira`, version 3.3.0, single classes.dex
(5,903 classes). Only transport-related method annotations and relevant
bytecode were inspected; no credentials, payment/account endpoints or APK
committed.

Base `https://pereira.busae.com/service_v5/`, company 4257.
DEX retrofit annotations directly confirm form POST:

| Method | Path | Fields |
|---|---|---|
| busesEnRuta | line/synoptic-service | line_id, journey_id |
| detallesDeBuses | buses/get-bus-details | bus_ids, lang |
| proximoBus | stops/next-bus | journey_id, stop_id, date_time, lang |
| noticias | telephone/feed | company_id, page |

The app calls noticias with page 1 initially. The news payload is RSS, not
JSON. `BusDto.getPosicion()` returns null for missing coordinates or (0,0).
`BusDto.esViejo(now, minutes)` subtracts logTime from epoch seconds and
compares with minutes*60. Caller `Ly2/f.a` uses currentTimeMillis()/1000
and 10 minutes; our prototype deliberately uses a stricter 90-second
freshness gate. `BusDto.secuenciaEn()` looks up current stop ID in a
source stop-to-sequence map. Client code includes position/stop-distance
logic; server arrival predictions were not demonstrated. Do not equate
synthetic or client-derived estimates to verified TripUpdates.

Previously protected passenger-arrivals/next (401) not retried. No
authentication bypass. Single-vehicle bus details queried only with an ID
explicitly returned in a prior public synoptic response, never enumerated.

## 2. Source catalogue and current static identities

Pinned static GTFS release [v2026.12.24-3](https://github.com/ColombiaTransit/gtfs-pereira/releases/tag/v2026.12.24-3),
SHA256 `9c83dc56565785decf20c28b110fb979939474287c834806cb30e00d19526bf7`.
97 routes, of which 50 Megabús/Megacable and 47 TPC. 716 trips,
2,107 stops, 578 non-exact frequency blocks.

One current catalogue request (known Cuba interchange coordinates,
line/get-nearby-lines with empty company_id) returned 55 source lines.
52 are mapped at the route-family candidate level to all 50 static
Megabús/Megacable routes (46 feeders, 3 trunks/shuttles, 1 cable); two
pairs are nominal/contingency variants in the same family. Three excluded:
7966 R2 (absent from current static service), 7977 generic contingency
(unresolved), 7989 field test. All 55 accounted for. A repeated route
number (e.g. RT4) is not sufficient; map the name and source line ID.
This is NOT a complete journey/trip/stop occurrence crosswalk.

| Busae line | Source journeys | GTFS route candidate |
|---|---|---|
| 7967 R1 nominal | 9762, 9763 | mb-r1 |
| 7994 R1 contingency | 9857, 9858 | mb-r1 |
| 7965 R3 nominal | 9758 | mb-r3 |
| 7995 R3 contingency | 9859, 9860 | mb-r3 |
| 7996 Ruta Centro | 9861 | mb-centro |
| 7964 Megacable | 9756, 9757 | megacable |
| 7966 R2 nominal | 9760, 9761 | not in current GTFS |

Actual ordered exact stop ID matches against Saturday GTFS templates:

| Journey | Best template | Ordered exact source matches |
|---|---|---|
| 9762 R1 nominal | mb-r1-0-saturday | 20/21 |
| 9857 R1 contingency | mb-r1-0-saturday | 18/19 |
| 9859 R3 contingency | mb-r3-0-saturday | 12/13 |
| 9861 Centro | mb-centro-saturday | 14/14 |
| 9756/9757 Megacable | respective directions | 1/4 exact IDs each |

Megacable source reverse sequence and names were verified from actual
source and current GTFS:

| Source ID | Station | Current GTFS station ID |
|---|---|---|
| 18261 | Parque Olaya cable station | cable-olaya |
| 18260 | Terminal | cable-terminal |
| 18259 | UTP | cable-utp |
| 18258 | Las Brisas | b18258 |

These are station-name/order matches, not a proof of identical boarding
platforms. Source 18262 (Cuba) vs b19865 and 18291 (missing R1 contingency
stop) require specific review; do not silently alias platform IDs.
Earlier feeder sample found 7/8 exact route/stop joins and five repeated
stop occurrences. Preserve source-specific sequence and actual trip
start time when implementing future trip instance matching.

## 3. Bounded live measurements (Saturday 26 Dec, COT)

Trunk/cable run: 22 requests, 21 HTTP 200, one Centro next-bus timeout.
Seven timing calls returned 12 source journeys; bus schedules type 3
and empty, Megacable type 1 one row each direction. Synoptic results:
R1 contingency 0/0, R3 contingency 0/1, Centro 6, Megacable 0/0.
Further nominal samples: R1 1/0, R3 0. No assertion that an empty
response proves no service. R2 not live-sampled (not in current static).
Contingency lines may report limited/overlapping coverage; do not sum
all snapshots as unique fleet totals.

Megacable timing payload returned 05:00–22:30, each=5, all seven
weekday flags, in both directions. Unit/meaning of each and differences
from published day-specific operating windows need review; no cabin
headway or static change inferred.

In two Centro synoptic rounds 5/5 vehicle IDs matched, none changed
reported stop during this short comparison. A detail call yielded actual
regional GPS coordinates; two extra detail calls for one explicitly
observed vehicle had API log timestamps 32s and 56s old, same payload
and coordinate, not future. This validates the time unit and one
fresh position, not fleet-wide update rate.

### Local GTFS-RT VehiclePositions proof of concept

Final six bounded requests: three synoptic and three single-vehicle
details, three routes. All three details matched requested vehicle ID.

| Route | Age at immediate validation | Minimum distance to published route shape |
|---|---:|---:|
| Ruta Centro (mb-centro) | 28 s | 5.2 m |
| R1 (mb-r1) | 8 s | 4.6 m |
| C4 Altagracia (mb-c4) | 21 s | 2.7 m |

All positions passed regional-coordinate, timestamp (not future,
<=90 seconds old), exact known route candidate and <=200 m nominal
shape-distance checks at both initial and final build. Real GPS values
were used only transiently in memory. Local GTFS-RT 2.0 FULL_DATASET
protobuf: **3 entities, 277 bytes**, parsed back successfully.
Session-only salted pseudonym IDs, original GPS log timestamp, partial
TripDescriptor route_id only; no invented trip_id/start_time/current
status or stop sequence. No raw vehicle identifiers/coordinates or
binary published or retained in repository. Real production would
require stable authorized vehicle IDs, trip-instance resolution, source
freshness/coverage monitoring, continuous authorized ingestion and
consumer validation. Position-distance threshold is a screening against
all static shapes for route, not proof of actual journey.

## 4. RSS ServiceAlerts source

`telephone/feed` page 1 responded HTTP 200
`application/rss+xml; charset=utf-8`, 1,032 bytes, SHA256
`a7dac99acdf4f6c13913bac71af80b8be2b998b19de0ad329a39538ffcbde7d1`.
Three bounded reads (JSON failure, format identification, XML parsing)
of same endpoint. Four items with fields title, description, pubDate
and status. No explicit route ID, end/impact date or stable GUID in
item fields. Latest operational headline: Cuba interchange habilitated
25 Nov 2026, 16:07:50 UTC. Three test notices dated 23 Nov, 12 Nov and
30 Sep. Exclude these from rider alerts, exclude stale reopening notice
without confirmed applicable impact/expiry. No eligible current alert
in reviewed sample; not proof normal service. Earlier operator WordPress
news also stale (latest returned 12 Nov).

Do not treat RSS publication date as disruption start/end by default.
RSS is a confirmed public app news source, not a native GTFS-RT feed.
Production needs source revisions, scope/impact confirmation, expiry,
test filtering and status verification.

## 5. Conclusion

| Type | Research outcome | Deployment blocker |
|---|---|---|
| VehiclePositions | working in-memory protobuf, real valid GPS on 3 routes | authorization, coverage/freshness, stable ID strategy |
| TripUpdates | not demonstrated; server arrival times missing, non-exact frequency templates | ETA semantics, actual run start, sequence/instance mapping; protected arrival endpoint remains excluded |
| ServiceAlerts | confirmed app RSS, historical/noisy only | current reviewed operational notices and permission |
| Megacable | route/journey/station mapping documented; no observed cabin position | source coverage and timing semantics |
| TPC | 47 static routes; no established source in this app | other operator sources |
| Native GTFS-RT | not found | ask operator for official feed/export |

City discovery is complete to the extent supported by public evidence.
No static schedule, route, or GTFS release changed. No scheduled
polling/production feed. For GTFS-RT reference and recommendations:
https://gtfs.org/documentation/realtime/reference/
https://gtfs.org/documentation/realtime/realtime-best-practices/
Local tests with protobuf bindings: 12 passed (5 prior + 7 new).

## Reproducibility

Evidence and JSON aggregates are in `research/realtime-final-2026-12-26/`.
Offline, no network:
```sh
python scripts/audit_busae_catalogue.py \
  --catalogue research/realtime-final-2026-12-26/catalogue.json \
  --sample research/realtime-final-2026-12-26/all-patterns-for-audit.json \
  --gtfs build/gtfs-pereira.zip --out /tmp/pereira-catalogue-audit.json
python -m pip install gtfs-realtime-bindings==3.0.0
python -m unittest discover -s tests -p 'test_busae*.py' -v
```
Bounded probe scripts available for separately authorized repeat research;
write outputs to an external scratch directory instead of overwriting
committed evidence. No automated schedule is configured.
