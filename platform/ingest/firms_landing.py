"""FIRMS ingest: NASA FIRMS area API (active fires, N1 box) -> landing bucket, no local copy on the way.

Scope    box 97-110 E, 5-24 N (covers VN, LA, KH, TH: BOX), days FIRST..LAST, sensors VIIRS S-NPP and MODIS.
         *_SP (standard processing) up to the SP end date the API reports, *_NRT after it; no call mixes
         the two. One call = DAYS days (the API maximum).
Key      s3://<landing>/firms/area/<sensor>/<SOURCE>_<first day>_<days>d.csv.gz   gzip of the API answer,
         byte for byte; header-only = no detection OR satellite outage (decided downstream, not here)
Rules
  F1 resume     the bucket is the checkpoint: a key that exists is skipped, so a rerun fetches nothing new
  F2 immutable  an object is written once, only if the answer is a FIRMS CSV (header starts "latitude")
  F3 failures   a failed call is retried (backoff); MAX_CONSECUTIVE_ERRORS failed chunks in a row stop the
                run (network or API down); the exit code is 1 if the scope is not complete
  F4 secret     FIRMS_MAP_KEY is in every URL: no URL is ever printed or logged
Server   FIRMS_API picks one of APIS (default: the first); no other address gets the key.
Limit    5,000 transactions / 10 min per key; one call per PAUSE seconds stays below it. If NASA still
         answers "exceeded" (as text, status 200) the call waits RATE_WAIT s and is repeated: not a failure (F5).
Target   any S3 API: S3_ENDPOINT, S3_REGION, S3_ACCESS_KEY, S3_SECRET_KEY, LANDING_BUCKET (as s3_bulk.py).
Prints one JSON line starting with FIRMS_STATS.

Usage: python firms_landing.py [--from 2019-01-01] [--to 2026-10-31] [--limit N] [--dry-run]
"""
import argparse
import gzip
import json
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import date, timedelta

APIS = ("https://firms.modaps.eosdis.nasa.gov/api", "https://firms2.modaps.eosdis.nasa.gov/api")
BUCKET = os.environ.get("LANDING_BUCKET") or "landing"
PREFIX = "firms/area/"
BOX = "97,5,110,24"  # W,S,E,N
SENSORS = {"viirs-snpp": "VIIRS_SNPP", "modis": "MODIS"}
DAYS = 5
FIRST, LAST = date(2019, 1, 1), date(2026, 10, 31)
PAUSE = 2.5  # an area call costs ~13 transactions (measured 2026-12-06): 2.5 s stays near 3,000 per 10 min
RATE_WAIT = 120
RATE_RETRIES = 10
ATTEMPTS = 4
MAX_CONSECUTIVE_ERRORS = 5


def api_base(choice: str | None) -> str:
    if not choice:
        return APIS[0]
    if choice.rstrip("/") not in APIS:
        raise SystemExit(f"FIRMS_API must be one of {APIS}: the request URL holds the key")
    return choice.rstrip("/")


def chunks(sp_end: date, first: date = FIRST, last: date = LAST):
    """(first day, days, "SP"|"NRT") calls of at most DAYS days, split at the SP/NRT boundary."""
    d = first
    while d <= last:
        end = min(d + timedelta(days=DAYS - 1), last)
        if d <= sp_end < end:
            end = sp_end
        yield d, (end - d).days + 1, "SP" if end <= sp_end else "NRT"
        d = end + timedelta(days=1)


def landing_key(sensor: str, source: str, first: date, days: int) -> str:
    return f"{PREFIX}{sensor}/{source}_{first.isoformat()}_{days}d.csv.gz"


class RateLimited(Exception):
    pass


def check_body(text: str) -> None:
    """F2: only a FIRMS CSV is stored (the API answers errors as plain text with status 200)."""
    if "exceeded" in text[:300].lower():
        raise RateLimited(text[:80])
    if not text.startswith("latitude,"):
        raise ValueError(f"not a FIRMS CSV: {text[:80]!r}")


def compress(text: str) -> bytes:
    return gzip.compress(text.encode("utf-8"), mtime=0)  # mtime 0: same answer -> same bytes


def http_get(url: str, timeout: int = 180) -> str:
    """F4: an error never carries the URL."""
    last = None
    for attempt in range(1, ATTEMPTS + 1):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "aqp-ingest"}),
                                        timeout=timeout) as r:
                return r.read().decode("utf-8")
        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
            code = getattr(e, "code", "")
            last = f"{type(e).__name__} {code}".strip()
            if attempt < ATTEMPTS:
                time.sleep(10 * attempt)
    raise ConnectionError(last)


