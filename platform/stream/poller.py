"""Live poller: OpenAQ API v3 "latest" per parameter -> Kafka, every CYCLE seconds, for the N1 stations.

Why per parameter (FINAL_PROJECT_PLAN.md 1, measured 2026-11-27): one call per station would need ~28,800
requests/hour for Asia; /v3/parameters/{id}/latest returns the newest value of every sensor in the world for
one parameter, 1,000 per page. 14 parameter ids x ~6 pages = ~84 requests per cycle; the API ignores iso= and
bbox=, so stations are filtered here, by the catalog.

Reads    OpenAQ API (OPENAQ_API_KEY), catalog <landing>/openaq_meta/locations_asia.json (station -> country)
Writes   topic MEASUREMENTS_TOPIC, same message as replayer.py with source "poller"; state file STATE
Rules
  L1 scope      only locations of the catalog in COUNTRIES (default VN, LA, KH, TH)
  L2 new only   a measurement is sent once: (sensor, datetime) newer than the last one sent for that sensor.
                The API repeats rows across pages (PM2.5: 5,734 sensors twice): repeats are dropped here
  L3 restart    the last datetime sent per sensor is saved after every cycle, once Kafka confirmed it, so a
                restarted poller sends nothing twice (S5). Confirmed = no delivery failed and flush left nothing
                waiting (`unconfirmed`); otherwise nothing of the cycle is saved and the next one sends again
                what the API still returns. A crash between send and save, or a late delivery, can put one
                cycle in Kafka twice, which the speed layer's dedupe (K3) and the batch dedupe (N4) remove
  L4 rate limit at most PER_MINUTE requests per rolling minute; X-Ratelimit-Remaining 0 -> wait
                X-Ratelimit-Reset; HTTP 429 -> wait (Retry-After or reset), counted, retried (S14)
  L5 end of data a page past the end answers 404: that ends the parameter, it is not an error
  L6 key        the API key travels in a header, never in a URL or a log line
  L8 stop       SIGTERM (docker stop / restart) ends the cycle between two parameters: the messages already
                sent are flushed and saved in the state, so a restart resends nothing (S13). A hard kill
                (SIGKILL) can still resend one cycle; K3/N4 remove those copies downstream
  L9 errors     every answer that is not 200, 404 or 429 is counted per status in `error_statuses` and the first
                one is kept in `first_error` (status and the first 200 characters of the body, the key blanked):
                a cycle in which every request failed (2026-12-07, 21:21-23:21 UTC, 8 cycles) said only
                "http_errors: 14" and the cause could not be found afterwards. A cycle stopped by a network error
                prints its traceback and keeps the message in `error`; a message Kafka did not confirm keeps the
                first reason in `first_delivery_error`
  L7 stale      "latest" includes sensors that stopped years ago (first live cycle 2026-12-05: newest values
                from 2019 on); a value older than --max-age-hours (default 48) is counted as `stale`, not sent
Prints one JSON line per cycle starting with POLL_STATS.

Usage: python poller.py [--cycle 900] [--once] [--countries VN,LA,KH,TH]
"""
import argparse
import json
import os
import signal
import sys
import time
import traceback
import urllib.error
import urllib.request
from collections import deque
from datetime import datetime, timedelta, timezone
from pathlib import Path

API = "https://api.openaq.org/v3"
TOPIC = os.environ.get("MEASUREMENTS_TOPIC") or "openaq.measurements"
LANDING_BUCKET = os.environ.get("LANDING_BUCKET") or "landing"
STATE = Path(os.environ.get("POLLER_STATE") or "/state/poller.json")
# parameter id -> (name, units), from /v3/parameters (2026-12-05)
PARAMS = {1: ("pm10", "µg/m³"), 2: ("pm25", "µg/m³"), 3: ("o3", "µg/m³"), 4: ("co", "µg/m³"),
          5: ("no2", "µg/m³"), 6: ("so2", "µg/m³"), 7: ("no2", "ppm"), 8: ("co", "ppm"), 9: ("so2", "ppm"),
          10: ("o3", "ppm"), 15: ("no2", "ppb"), 32: ("o3", "ppb"), 101: ("so2", "ppb"), 102: ("co", "ppb")}
PAGE = 1000
PER_MINUTE = 55  # header says 60; keep a margin for clock skew between us and the API


