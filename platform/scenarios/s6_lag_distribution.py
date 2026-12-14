"""S6 (a): the real delay distribution of the live data, from the raw sink: ingest_ts - datetime of every message the
poller sent (datetime = period end, ingest_ts = when the poller handed it to Kafka).

Per message the delay is what the speed layer's watermark has to absorb: a record whose hour was already closed by
the watermark is dropped. So P(delay > W) is the share of records a watermark W would lose, if the stream were
otherwise on time (S6 (b) measures the real loss by replaying this distribution).

Writes reports/platform/s6_lag_quantiles.csv (overall and per country / parameter), s6_lag_cdf.csv (share of records
later than W, for W from 5 min to 24 h) and s6_lag_sample.csv (--sample delays in seconds, the input of
replayer.py --late-from-csv). Reads the raw sink with DuckDB; .env.r2 is loaded into the process, never printed.

Usage: python platform/scenarios/s6_lag_distribution.py [--since 2026-12-05T08:10:00] [--sample 20000]
"""
import argparse
import importlib.util
import os
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "reports" / "platform"
WATERMARKS_MIN = [5, 10, 15, 30, 60, 120, 240, 360, 720, 1440]


def connect():
    spec = importlib.util.spec_from_file_location("s15check", ROOT / "platform" / "scenarios" / "s15_check.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    m.load_env()
    return m.connect(), os.environ["LANDING_BUCKET"]


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--since", default="2026-12-05T08:10:00", help="UTC; the first live cycle of the poller was before 08:05")
    p.add_argument("--sample", type=int, default=20000)
    p.add_argument("--seed", type=int, default=1)
    a = p.parse_args()
    con, bucket = connect()
    src = f"read_parquet('s3://{bucket}/stream/openaq/*/*.parquet', hive_partitioning=true)"
    base = f"""SELECT country, parameter, station_id,
                  epoch(ingest_time) - epoch(CAST(strptime(datetime, '%Y-%m-%dT%H:%M:%SZ') AS TIMESTAMP)) AS lag_s,
                  ingest_time FROM {src} WHERE source = 'poller' AND ingest_time >= TIMESTAMP '{a.since}'"""
    df = con.execute(base).df()
    df = df[df.lag_s.notna()]
    OUT.mkdir(parents=True, exist_ok=True)
    rows = []

    def add(name, value, g):
        q = g.lag_s.quantile([0.5, 0.9, 0.95, 0.99])
        rows.append({"group": name, "value": value, "messages": len(g), "stations": g.station_id.nunique(),
                     "p50_s": round(q[0.5]), "p90_s": round(q[0.9]), "p95_s": round(q[0.95]), "p99_s": round(q[0.99]),
                     "max_s": round(g.lag_s.max()), "negative": int((g.lag_s < 0).sum())})

    add("all", "all", df)
    for c, g in df.groupby("country"):
        add("country", c, g)
    for c, g in df.groupby("parameter"):
        if len(g) >= 200:
            add("parameter", c, g)
    pd.DataFrame(rows).to_csv(OUT / "s6_lag_quantiles.csv", index=False)
    cdf = pd.DataFrame({"watermark_min": WATERMARKS_MIN,
                        "share_later_than": [round(float((df.lag_s > w * 60).mean()), 5) for w in WATERMARKS_MIN]})
    cdf.to_csv(OUT / "s6_lag_cdf.csv", index=False)
    sample = df[df.lag_s >= 0].sample(min(a.sample, int((df.lag_s >= 0).sum())), random_state=a.seed)
    sample[["lag_s"]].round(0).astype(int).to_csv(OUT / "s6_lag_sample.csv", index=False)
    print(f"messages {len(df)} from {df.ingest_time.min()} to {df.ingest_time.max()}")
    print(pd.DataFrame(rows).to_string(index=False))
    print(cdf.to_string(index=False))


if __name__ == "__main__":
    main()
