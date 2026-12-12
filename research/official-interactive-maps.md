# Official Megabús interactive map investigation

2026-12-12. Research only; no route reconstruction.

- https://megabus.gov.co/rutas/ advertises a full system map with 3 trunks, 38 stations and 3.4 km of cable, downloadable for offline viewing. Text extraction did not expose a map URL, so map format and interactivity remain unconfirmed.
- https://sites.google.com/megabus.gov.co/siamegabus/inicio describes an embedded map of operator locations and bus/cable stations. This is separate from the route catalogue. Raw HTML needed to recover an embed or map ID.
- https://archivo.megabus.gov.co/index.php/servicios/rutas currently presents a verification challenge to web retrieval; do not bypass.
- https://megabus.gov.co/ruta/megacable/ provides station order. Operator's 20 minute baseline remains the decision from PR #6.

Workflow inspects four public pages independently, records linked map resources, detects public My Maps IDs (including escaped embed URLs), attempts the normal public KML export for discovered IDs, reports geometry types and names, and scans linked first-party scripts for mapping technology. No Google basemap tiles or directions are extracted. A successful job alone does not mean data were recovered. Review source ownership and reuse rights before importing. If no map is found in HTML, inspect browser network or a public screenshot/HTML supplied by maintainer. No shapes or schedules modified.