class Limiter:
    """L4: rolling-minute budget plus the server's own counters."""

    def __init__(self, per_minute=PER_MINUTE, clock=time.monotonic, sleep=time.sleep):
        self.per_minute, self.clock, self.sleep, self.calls = per_minute, clock, sleep, deque()
        self.waited = 0.0

    def acquire(self):
        now = self.clock()
        while self.calls and now - self.calls[0] >= 60:
            self.calls.popleft()
        if len(self.calls) >= self.per_minute:
            self.wait(60 - (now - self.calls[0]))
            return self.acquire()
        self.calls.append(self.clock())

    def wait(self, seconds):
        if seconds > 0:
            self.waited += seconds
            self.sleep(seconds)

    def observe(self, headers):
        if headers.get("X-Ratelimit-Remaining") == "0":
            self.wait(float(headers.get("X-Ratelimit-Reset") or 60))


def http_get(path: str, key: str, timeout=60):
    """(status, body dict, headers). Network errors raise; an HTTP error is returned with {"error": first 200 chars
    of its body, the key blanked} (L9)."""
    req = urllib.request.Request(API + path, headers={"X-API-Key": key, "User-Agent": "aqp-poller"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read()), dict(r.headers)
    except urllib.error.HTTPError as e:
        try:
            text = e.read(400).decode("utf-8", "replace")
        except Exception:  # the body is only a hint for the log
            text = ""
        return e.code, {"error": text.replace(key, "***")[:200]}, dict(e.headers or {})


def latest(get, limiter: Limiter, param_id: int, stats: dict, max_pages=60):
    """All rows of one parameter (L4, L5)."""
    rows, page = [], 1
    while page <= max_pages:
        limiter.acquire()
        status, body, headers = get(f"/parameters/{param_id}/latest?limit={PAGE}&page={page}")
        stats["requests"] += 1
        if status == 429:
            stats["http_429"] += 1
            limiter.wait(float(headers.get("Retry-After") or headers.get("X-Ratelimit-Reset") or 60))
            continue
        if status == 404:
            break
        if status != 200:
            stats["http_errors"] += 1
            by = stats.setdefault("error_statuses", {})
            by[str(status)] = by.get(str(status), 0) + 1
            stats.setdefault("first_error", {"status": status, "body": (body or {}).get("error", "")})
            break
        limiter.observe(headers)
        res = body.get("results") or []
        rows += res
        stats["pages"] += 1
        if len(res) < PAGE:
            break
        page += 1
    return rows


def records(rows: list, param_id: int, catalog: dict[int, dict]) -> dict[tuple, dict]:
    """L1, L2 (repeats in the response): {(sensor, datetime): message fields} for stations in scope."""
    name, units = PARAMS[param_id]
    out = {}
    for r in rows:
        loc = r.get("locationsId")
        site = catalog.get(loc)
        dt = (r.get("datetime") or {}).get("utc")
        if site is None or dt is None or r.get("sensorsId") is None:
            continue
        c = r.get("coordinates") or {}
        out[(r["sensorsId"], dt)] = {
            "station_id": loc, "location_id": loc, "sensors_id": r["sensorsId"], "parameter": name, "units": units,
            "value": r.get("value"), "lat": c.get("latitude", site.get("lat")), "lon": c.get("longitude", site.get("lon")),
            "country": site["country"], "datetime": dt}
    return out


def new_only(recs: dict[tuple, dict], last: dict[str, str]) -> list[dict]:
    """L2: newer than the last datetime sent for the sensor (ISO UTC strings compare in time order)."""
    return [m for (s, dt), m in sorted(recs.items(), key=lambda kv: kv[0][1]) if dt > last.get(str(s), "")]


def load_state(path: Path) -> dict[str, str]:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def save_state(path: Path, last: dict[str, str]) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(last), encoding="utf-8")
    tmp.replace(path)


def stamp(now: datetime) -> str:
    return now.strftime("%Y-%m-%dT%H:%M:%S.") + f"{now.microsecond // 1000:03d}Z"


