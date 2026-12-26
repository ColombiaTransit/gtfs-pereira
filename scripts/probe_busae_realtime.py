"""One bounded read-only sample of APK-verified Pereira passenger endpoints."""
import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import build_opener, HTTPRedirectHandler, Request
from zoneinfo import ZoneInfo

COT = ZoneInfo("America/Bogota")
BASE = "https://pereira.busae.com/service_v5/"
# Confirmed source pairs from the archived December feeder research, not guessed.
SAMPLES = ((5628, 9261, 18432, "mb-c4"), (5667, 9300, 18343, "mb-d7"),
           (5648, 9831, 19360, "mb-c24"))
ALLOWED = {
    "line/synoptic-service": {"line_id", "journey_id"},
    "stops/next-bus": {"journey_id", "stop_id", "date_time", "lang"},
}
MAX_BYTES = 2 * 1024 * 1024


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def eligible(lid, when):
    local = when.astimezone(COT)
    m = local.hour * 60 + local.minute
    return 360 <= m < 1260 and (lid != 5648 or 360 <= m < 540 or 915 <= m < 1170)


def objects(value):
    if isinstance(value, dict):
        yield value
        for v in value.values():
            yield from objects(v)
    elif isinstance(value, list):
        for v in value:
            yield from objects(v)


def numeric(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def summarize(value):
    data = value.get("data") if isinstance(value, dict) else value
    rows = list(objects(data))
    # Vehicle identifiers are used transiently for within-response deduplication
    # only. Do not retain identifiers, account data, raw payloads or coordinates.
    ids = {str(r["bus_id"]) for r in rows if isinstance(r.get("bus_id"), (str, int))
           and not isinstance(r["bus_id"], bool) and r["bus_id"] not in (0, "0", "")}
    result = {
        "data_type": type(data).__name__,
        "items": len(data) if isinstance(data, (list, dict)) else None,
        "distinct_bus_ids": len(ids),
        "stop_ids": sorted({str(r["stop_id"]) for r in rows
                            if str(r.get("stop_id", "")).isdigit()}),
        "current_stop_ids": sorted({str(r["current_stop_id"]) for r in rows
                                    if str(r.get("current_stop_id", "")).isdigit()}),
        "eta_minutes": [r["eta_minutes"] for r in rows if numeric(r.get("eta_minutes"))],
        "eta_seconds": [r["eta_seconds"] for r in rows if numeric(r.get("eta_seconds"))],
        "approximate": [r["approximate"] for r in rows if isinstance(r.get("approximate"), (bool, int))],
        "disabled": [r["disabled"] for r in rows if isinstance(r.get("disabled"), (bool, int))],
        "next_bus_objects": sum(bool(r.get("next_bus")) for r in rows),
        "coordinate_field_pairs": sum("latitude" in r and "longitude" in r for r in rows),
        "log_time_fields": sum("log_time" in r for r in rows),
    }
    # Expose only field names, never arbitrary keys/values.
    recognized = {"bus_id", "stop_id", "current_stop_id", "eta_minutes", "eta_seconds",
                  "approximate", "disabled", "sequence", "sequance", "next_bus", "log_time",
                  "latitude", "longitude", "journey_id", "line_id", "status"}
    result["observed_fields"] = sorted({k for r in rows for k in r if k in recognized})
    return result


def call(endpoint, fields):
    if endpoint not in ALLOWED or set(fields) != ALLOWED[endpoint]:
        raise ValueError("Non-whitelisted request")
    report = {"endpoint": endpoint, "fields": fields, "observed_at": dt.datetime.now(COT).isoformat()}
    req = Request(BASE + endpoint, data=urlencode(fields).encode(), method="POST",
                  headers={"User-Agent": "ColombiaTransit public transport research/1.0",
                           "Accept": "application/json", "Content-Type": "application/x-www-form-urlencoded"})
    try:
        with build_opener(NoRedirect()).open(req, timeout=15) as response:
            raw = response.read(MAX_BYTES + 1)
            report["http_status"] = response.status
        if len(raw) > MAX_BYTES:
            report["error"] = "oversized"
            return report, True
        value = json.loads(raw)
        if not isinstance(value, (dict, list)):
            report["error"] = "unexpected JSON"
            return report, True
        msg = str(value.get("message", "")).lower() if isinstance(value, dict) else ""
        if any(s in msg for s in ("unauthor", "token", "forbidden", "no autoriz", "rate limit")):
            report["error"] = "access denied"
            return report, True
        report.update(bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest(),
                      summary=summarize(value))
        return report, False
    except HTTPError as err:
        report["http_status"] = err.code
        return report, err.code in (401, 403, 429) or 300 <= err.code < 400
    except (URLError, TimeoutError, ValueError) as err:
        report["error"] = type(err).__name__
        return report, True


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    reports = []
    stop = False
    for lid, jid, sid, route in SAMPLES:
        for endpoint in ALLOWED:
            now = dt.datetime.now(COT)
            if stop or not eligible(lid, now):
                break
            if reports:
                time.sleep(2)
                now = dt.datetime.now(COT)
                if not eligible(lid, now):
                    break
            fields = ({"line_id": lid, "journey_id": jid} if endpoint == "line/synoptic-service"
                      else {"journey_id": jid, "stop_id": sid, "date_time": now.strftime("%Y-%m-%d %H:%M:%S"), "lang": "es"})
            result, stop = call(endpoint, fields)
            result["route_id_candidate"] = route
            reports.append(result)
            args.out.write_text(json.dumps(reports, ensure_ascii=False, indent=2) + "\n")
            print(json.dumps(result), flush=True)
        if stop:
            break
    if not reports:
        args.out.write_text("[]\n")
    print(f"Completed {len(reports)} of at most 6 requests; no recurring polling.")


if __name__ == "__main__":
    main()