def availability(fetch, base: str, key: str) -> dict[str, tuple[date, date]]:
    rows = [line.split(",") for line in fetch(f"{base}/data_availability/csv/{key}/ALL").splitlines()[1:]]
    return {r[0]: (date.fromisoformat(r[1]), date.fromisoformat(r[2])) for r in rows if len(r) == 3}


def existing(s3, bucket: str) -> set[str]:
    keys = set()
    for page in s3.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=PREFIX):
        keys.update(o["Key"] for o in page.get("Contents", []))
    return keys


def plan(avail: dict, first: date, last: date) -> list[tuple[str, str, date, int]]:
    """All calls of the scope: (sensor, SOURCE, first day, days)."""
    out = []
    for sensor, code in SENSORS.items():
        sp_end = avail[f"{code}_SP"][1]
        out += [(sensor, f"{code}_{kind}", d, n) for d, n, kind in chunks(sp_end, first, last)]
    return out


def ingest(s3, fetch, base: str, key: str, first: date = FIRST, last: date = LAST,
           limit: int | None = None, dry_run: bool = False, pause: float = PAUSE, sleep=time.sleep) -> dict:
    avail = availability(fetch, base, key)
    calls = plan(avail, first, last)
    have = existing(s3, BUCKET)
    todo = [c for c in calls if landing_key(*c) not in have]
    stats = {"box": BOX, "from": first.isoformat(), "to": last.isoformat(), "calls": len(calls),
             "already_in_landing": len(calls) - len(todo), "pending": len(todo), "written": 0,
             "rows": 0, "empty_answers": 0, "bytes_csv": 0, "bytes_gz": 0, "failed": 0, "aborted": False,
             "sp_end": {c: avail[f"{c}_SP"][1].isoformat() for c in SENSORS.values()}}
    if dry_run:
        return stats
    streak = 0
    for sensor, source, d, n in todo[:limit] if limit else todo:
        try:
            for attempt in range(RATE_RETRIES + 1):  # F5
                text = fetch(f"{base}/area/csv/{key}/{source}/{BOX}/{n}/{d.isoformat()}")
                try:
                    check_body(text)
                    break
                except RateLimited:
                    stats["rate_limited"] = stats.get("rate_limited", 0) + 1
                    if attempt == RATE_RETRIES:
                        raise ValueError("still rate limited after the retries")
                    sleep(RATE_WAIT)
        except (ConnectionError, ValueError) as e:
            stats["failed"] += 1
            streak += 1
            print(f"FAIL {source} {d} {n}d: {e}", file=sys.stderr, flush=True)
            if streak >= MAX_CONSECUTIVE_ERRORS:
                stats["aborted"] = True
                break
            continue
        streak = 0
        body = compress(text)
        s3.put_object(Bucket=BUCKET, Key=landing_key(sensor, source, d, n), Body=body)
        rows = text.count("\n") - 1 if text.endswith("\n") else text.count("\n")
        stats["written"] += 1
        stats["rows"] += rows
        stats["empty_answers"] += rows == 0
        stats["bytes_csv"] += len(text.encode("utf-8"))
        stats["bytes_gz"] += len(body)
        if stats["written"] % 100 == 0:
            print(f"progress {stats['written']}/{len(todo)}", flush=True)
        sleep(pause)
    stats["complete"] = len(existing(s3, BUCKET) & {landing_key(*c) for c in calls}) == len(calls)
    return stats


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--from", dest="first", type=date.fromisoformat, default=FIRST)
    p.add_argument("--to", dest="last", type=date.fromisoformat, default=LAST)
    p.add_argument("--limit", type=int, help="fetch at most N pending calls (trial run)")
    p.add_argument("--dry-run", action="store_true", help="only count what is pending")
    a = p.parse_args()
    key = os.environ.get("FIRMS_MAP_KEY", "")
    if not key:
        raise SystemExit("FIRMS_MAP_KEY is not set")
    from s3_bulk import client  # same S3 client settings as the OpenAQ ingest
    s3 = client(4, os.environ["S3_ENDPOINT"], os.environ["S3_ACCESS_KEY"], os.environ["S3_SECRET_KEY"],
                os.environ.get("S3_REGION") or "us-east-1")
    stats = ingest(s3, http_get, api_base(os.environ.get("FIRMS_API")), key, a.first, a.last, a.limit, a.dry_run)
    print("FIRMS_STATS " + json.dumps(stats))
    sys.exit(0 if a.dry_run or stats.get("complete") else 1)


if __name__ == "__main__":
    main()