def cycle(get, limiter, prod, catalog, last: dict[str, str], topic=TOPIC,
          now=lambda: datetime.now(timezone.utc), max_age_hours: float = 48, stop=lambda: False) -> dict:
    t0 = time.time()
    stats: dict = {"requests": 0, "pages": 0, "http_429": 0, "http_errors": 0, "rows": 0, "in_scope": 0, "stale": 0,
                   "new": 0, "delivered": 0, "failed": 0}
    oldest = (now() - timedelta(hours=max_age_hours)).strftime("%Y-%m-%dT%H:%M:%SZ")
    sent = []

    def report(err, msg):
        stats["failed" if err else "delivered"] += 1
        if err:
            stats.setdefault("first_delivery_error", str(err))

    for pid in PARAMS:
        if stop():  # L8: stop between parameters; what was sent is flushed and saved below
            stats["stopped"] = True
            break
        rows = latest(get, limiter, pid, stats)
        stats["rows"] += len(rows)
        recs = records(rows, pid, catalog)
        stats["in_scope"] += len(recs)
        for m in new_only(recs, last):
            if m["datetime"] < oldest:  # L7
                stats["stale"] += 1
                continue
            m = {**m, "ingest_ts": stamp(now()), "source": "poller"}
            prod.produce(topic, key=str(m["station_id"]).encode(),
                         value=json.dumps(m, ensure_ascii=False, separators=(",", ":")).encode(), on_delivery=report)
            sent.append(m)
            prod.poll(0)
    waiting = prod.flush(120)  # running out of time is not an error: it returns how many are still unanswered
    stats["new"] = len(sent)
    stats["unconfirmed"] = waiting
    if stats["failed"] == 0 and waiting == 0:  # L3: remember only what Kafka confirmed
        for m in sent:
            k = str(m["sensors_id"])
            last[k] = max(last.get(k, ""), m["datetime"])
    lags = sorted((datetime.fromisoformat(m["ingest_ts"].replace("Z", "+00:00"))
                   - datetime.fromisoformat(m["datetime"].replace("Z", "+00:00"))).total_seconds() for m in sent)
    stats.update({"seconds": round(time.time() - t0, 1), "rate_wait_s": round(limiter.waited, 1),
                  "lag_p50_s": lags[len(lags) // 2] if lags else None,
                  "lag_p95_s": lags[min(len(lags) - 1, int(0.95 * len(lags)))] if lags else None})
    limiter.waited = 0.0
    return stats


def read_catalog(countries: list[str]) -> dict[int, dict]:
    from pyarrow import fs
    endpoint = os.environ.get("S3_ENDPOINT")
    if not endpoint:
        raise SystemExit("S3_ENDPOINT not set: run with --env-file .env.r2")
    s3 = fs.S3FileSystem(access_key=os.environ.get("S3_ACCESS_KEY"), secret_key=os.environ.get("S3_SECRET_KEY"),
                         endpoint_override=endpoint.split("://", 1)[1], scheme=endpoint.split("://", 1)[0],
                         region=os.environ.get("S3_REGION") or "us-east-1")
    with s3.open_input_stream(f"{LANDING_BUCKET}/openaq_meta/locations_asia.json") as f:
        cat = json.loads(f.read())
    return {int(l["id"]): {"country": c, "lat": (l.get("coordinates") or {}).get("latitude"),
                           "lon": (l.get("coordinates") or {}).get("longitude")}
            for c, ls in cat.items() if c in countries for l in ls}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--cycle", type=int, default=900, help="seconds between cycle starts")
    p.add_argument("--once", action="store_true")
    p.add_argument("--countries", default="VN,LA,KH,TH")
    p.add_argument("--max-age-hours", type=float, default=48)
    a = p.parse_args()
    key = os.environ.get("OPENAQ_API_KEY", "")
    if not key:
        raise SystemExit("OPENAQ_API_KEY is not set")
    from confluent_kafka import Producer
    prod = Producer({"bootstrap.servers": os.environ.get("KAFKA_BOOTSTRAP") or "kafka1:9092", "acks": "all",
                     "enable.idempotence": True, "linger.ms": 50, "compression.type": "lz4",
                     "client.id": "aqp-poller"})
    catalog = read_catalog(a.countries.split(","))
    STATE.parent.mkdir(parents=True, exist_ok=True)
    last = load_state(STATE)
    limiter = Limiter()
    print(f"poller: {len(catalog)} stations in scope, {len(last)} sensors in state", flush=True)
    stopping = []
    signal.signal(signal.SIGTERM, lambda *_: stopping.append(1))
    while True:
        start = time.monotonic()
        try:
            stats = cycle(lambda path: http_get(path, key), limiter, prod, catalog, last,
                          max_age_hours=a.max_age_hours, stop=lambda: bool(stopping))
            save_state(STATE, last)
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            traceback.print_exc()
            stats = {"error": repr(e)}
        stats["at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        print("POLL_STATS " + json.dumps(stats), flush=True)
        if a.once or stopping:
            sys.exit(0 if "error" not in stats and not stats.get("failed") and not stats.get("unconfirmed") else 1)
        while not stopping and time.monotonic() - start < a.cycle:
            time.sleep(1)
        if stopping:
            sys.exit(0)


if __name__ == "__main__":
    main()
