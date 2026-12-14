"""S15 independent check (R15): station x fire counts recomputed with DuckDB and a plain haversine, on a sample of
station-days, and compared with the Spark view fire_exposure (fire_exposure.py).

Nothing of fire_exposure.py is reused: DuckDB reads the curated FIRMS events and the views from the S3 store,
filters by a bounding box, computes the distance with its own formula, counts per local day with its own
time-zone shift, and the result must equal the view for every sampled row.

Usage: python platform/scenarios/s15_check.py [--month 2025-03] [--sample 300] [--seed 1]
Needs duckdb (the global Python has it) and .env.r2 (S3 keys; loaded into the process, never printed).
Appends one row to reports/platform/s15_check.csv.
"""
import argparse
import csv
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "reports" / "platform" / "s15_check.csv"
TZ = {"VN": "Asia/Ho_Chi_Minh", "LA": "Asia/Vientiane", "KH": "Asia/Phnom_Penh", "TH": "Asia/Bangkok"}


def load_env() -> None:
    for name in (".env", ".env.r2"):
        seen = set()
        for line in (ROOT / name).read_text(encoding="utf-8").splitlines():
            m = re.match(r"\s*([A-Z0-9_]+)\s*=\s*(.*?)\s*$", line)
            if m and not line.lstrip().startswith("#") and m.group(2) and m.group(1) not in seen:
                seen.add(m.group(1))
                os.environ[m.group(1)] = m.group(2)


def connect() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    con.execute("INSTALL httpfs; LOAD httpfs;")
    ep = os.environ["S3_ENDPOINT"]
    con.execute(f"""CREATE SECRET r2 (TYPE S3, KEY_ID '{os.environ['S3_ACCESS_KEY']}',
        SECRET '{os.environ['S3_SECRET_KEY']}', ENDPOINT '{ep.split('://', 1)[1]}', REGION 'auto',
        URL_STYLE 'path', USE_SSL {'true' if ep.startswith('https') else 'false'})""")
    return con


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--month", default="2025-03")
    p.add_argument("--sample", type=int, default=300)
    p.add_argument("--seed", type=int, default=1)
    a = p.parse_args()
    load_env()
    cur, con = os.environ["CURATED_BUCKET"], connect()
    y, m = (int(x) for x in a.month.split("-"))
    first = f"{a.month}-01"
    last = f"{y + (m == 12)}-{(m % 12) + 1:02d}-01"
    view = f"read_parquet('s3://{cur}/views/fire_exposure/*/*.parquet', hive_partitioning=true)"
    # filter first, sample the filtered rows: written as `WHERE ... USING SAMPLE` DuckDB samples the whole table before
    # the filter (found 2026-12-07: a "300 row" sample of one month held 4 rows)
    sample = con.execute(f"""SELECT * FROM (SELECT station_id, country, date, fires_r50, fires_r100, frp_r100
        FROM {view} WHERE date >= DATE '{first}' AND date < DATE '{last}')
        USING SAMPLE {a.sample} ROWS (reservoir, {a.seed})""").fetchall()
    stations = {r[0]: r for r in con.execute(f"""SELECT station_id, lat, lon FROM
        read_parquet('s3://{cur}/views/stations/*/*.parquet', hive_partitioning=true)""").fetchall()}
    events = f"read_parquet('s3://{cur}/firms/events/*/*/*.parquet', hive_partitioning=true)"
    bad, checked, nulls = [], 0, 0
    for sid, country, day, r50, r100, frp in sample:
        _, lat, lon = stations[sid]
        # detections of local days D-1 and D within 100 km, VIIRS S-NPP, nominal or high (the view's X1, X3)
        row = con.execute(f"""
            SELECT count(*) FILTER (WHERE d <= 50), count(*) FILTER (WHERE d <= 100),
                   sum(frp) FILTER (WHERE d <= 100) FROM (
              SELECT frp, 2 * 6371.0088 * asin(sqrt(sin(radians(latitude - {lat}) / 2) ^ 2
                     + cos(radians({lat})) * cos(radians(latitude)) * sin(radians(longitude - {lon}) / 2) ^ 2)) AS d,
                     CAST(timezone('{TZ[country]}', timezone('UTC', ts_utc)) AS DATE) AS ld
              FROM {events}
              WHERE sensor = 'viirs-snpp' AND confidence_level IN ('nominal', 'high')
                AND ts_utc >= TIMESTAMP '{day}' - INTERVAL 3 DAY AND ts_utc < TIMESTAMP '{day}' + INTERVAL 3 DAY
                AND abs(latitude - {lat}) < 1.2 AND abs(longitude - {lon}) < 1.4)
            WHERE ld IN (DATE '{day}' - 1, DATE '{day}')""").fetchone()
        if r50 is None:   # an outage day in the view: no value to compare, counted apart
            nulls += 1
            continue
        mine = (row[0], row[1], round(row[2] or 0.0, 6))
        checked += 1
        if mine != (r50, r100, round(frp or 0.0, 6)):
            bad.append({"station_id": sid, "date": str(day), "view": [r50, r100, frp], "duckdb": list(mine)})
    result = {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "month": a.month,
              "sample": len(sample), "compared": checked, "outage_nulls": nulls, "different": len(bad),
              "pass": checked >= min(a.sample, 100) and not bad, "examples": json.dumps(bad[:5]), "note": ""}
    new = not OUT.exists()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(result))
        if new:
            w.writeheader()
        w.writerow(result)
    print("S15_CHECK " + json.dumps(result))


if __name__ == "__main__":
    main()
