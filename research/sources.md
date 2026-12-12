# Initial source register — 2026-12-12

## Nominal Megabús catalogue
https://megabus.gov.co/rutas/ : 43 entries including three trunk services and Megacable; 38 stations and 3.4 km of cable shown. Route numbers can recur in different basins, e.g. feeder 4 Altagracia (Cuba) and feeder 4 Camilo Torres (Dosquebradas); use stable scoped IDs. Catalogue counts are not current operating counts.
https://archivo.megabus.gov.co/index.php/servicios/rutas : older route descriptions, usable for historical alignment comparison.
https://megabus.gov.co/ruta/megacable/ : station sequence Parque Olaya Herrera — Terminal de Transportes — UTP — Las Brisas, reverse in the other direction. Station coordinates and current operating times still needed.
https://mintransporte.gov.co/publicaciones/11642/megabus-pereira/ : older official benchmark: 3 trunk routes, 40 feeder/associated routes, 38 stations, 2 interchanges, 16.15 km segregated corridors; do not reconcile the older count with the current website without a route-level comparison.

## Geometry
https://gis.upit.gov.co/wa_server/rest/services/Transporte/Masivo/MapServer/72 : Estaciones_MEGABUS, point geometry, fields objectid, name, descriptio.
https://gis.upit.gov.co/wa_server/rest/services/Transporte/Masivo/MapServer/73 : RUTAS_PEREIRA, polyline, fields objectid, name, tipo. Both layers advertise GeoJSON query support. Query count and attribute inventory first. Actual feature queries could not be verified using web retrieval. No reuse license independently confirmed. Compare route names, dates, direction and geometry with official current catalogue; do not assume these layers contain all feeder stops or current routes.
https://www.pereira.gov.co/publicaciones/3342/datos-abiertos/ : municipal open-data catalogue lists Megabús stations, including projected future infrastructure. Separate existing from planned stations.

## Operational changes
https://megabus.gov.co/megabus-presento-balance-de-gestion-y-avances-en-la-recuperacion-de-los-sistemas-de-transporte-tras-el-sismo-del-10-de-agosto/ : official report 2026-11-12 describes post-earthquake recovery. Separate nominal catalogue from temporarily effective operations.
https://www.dosquebradas.gov.co/web/dosquebradas/ciudad/sala-de-prensa/noticias/303-vigencia-2026/10011-dosquebradas-recupera-12-rutas-alimentadoras-de-megabus-mientras-avanza-la-evaluacion-para-el-retorno-de-los-articulados : 2026-08-26 reported 12 feeders with 18 buses, operating 05:00–20:00; historical contingency snapshot only.
https://ciudadregion.com/regiones/risaralda/pereira/rutas-megabus-pereira-reactivan-operacion-parcial-terremoto : 2026-12-01 reported partial return of routes 1 and 3 on November 30; route 2 not yet restored at publication. Verify subsequent official announcements before choosing a service calendar.

## Conventional TPC
https://cooperativaurbanospereira.com/ : operator website includes frequency evidence; collect route-specific service descriptions next.
https://www.coopsanfernando.coop/es/quienes-somos-PG9 : operator in AMCO.
https://www.pulzo.com/nacion/transporte-publico-gratis-en-pereira-dosquebradas-para-elecciones-2026-PP5084495A : report of March 2026 special election routes identifies seven participating operators (Cañarte, Urbanos Superbuses, Líneas Pereiranas, Cooperativa Urbanos Pereira, Cooperativa San Fernando, Transperla del Otún, Transportes Servilujo). Not a complete route or operator assignment register; election services are out of baseline scope.
https://publicacionesprocesales.ramajudicial.gov.co/c/document_library/get_file?groupId=6098902&uuid=ce099ffd-4b49-502e-10df-6075251a5b72 : metropolitan gazette with route operating conditions and historical resolutions, indexed only; obtain full acts, verify dates and superseding amendments before encoding.

Next: compare catalogue and GIS inventories; inspect current announcements, station/stop data and geometry. Then recover day types, operating hours and frequencies; seek AMCO legal route register and operator allocation for TPC. No generated GTFS or verified reuse approval at this stage.

## Inventory run #1 and direct geometry follow-up

Run 48994322579 found 43 unique official catalogue URLs. Both UPIT attribute requests timed out. The maintainer supplied exact REST query form URLs for layers 72 and 73 on 12 December 2026. Preserve the full query parameters in scripts/probe_upit_geometry.py and test each layer independently. Also request all attributes and outSR=4326 explicitly; the original query leaves outFields and outSR empty. Retain the native spatial reference and detect multipart paths, invalid points and transfer limits. Do not equate GIS features with operating routes or individual platforms. Direct web access to both supplied URLs failed; runner access remains to be verified.

## Run #2 — recovered geometry and catalogue, 2026-12-12

https://github.com/ColombiaTransit/gtfs-pereira/actions/runs/48995360489 : both exact maintainer-supplied geometry queries and the explicit WGS84 variants succeeded. Layer 73: 39 named singlepart polylines, 3 Troncal and 36 Ruta; layer 72: 40 named station points. Explicit outFields=* variants include unique object IDs. Both layers EPSG:4326, no reported transfer-limit flag. WGS84 response digests are pinned in scripts/match_upit_routes.py. The exact queries without outFields omitted object IDs and type attributes. The 39 feature count is not evidence that 39 distinct services are matched to the 43-entry official catalogue. Compare identities and direction/closure first.

All 43 route detail pages returned explicit Ida/Regreso text under the parser, with no detected downloadable resources or frequency evidence. Inspect those extracted descriptions before treating them as complete itineraries. The Socrata dataset w6sc-6cef has 143 records, 40 existing and 103 projected, no geographic fields or station names, metadata license CC_40_BY_SA. It is not a station coordinate source and its license must not be automatically applied to the separate UPIT GIS data.

Next audit: normalized identity candidates by scoped name and route type, closure and length screening, and station-to-shape proximity only. Use temporary artifacts from run #2 and verify raw digests. No boarding or operating service inferred from proximity.

## Route match run 48995709934

35 unique identity candidates and four damaged accented names (object IDs 12 Montelíbano, 15 Milán, 23 Boquerón and 28 San Joaquín). Apply only explicit ID/raw-name corrections. The resulting 39 candidates remain subject to alignment and boarding review. All 39 shapes have identical first/last coordinates in the reported metric screening (closed circuits); do not duplicate them as reversed shapes. Station proximity yielded 115 pairs within 100 m, not confirmed stops.

The three remaining bus routes have historical government dataset links: https://www.datos.gov.co/d/uij8-aq6d (Primavera Asul), https://www.datos.gov.co/d/ruy3-3k5r (Molivento), https://www.datos.gov.co/d/8qcg-har8 (La Virginia). The official historical route pages identify these services; the dataset descriptions alone do not prove downloadable geometry. Test actual metadata and data endpoints. Megacable is separate. Source lead for historical frequency changes on UTP and La Virginia: https://www.pereira.gov.co/publicaciones/1576/megabus-programa-modificacion-al-plan-de-servicios-de-las-rutas-utp-y-la-virginia/ (2020 announcement: La Virginia 15-minute peak, 30-minute off-peak in both directions; historical, not verified current operation). No new schedule assumptions adopted.
