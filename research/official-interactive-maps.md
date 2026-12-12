# Official Megabús interactive map investigation

2026-12-12. Research only; no route reconstruction.

- https://megabus.gov.co/rutas/ advertises a full system map with 3 trunks, 38 stations and 3.4 km of cable, downloadable for offline viewing. Text extraction did not expose a map URL, so map format and interactivity remain unconfirmed.
- https://sites.google.com/megabus.gov.co/siamegabus/inicio describes an embedded map of operator locations and bus/cable stations. This is separate from the route catalogue. Raw HTML needed to recover an embed or map ID.
- https://archivo.megabus.gov.co/index.php/servicios/rutas currently presents a verification challenge to web retrieval; do not bypass.
- https://megabus.gov.co/ruta/megacable/ provides station order. Operator's 20 minute baseline remains the decision from PR #6.

Workflow inspects four public pages independently, records linked map resources, detects public My Maps IDs (including escaped embed URLs), attempts the normal public KML export for discovered IDs, reports geometry types and names, and scans linked first-party scripts for mapping technology. No Google basemap tiles or directions are extracted. A successful job alone does not mean data were recovered. Review source ownership and reuse rights before importing. If no map is found in HTML, inspect browser network or a public screenshot/HTML supplied by maintainer. No shapes or schedules modified.

## Run 48998265561 results

https://github.com/ColombiaTransit/gtfs-pereira/actions/runs/48998265561
All four jobs succeeded, 19 tests passed.

The environmental portal embeds Google My Maps ID 1gnWBYHHPKpqK-1JcU7MbuEXwc8oBknc. Its public KML export succeeded (1,205,804 bytes, SHA-256 cc20bef312c46883ba5e29cc0378d3af313947b6be12add24fc925c72d44b992).
- Viewer: https://www.google.com/maps/d/viewer?mid=1gnWBYHHPKpqK-1JcU7MbuEXwc8oBknc
- KML: https://www.google.com/maps/d/kml?mid=1gnWBYHHPKpqK-1JcU7MbuEXwc8oBknc&forcekml=1
- Raw artifact: https://github.com/ColombiaTransit/gtfs-pereira/actions/runs/48998265561/artifacts/16627245496 (30-day retention).
- 56 placemarks: 27 point objects (17 bus station/interchange points, including two named Aeropuerto; 3 cable stations Terminal, Universidad, Parque Olaya; 7 operator locations); the remainder are land-use objects (35 polygon geometries and one LineString, including multipart geometry). No bus route geometry in this KML. Missing cable station Las Brisas is already present in OSM.
- Compare bus points against 40 UPIT station points by normalized name and distance, do not automatically merge duplicates or infer platforms/boarding. Inspect descriptions and folder names, and distinguish operator premises. Reuse rights for map data are not yet established.
- The environmental page also exposes an embedded spreadsheet and three public Drive preview links; their contents have not been identified. Investigate their public titles and contents as possible evidence rather than assuming transport data.
- Current /rutas/ and /ruta/megacable/ HTML returned no recognized map embeds or KML links; the theme has an image-lightbox script, so inspect actual image references and downloadable map assets separately. This does not establish that the site contains no route images.
- The old Joomla routes page was accessible from Actions, despite the prior web verification challenge. Widgetkit script contains generic google.maps references but no map URLs were found. Inspect actual route links and inline map configuration separately.
- No bus shapes reconstructed and no GTFS generated.
