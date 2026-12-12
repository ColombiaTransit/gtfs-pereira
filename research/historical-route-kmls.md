# Historical route KML retrieval

2026-12-12: downloaded the archive HTML artifact from run 48998265561 (artifact 16627087042) and manually checked its link inventory. Exactly 42 unique historical route detail links under /index.php/servicios/rutas/rutas-datos-abiertos/ (3 trunks, 39 feeders). Original links point to the former main domain; use same explicit path on the official archive domain. Includes Primavera Asul, Molivento and La Virginia. The catalogue also contains individual PNG thumbnail links, and /images/rutas/Rutas_ACT.jpg; these are raster images, not KML.

Source: https://github.com/ColombiaTransit/gtfs-pereira/actions/runs/48998265561/artifacts/16627087042
Previously recovered station map: https://www.google.com/maps/d/kml?mid=1gnWBYHHPKpqK-1JcU7MbuEXwc8oBknc&forcekml=1 . This KML contains no bus route shapes.

The historical Molivento page is indexed at https://www.megabus.gov.co/index.php/transparencia/11-megabus/134-ruta-17-molivento and explicitly references datos.gov.co dataset ruy3-3k5r. Prior export attempts for the three missing routes failed. Recheck all 42 pages, retrieve directly linked KML/KMZ or public My Maps exports and the original linked national geospatial exports. Validate actual XML/ZIP and inventory geometry types; do not treat successful HTTP or empty KML as a shape. Keep artifacts and SHA-256 provenance, source URLs and route scope. No bus shape reconstruction and no GTFS changes. Reuse permission and current validity remain to be established. The pinned source artifact has finite retention.

Additional source lead: https://dosquebradas.gov.co/web/?catid=214&id=4300%3Apor-apertura-de-solucion-vial-la-vibora-molivento-cambian-rutas-de-megabus&view=article describes changes to Milán and Molivento around La Víbora in 2021; compare any historical geometry with these later changes.
