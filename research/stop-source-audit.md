# Stop and route relation research

Scope: read-only. Overpass searches a bounding box (4.68,-76.02,4.96,-75.52) covering the known urban and feeder corridor extent including La Virginia and Puerto Caldas. This is a research area, not proof of complete AMCO coverage. Stops and relations queried separately, serially, through the organization's private Overpass server (API_OVERPASS), with no public fallback.

Preserve raw OSM tags, node/way/relation IDs, relation member order and roles; keep unnamed/unclassified objects separate. Station polygons use their returned center only as a candidate, not an entrance or verified platform. Compare the pinned 40 UPIT stations and 17 bus points from the official KML against OSM by distance and normalized name; retain all plausible matches up to 100 m. Do not merge based on proximity or convert all nearby stops to boarding points. Retain the three KML cable stations separately, excluding operator premises and land-use geometry from bus comparisons. Project candidate points to the 39 existing official shapes for screening, not to infer direction or stop service. Source checksums for official artifacts are pinned; UPIT artifact retention is finite. No bus shape reconstruction, no GTFS changes.

Outputs: raw Overpass results, all point candidates, cross-source station-candidates.csv, relation-stop-members.csv, route-proximity.csv and per-route counts. Next review relation identity, directional stop order, and candidates; assess whether confirmed boarding data exists before considering GTFS-Flex. Operator map reuse permission remains unconfirmed. OSM attribution and ODbL apply.

KML round reference: run 48998913712 (PR #8) recovered no valid route KML/KMZ, 35 pages with dataset links and 7 verification challenges. Avoid repeated unsuccessful exports.

## Private Overpass configuration
Use organization variable API_OVERPASS, same HTTPS interpreter normalization and alternating POST/GET behavior as gtfs-armenia. Do not expose the endpoint in logs/artifacts or fall back to public instances. Missing configuration, redirects and 401/403 fail explicitly. Transient incomplete stop queries may use the four complete tiles on the same private server. Megacable also uses this client. No bus shapes modified.
