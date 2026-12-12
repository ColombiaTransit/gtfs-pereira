# Stop and route relation research

Scope: read-only. Overpass searches a bounding box (4.68,-76.02,4.96,-75.52) covering the known urban and feeder corridor extent including La Virginia and Puerto Caldas. This is a research area, not proof of complete AMCO coverage. Stops and relations queried separately, serially, through the organization's private Overpass server (API_OVERPASS), with no public fallback.

Preserve raw OSM tags, node/way/relation IDs, relation member order and roles; keep unnamed/unclassified objects separate. Station polygons use their returned center only as a candidate, not an entrance or verified platform. Compare the pinned 40 UPIT stations and 17 bus points from the official KML against OSM by distance and normalized name; retain all plausible matches up to 100 m. Do not merge based on proximity or convert all nearby stops to boarding points. Retain the three KML cable stations separately, excluding operator premises and land-use geometry from bus comparisons. Project candidate points to the 39 existing official shapes for screening, not to infer direction or stop service. Source checksums for official artifacts are pinned; UPIT artifact retention is finite. No bus shape reconstruction, no GTFS changes.

Outputs: raw Overpass results, all point candidates, cross-source station-candidates.csv, relation-stop-members.csv, route-proximity.csv and per-route counts. Next review relation identity, directional stop order, and candidates; assess whether confirmed boarding data exists before considering GTFS-Flex. Operator map reuse permission remains unconfirmed. OSM attribution and ODbL apply.

KML round reference: run 48998913712 (PR #8) recovered no valid route KML/KMZ, 35 pages with dataset links and 7 verification challenges. Avoid repeated unsuccessful exports.

## Private Overpass configuration
Use organization variable API_OVERPASS, same HTTPS interpreter normalization and alternating POST/GET behavior as gtfs-armenia. Do not expose the endpoint in logs/artifacts or fall back to public instances. Missing configuration, redirects and 401/403 fail explicitly. Transient incomplete stop queries may use the four complete tiles on the same private server. Megacable also uses this client. No bus shapes modified.

## Private Overpass run results — 2026-12-12

- Stop audit: https://github.com/ColombiaTransit/gtfs-pereira/actions/runs/48999901970
- Cable and exports: https://github.com/ColombiaTransit/gtfs-pereira/actions/runs/48999901974
- Both workflows succeeded; 34 tests passed. Stops, routes and aerialway requests returned HTTP 200 on first private POST. No public fallback.
- Stops: 211 OSM elements (154 nodes, 11 ways, 46 relations); 206 point candidates after filtering (144 bus-tagged, 62 unclassified public transport); 96 named. These are objects, not deduplicated physical boarding stops. Raw stops SHA-256 1517b72d3cccf3daee34d7830209fbf1bd6a6a9d6df847c0d402d3c9e40b3572.
- Routes: 44 relations representing 42 named bus services (39 feeders and five directional/loop trunk relations). 180 explicit stop/platform member occurrences, including 110 trunk occurrences: T1 20+20, T2 21+19, T3 30; feeders 70 occurrences. These counts may include stop/platform pairs and repeated points. Raw relations SHA-256 342b5b7b78d602e441df385e10a069f287faae9a97ea2d3096eabe9434e56d64.
- Missing UPIT geometry candidates now identified in OSM: D13 Primavera Asul relation 9768298, D17 Molivento 9833169, C28 La Virginia 9701232. Member geometry not yet downloaded or validated. Retrieve originals without routing-engine reconstruction; compare official street descriptions and historical changes.
- KML: 17 bus points, 3 cable stations, 7 operator points. UPIT 40 stations. Cross-source candidate pairs within 100 m: 141, of which 51 same normalized name. Route-proximity candidates: 742 (not verified boarding permissions); all 39 UPIT routes have at least one OSM point candidate within 30 m. Milán only one such candidate; UTP has 37, Puerto Caldas 24. Shared corridors/terminal objects can inflate counts.
- Megacable: 25 aerialway-area elements returned; confirmed way 661036179 and four station ways 909873373, 909873374, 909873375, 909873378. Operator nominal end-to-end running time remains 20 minutes.
- Next: use explicit trunk relation member order and inspect platform/stop duplication, verify feeder stop service individually, retrieve original three missing OSM relation geometries, compare source alignments. No inferred boarding or bus reconstruction in this PR.
