# Follow-up evidence — 2026-12-12

Scope: research only. Preserve existing UPIT geometries. Do not reconstruct missing bus shapes, invent schedules or publish GTFS.

## Megacable
- Official sequence in both directions: Parque Olaya Herrera — Terminal de Transportes — Universidad Tecnológica de Pereira — Las Brisas. https://megabus.gov.co/ruta/megacable/
- POMA manufacturer reports almost 3400 m: https://www.poma.net/en/work/megacable-pereira/
- Municipality reports four stations, 21 towers and 50 gondolas in 2022: https://www.pereira.gov.co/publicaciones/5675/megacable-el-sistema-de-transporte-que-transformo-a-pereira-este-30-de-agosto-cumple-un-ano-de-operacion/
- OSM way 909873373 is verified Olaya Herrera, aerialway=station (version 5). https://www.openstreetmap.org/way/909873373 . Direct web Overpass request failed; workflow requests aerialway nodes, ways and relations with geometry in bounded area; raw response is evidence only. Attribute OSM contributors and review ODbL implications before redistribution.
- Normal schedule reported March 24 2023: weekdays 05:00–22:30, Sat 05:00–21:00, Sun/holiday 06:00–20:00. https://caracol.com.co/2023/03/24/sistema-de-megacable-en-pereira-amplia-su-horario-de-servicio/
- Aug 24 2026 reopening initially 05:00–20:00 (day types unspecified): https://caracol.com.co/2026/08/23/megacable-de-pereira-reanuda-su-operacion-tras-superar-revisiones-de-seguridad-por-el-terremoto/
- Reopening with 34 cabins and 3.5 m/s, 16 cabins in maintenance: https://www.pereira.gov.co/publicaciones/11296/megacable-retomo-su-operacion-tras-14-dias-de-suspension-por-el-terremoto/
- October 30 operator maintenance update identifies usual 05:00 start and work through December 21, but no current closing time: https://megabus.gov.co/megacable-avanza-en-el-mantenimiento-de-sus-balancines-para-garantizar-la-seguridad-de-los-usuarios/
- Do not derive cabin interval from fleet size alone; current headway and day-specific schedule remain open.

## Missing route shapes
- AmeriGEOSS catalogue mirrors metadata, not necessarily actual datasets. The Primavera Asul and La Virginia catalogue entries expose KML, KMZ and Shapefile export links pointing to original datos.gov.co geospatial endpoint. Both dataset pages say no license provided; metadata dates 2018. Direct web requests did not retrieve bytes. Probe those exact export endpoint formats independently of metadata/SODA; Molivento also included as a candidate.
  https://data.amerigeoss.org/dataset/ruta-13-primavera-asul-intercambiador-dosquebradas-sistema-megabus
  https://data.amerigeoss.org/dataset/ruta-17-molivento-camara-de-comercio-dosquebradas-sistema-megabus
  https://data.amerigeoss.org/dataset/ruta-28-la-virginia-intercambiador-cuba-sistema-megabus
- Official Dosquebradas POT, printed pp.44–45, visually checked: historical map of Ruta 13 Primavera Asul, published length 3.79 km, plus other feeder maps and overview. Source attributed to Megabús 2018. Historical map, not current GIS coordinates. https://dosquebradas.gov.co/web/index.php/dosquebradas/ciudad/plan-de-ordenamiento-territorial/documentos-descargables?catid=249&id=1310&m=0&task=download.send#page=44
- Do not trace or route through a routing engine in this round.

