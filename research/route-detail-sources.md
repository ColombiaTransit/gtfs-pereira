# Follow-up route detail research — 2026-12-12

Inventory run [48994322579](https://github.com/ColombiaTransit/gtfs-pereira/actions/runs/48994322579) recovered 43 unique links (24 catalogue pages examined; 16 duplicate/alternate query pages not visited), matching the website's advertised total. Both UPIT layers timed out. No station/shape query data confirmed.

The Megacable detail page explicitly lists both directions and the four stations; no route-level operating times were visible. The route 1 detail page returned a verification challenge in web retrieval. The next workflow inspects each of the 43 pinned links via ordinary requests and records explicit direction text, candidate map/file links and schedule keywords. It does not bypass access restrictions, download unverified linked resources or claim that a keyword is a verified schedule.

Alternative official station source: national open data dataset w6sc-6cef, Estaciones Sistema Integrado de Transporte PEREIRA:
https://www.datos.gov.co/w/w6sc-6cef
The indexed table reports 143 records, both existing and planned infrastructure. The SODA API and metadata need verification for actual coordinates, geometry type, fields and reuse conditions; do not assume 143 active stops. Inspect project status separately.

UTP thesis by Andrés Camilo Gaitán Jimenez and Esteban Herrera Alzate (2024), *Análisis de la viabilidad de la integración de Google Transit con el sistema de transporte MegaBus con GTFS estático*, printed pp.32–39:
https://repositorio.utp.edu.co/bitstreams/69ce00f2-41d0-4b81-9375-1eac8afa074b/download
The authors received per-route KMZ files with named ordered stops and alignments, Excel feeder vehicle plans with scheduled terminal/neighborhood times, and a service operations document covering frequencies. They prototyped trunk 1, cable and feeders 27 UTP, 16 Estadio and 7 Mercasa. Experimental stop timings are historical, not current. Source text verified; PDF page image request failed. The thesis describes a confidentiality arrangement, so request the operator's public/reusable version rather than treating the research files as public data. No downloadable GTFS archive was identified in the PDF text.

Next: use actual linked map resources if present, compare with older route descriptions and open-data station geometry, and examine OSM route relations where official geometry is missing. Do not invent stop positions or headways.
