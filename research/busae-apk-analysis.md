# Busae Pasajeros Pereira APK — static analysis

Source: maintainer-supplied APK, app version string 3.3.0, package com.busae.pasajero.pereira, SHA256 d3d8b5b096756479a586b857a0e01749b7723d45255a76f351ae8b9fd4a72cff. Single classes.dex. No bundled GTFS, KML, SQLite or transport JSON dataset. Room creates busae_pasajero.db with companies, lines, journeys, journey_stops, line_weekdays, polylines, stops; schema available, no rows shipped.

Base URL https://pereira.busae.com/service_v5/. The BusaeApi interface in DEX contains form-encoded POST definitions (parameter annotations inspected, not inferred from strings alone).

| Endpoint | Form fields |
|---|---|
| user/get-company-data-offline-v2 | company_id |
| line/get-nearby-lines | latitude, longitude, lang, company_id |
| stops/nearer-stops | latitude, longitude, lang |
| line/get-lines-info | stop_id, lang |
| line/get-lines | stop_id, date_time, lang |
| stops/stops-journey | line_id, journey_id |
| line/journey-polyline-v2 | line_id, journey_id |
| line/get-line-timing | line_id, device_date, lang |

LineDto includes line_id, line_code, line_name, line_color_code, journey_id, journey_code, journey_name, stops_data, working_time, working_weekdays. StopDto includes stop_id, stop_code, stop_name, latitude, longitude, sequance (literal spelling in API), is_ticket_office. PolylineDto includes polyline, geojson, last_route_update. LineTimingDto includes journey_id, journey_name, working_weekdays (mon..sun), schedule_time_type, schedule_time (from_time, to_time, each), time_control (stop_id, stop_name, sequance, stop_time). Units and semantics must be checked against actual responses; holiday exceptions not shown. Data availability and route coverage not established by DTOs alone.

The APK contains an AuthInterceptor; access requirements are unverified. No credentials extracted, retained, or used. Local network could not resolve the API hostname. A bounded unauthenticated public-data probe uses two known interchange coordinates from the UPIT station inventory. Only explicit stop IDs returned by the service are queried; at most three discovered journey pairs. Stop on authentication/access denial, rate limiting or redirects. No account, payment, personal data or write endpoints. Store only whitelisted transit fields and response metadata. No raw APK uploaded to the repository. No permission to redistribute Busae data has been established; request public export and license if necessary.

If public access is unavailable, the next useful evidence is an authorized export of transport-only tables from the app's local database, or an operator-provided API/GTFS feed. Do not copy session files, account data or payment information.
