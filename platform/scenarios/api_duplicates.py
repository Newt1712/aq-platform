"""How many sensors the OpenAQ v3 "latest" endpoint returns more than once in one pass (the reason for rule L2).

One pass over /v3/parameters/{id}/latest (all pages), at most 20 requests per minute (well under the key's 60, so a
running poller on the same key is not disturbed). Counts rows, distinct sensorsId, sensors seen more than once and
exact repeats of (sensorsId, datetime). The key is read from OPENAQ_API_KEY (or --env-file) and never printed.
Appends to reports/platform/api_duplicates.csv.

Usage: python platform/scenarios/api_duplicates.py [--param 2] [--env-file .env]
"""
import argparse
import csv
import os
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "platform" / "stream"))
import poller as P  # noqa: E402  (http_get, latest, Limiter: the poller's own client)

OUT = ROOT / "reports" / "platform" / "api_duplicates.csv"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--param", type=int, default=2)
    ap.add_argument("--env-file", default=".env")
    a = ap.parse_args()
    if not os.environ.get("OPENAQ_API_KEY") and Path(a.env_file).exists():
        for line in Path(a.env_file).read_text(encoding="utf-8").splitlines():
            if line.startswith("OPENAQ_API_KEY="):
                os.environ["OPENAQ_API_KEY"] = line.split("=", 1)[1].strip()
    key = os.environ["OPENAQ_API_KEY"]
    stats = {"requests": 0, "pages": 0, "http_429": 0, "http_errors": 0}
    rows = P.latest(lambda path: P.http_get(path, key), P.Limiter(per_minute=20), a.param, stats)
    sensors = Counter(r.get("sensorsId") for r in rows)
    pairs = Counter((r.get("sensorsId"), (r.get("datetime") or {}).get("utc")) for r in rows)
    row = {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "parameter_id": a.param,
           "parameter": P.PARAMS[a.param][0], "requests": stats["requests"], "http_errors": stats["http_errors"],
           "http_429": stats["http_429"], "rows": len(rows), "distinct_sensors": len(sensors),
           "sensors_seen_twice_or_more": sum(1 for c in sensors.values() if c > 1),
           "max_times_one_sensor": max(sensors.values(), default=0),
           "exact_repeats_sensor_datetime": sum(c - 1 for c in pairs.values() if c > 1)}
    new = not OUT.exists()
    with OUT.open("a", newline="", encoding="utf-8") as h:
        w = csv.DictWriter(h, fieldnames=list(row))
        if new:
            w.writeheader()
        w.writerow(row)
    print(row)


if __name__ == "__main__":
    main()
