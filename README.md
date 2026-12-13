# GTFS Pereira

ColombiaTransit research for public transport in Pereira, Dosquebradas and La Virginia (Área Metropolitana Centro Occidente, AMCO), Risaralda, Colombia.

## Scope

1. Megabús trunk buses and feeders (Cuba, Dosquebradas and associated services).
2. Megacable aerial gondola (GTFS route_type 6).
3. Conventional urban/metropolitan collective buses (TPC), with separately verified operator/route allocations.

The official Megabús catalogue lists 43 entries including three trunk services and Megacable. The count is a website inventory, not evidence that every service currently operates. Operations have changed following the August 10, 2026 earthquake. Keep nominal routes and effective service/recovery status separate; do not generate or publish a current passenger timetable from historical geometry alone.

## Initial sources

- Official catalogue: https://megabus.gov.co/rutas/
- Older route descriptions: https://archivo.megabus.gov.co/index.php/servicios/rutas
- UPIT transport GIS: https://gis.upit.gov.co/wa_server/rest/services/Transporte/Masivo/MapServer (Pereira layers 72 stations, 73 routes).
- Conventional services: AMCO route authorizations and operator information.

Timezone America/Bogota. A validated 39-feeder research draft is available as CI artifact. The new nominal full-system workflow adds three troncales and Megacable (43 routes total); current operational service and source redistribution permission remain unverified. Estimated schedules and source geometry are documented, not a public passenger timetable.

Research started 2026-12-12.

## Public TPC GTFS release

- [Pereira TPC release 2026-12-13](https://github.com/ColombiaTransit/gtfs-pereira/releases/tag/tpc-2026-12-13)
- [GTFS ZIP](https://github.com/ColombiaTransit/gtfs-pereira/releases/download/tpc-2026-12-13/gtfs-pereira-tpc.zip)

Community-produced TPC dataset: 41 routes, 42 scheduled shapes, 203 stops, 7 operators, valid 2026-12-13 to 2027-03-12. Zero MobilityData v8.0.1 errors and warnings. The project maintainer authorizes publication; this does not establish that the estimates are actual operator schedules. See [source attribution and limitations](research/tpc-release-2026-12-13.md). Megabús and Megacable are separate from this release.