## Bus operating windows
Official FAQ (undated text; crawled Dec 2026; nominal not proven post-earthquake): https://megabus.gov.co/atencion-al-ciudadano/preguntas-frecuentes/
- General Mon–Sat 05:00–22:00; Sun/holiday 05:30–22:00.
- Troncales 1/2/3 first departures 05:00 in both directions per FAQ; tension with general Sunday start unresolved.
- R24 Puerto Caldas Mon–Sat 05:10–09:04 and 15:05–19:35; Sun/holiday 05:40–09:34 and 15:05–19:35. No headway stated.
- 25 Cuba and 14 Dosquebradas feeder routes, consistent with catalogue.
- June 25 2020 pandemic service-plan article contains weekday/Sat peak headways and first departure times for 12 named feeders plus Boquerón special windows; historical only. https://www.pereiravirtual.com/en/noticias/2026-megabus-ajusta-programacion-de-rutas-alimentadoras
- October 7 2026 council report mentions 85 system routes pre-earthquake, scope differs from 43 catalogue entries; resolve associated-route definitions before reconciling. https://concejopereira.gov.co/es/ieventos/ver/3021/megabus_presento_su_informe_de_gestion_ante_el_concejo_de_pereira_el_terremoto_redujo_la_demanda_del_sistema/

## Operators
Official operator environmental portal identifies seven TPC operators in the 2018 Cuba feeder agreement and identifies concessions 02/2004 Dosquebradas and 027/2018 Cuba. It links the agreement and operator documents. https://sites.google.com/megabus.gov.co/siamegabus/operadores-tpc
Use as documentary lead, not evidence of route-specific assignments or current concession status. 

Next: review Overpass and export artifacts, investigate historical maps and official service plans, identify public reusable KMZ/ordered stops from operator. No timetable or shape changes.

## Run 48997584854 — results

https://github.com/ColombiaTransit/gtfs-pereira/actions/runs/48997584854
Both jobs successful, 18 tests passed. Exports: Primavera Asul and La Virginia return HTTP 403 for all three formats. Molivento KML is malformed (279 bytes), KMZ not a ZIP (40 bytes), shapefile HTTP 500. No usable bus geometry.

Overpass returned 25 elements; raw SHA-256 831753aff3008f3497b8244cf2934abbb0d977aff4286fd39422583f3b73e764. Megacable gondola way 661036179 (22 geometry points; oneway=no; duration=14, capacity=1400, occupancy=10, OSM tags not independently verified). Four station building polygons: Olaya Herrera 909873373, Terminal 909873374, UTP 909873375, Las Brisas 909873378. Fourteen mapped pylon nodes, compared to 21 reported by municipality. Exclude unrelated zip lines and unnamed gondola way 1432390003 unless separately proven related. No cable routing relation found. Review full alignment and station-to-line order before generating GTFS. OSM attribution and ODbL apply. Raw artifacts have 30-day retention; no permanent raw data committed in this step.

## Additional evidence
- Official contingency plan for 15 August 2026 explicitly lists Primavera Azul, Molivento and La Virginia: https://www.pereira.gov.co/publicaciones/11293/megabus-inicia-este-sabado-una-prueba-operativa-para-avanzar-en-la-reactivacion-progresiva-del-servicio/ . This verifies named services at that date, not current alignments or current schedule.
- Dosquebradas report 26 August identifies Primavera Azul and Molivento among 12 active feeders, 18 buses total, 05:00–20:00 contingency window. No route-specific headways: https://www.dosquebradas.gov.co/web/dosquebradas/ciudad/sala-de-prensa/noticias/303-vigencia-2026/10011-dosquebradas-recupera-12-rutas-alimentadoras-de-megabus-mientras-avanza-la-evaluacion-para-el-retorno-de-los-articulados
- Operator's entity page describes Villa Santana–centre trip as 20 minutes, versus OSM duration tag 14. Maintainer decision: use the operator's 20-minute end-to-end running time as the nominal GTFS baseline in both directions; do not use the OSM duration. Individual interstation times remain estimates until measured or published: https://megabus.gov.co/conoce-nuestra-entidad/
- Environmental portal links a map of operator and station locations: https://sites.google.com/megabus.gov.co/siamegabus/inicio . Investigate underlying public map as additional station evidence.
- Public third-party listings exist for all three missing routes but not imported; prioritize operator and public-authority data.
