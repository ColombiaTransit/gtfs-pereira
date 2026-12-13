# AMCO source recovery — 13 Dec 2026

PR 17 merged 02b71b21f92e924fa40f8de824ed9ea10ec85de8 after run 49089330677 (2 tests passed), artifact 16665487762. Public PDF succeeded HTTP 200, 13,600,650 bytes, 98 pages, SHA256 a312d875a47e409c3719a9a42bf843ffdf3d5ecaf836a8f0fe9241ac9e223fe0. Strict header/date extraction identified zero pages, which does not establish that the annex lacks transport records or is scanned. Direct web and container download failed; use exact pinned PDF on Actions. New inspection tests broader header forms, records per-page character/image counts for expected annex range 30–96, renders header crops of six previously indexed pages 32,35,36,37,66,95 for manual inspection. Full page text or image retained only when gazette header, agency and year are identified; do not retain full judicial filing. OCR only if manual inspection establishes need. No route counts from unverified text.

AMCO homepage HTTP 200, 16 relevant links. Four exact public official indexes identified:
- https://www.amco.gov.co/documentos/12/normatividad-transporte/
- https://www.amco.gov.co/publicaciones/440/resoluciones-2026/
- https://www.amco.gov.co/foros/ver/4/borrador-de-resolucion-por-medio-de-la-cual-se-modifica-la-resolucion-n-159/
- https://www.amco.gov.co/documentos/2/gacetas-metropolitanas/

Direct web access failed, so new bounded workflow retrieves these pages once, retains official domain links, context and public text, prioritizes resolution 159 and TPC route conditions. No guessed document URL or recursive crawl. Also surfaced temporary 29 Nov 2026 service contingency https://www.amco.gov.co/publicaciones/447/contingencia-rutas-de-transporte-publico-colectivo-domingo-29-de-noviembre-de-2026/; not regular service, useful only for identity corroboration. Official acts take priority over forum drafts. Inspect actual document and amendments before extracting frequencies as current.

Líneas Pereiranas extracted operator page headings verify same 10 unique refs (3 duplicate identical); keep existing seed. Urbanos Pereira returned 938-byte HTML, zero relevant links/headings, San Fernando about page zero, Megabús TPC environmental page one relevant link; no new inferred routes. No static GTFS changes. CI pending.
