# APK-verified service API follow-up — 13 Dec 2026

Reopened user-supplied Busae Pasajeros Pereira.apk classes.dex and decoded method/parameter annotations. All are form-encoded POST on the previously confirmed passenger base https://pereira.busae.com/service_v5/:

| Method | Path | Literal form fields |
|---|---|---|
| datosDeEmpresa | user/get-company-data | company_id (int) |
| horariosDeLinea | line/get-line-timing | line_id (int), device_date (string), lang (string) |
| busesEnRuta | line/synoptic-service | line_id (int), journey_id (int) |
| proximoBus | stops/next-bus | journey_id (int), stop_id (string), date_time (string), lang (string) |
| llegadasPasajeros | passenger-arrivals/next | stop_ids[] (single int) |

CompanyDataDto annotated fields service_start_time and service_end_time. BusDto includes eta_minutes, eta_seconds, approximate, disabled, current_stop_id, sequence, log_time and vehicle identifiers. LlegadaPorTrayecto has journey_id, next_bus, status, stop_id. SinopticoDto has bus_id and stop_id. FranjaHorariaDto fields each, from_time, to_time. Existence of fields is not evidence that the server populates them. Schedule type 3 meaning and each unit still unverified.

One bounded public unauthenticated probe. Company 4257 confirmed in previous catalogue. Confirmed pairs from archived collection: C4 Altagracia 5628/9261 with stop 18432, D7 Calle 52 5667/9300 with stop 18343, C24 Puerto Caldas 5648/9831 with stop 19360. Recheck these against pinned feeder artifact before making requests. Compare Sunday and following Monday (2026-12-13 and 2026-12-14 if run on Sunday local time) for three routes. Compare live snapshots at two known stops and their associated journeys. Date strings follow prior successful date/date_time formats. Arrival form field is a single integer as annotated, not a guessed comma-delimited list. No payment, session or account endpoints; the company request is transport configuration only. No account data, plate numbers, vehicle identifiers or vehicle positions retained in new artifacts. Serial pacing, bounded size/time, stop on access denial, redirect or rate limit. No repeated polling yet. Public predictions cannot establish actual realized headways from one snapshot; future observation would need separately scoped, rate-limited measurements and clear treatment of missed/stale forecasts. No inferred timetable or permission to republish. Existing PR 12 left unchanged, independent follow-up branch. CI pending.

## First probe: run 49084657910, 13 Dec 2026

Six tests passed. Artifact 16663159808. Requests at approximately 03:00 Colombia time, outside published nominal service.

- user/get-company-data: HTTP 200 success=1; service_start_time=00:00:00, service_end_time=23:59:59. Treat as generic configuration, not actual service span.
- Today's Sunday timing for C4, D7, C24: HTTP 200, schedule type 3, six pattern objects, all schedule_time arrays empty.
- Future Monday timing for all three: HTTP 200 success=0, identical response hashes. This is a rejected future-date request, NOT evidence of no Monday service.
- C4 synoptic: HTTP 200, empty data list; C4 next-bus: HTTP 200 success=1, empty data list. Empty responses at 03:00 do not establish whether the APIs provide data during normal service.
- passenger-arrivals/next: HTTP 401. Probe stopped at denial. This endpoint is now removed from the unauthenticated request allowlist. No credentials, workarounds, or alternate access attempted.

## Follow-up probe

Run only for the current Colombia calendar date and within conservative nominal service windows: 06:00–21:00 for C4/D7; 06:00–09:00 or 15:15–19:30 for C24, based on the previously documented official split work windows. These are sample guards, not claimed actual operating hours. At most nine requests, one timing, synoptic and next-bus per eligible sample, sequential pacing. Explicitly record skipped samples; green workflow with zero requests is not a successful live data measurement. No future-date query, no company repeat, no protected endpoint. No recurring polling configured. One snapshot cannot establish headways. CI pending.
