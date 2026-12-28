"""Replayer: curated measurements (the master data, already clean) -> Kafka, in event-time order, at N x speed.

Stands in for the live poller when there is no live data to test with (S2 throughput, S3 broker loss,
S5 restart, S6 late data, S7 speed vs batch): the same message format, so the speed layer cannot tell them
apart, except by `source`.

Reads    <curated>/country=*/year=*/month=*/   (normalize.py), only qc_flag "ok" rows unless --all-flags
Writes   topic TOPIC, key = station_id (one station -> one partition -> its order is kept), value = JSON:
           station_id, location_id, sensors_id, parameter, units, value, lat, lon, country,
           datetime    period end as in the archive (UTC, ISO), the event time
           ingest_ts   wall-clock time the message was produced (UTC, ISO, ms)
           source      "replay"
Rules
  P1 order      messages leave in event-time order, paced: replay clock = start + (wall - wall0) x speed;
                speed 0 = as fast as possible
  P2 late       a share --late-share of the records is held back by a random delay (exponential, mean
                --late-mean-min) after its event time: the speed layer's watermark sees them late. This is a
                stand-in; --late-from-csv delays EVERY record by a delay drawn from measured delays (S6: the
                poller's ingest_ts - datetime, reports/platform/s6_lag_sample.csv)
  P3 duplicates a share --dup-share is sent twice (second copy after a random delay, same content, new
                ingest_ts), as a poller that fetches the same measurement again
  P4 delivery   acks=all, idempotent producer: a broker loss does not lose or duplicate an accepted message;
                every message is counted as delivered or failed by its delivery report
Prints one JSON line starting with REPLAY_STATS (sent, delivered, failed, per partition).

Usage: python replayer.py --from 2024-01-01T00:00 --to 2024-01-02T00:00 [--countries VN] [--speed 3600]
       [--late-share 0.05 --late-mean-min 60] [--dup-share 0.02] [--seed 1] [--limit N]
"""
import argparse
import heapq
import json
import os
import random
import signal
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

TOPIC = os.environ.get("MEASUREMENTS_TOPIC") or "openaq.measurements"
CURATED_BUCKET = os.environ.get("CURATED_BUCKET") or "curated"
FIELDS = ["station_id", "location_id", "sensors_id", "parameter", "units", "value", "lat", "lon", "country"]


def months(first: datetime, last: datetime) -> set[tuple[int, int]]:
    """(year, month) partitions that can hold rows of [first, last): curated partitions follow the landing
    file (local day), so one day either side is included."""
    out, d = set(), (first - timedelta(days=1)).date().replace(day=1)
    end = (last + timedelta(days=1)).date()
    while d <= end:
        out.add((d.year, d.month))
        d = (d.replace(day=28) + timedelta(days=4)).replace(day=1)
    return out


def read_curated(first: datetime, last: datetime, countries: list[str] | None, all_flags: bool) -> pd.DataFrame:
    import pyarrow.compute as pc
    import pyarrow.dataset as ds
    from pyarrow import fs

    endpoint = os.environ.get("S3_ENDPOINT")
    if not endpoint:
        raise SystemExit("S3_ENDPOINT not set: run with --env-file .env.r2")
    s3 = fs.S3FileSystem(access_key=os.environ.get("S3_ACCESS_KEY"), secret_key=os.environ.get("S3_SECRET_KEY"),
                         endpoint_override=endpoint.split("://", 1)[1], scheme=endpoint.split("://", 1)[0],
                         region=os.environ.get("S3_REGION") or "us-east-1")
    data = ds.dataset(f"{CURATED_BUCKET}/openaq", filesystem=s3, format="parquet", partitioning="hive")
    part = None
    for y, m in months(first, last):
        cond = (pc.field("year") == y) & (pc.field("month") == m)
        part = cond if part is None else part | cond
    # Spark stores ts_utc without a time zone (instants in UTC): compare with naive UTC values
    lo, hi = (pd.Timestamp(d).tz_convert("UTC").tz_localize(None) for d in (first, last))
    flt = part & (pc.field("ts_utc") >= lo) & (pc.field("ts_utc") < hi)
    if countries:
        flt = flt & pc.field("country").isin(countries)
    if not all_flags:
        flt = flt & (pc.field("qc_flag") == "ok")
    df = data.to_table(columns=[*FIELDS, "ts_utc"], filter=flt).to_pandas()
    df["ts_utc"] = df["ts_utc"].dt.tz_localize("UTC")
    return df


def schedule(df: pd.DataFrame, late_share: float, late_mean_min: float, dup_share: float, seed: int,
             lags: list[float] | None = None):
    """P1-P3: [(emit_time, seq, row index, kind)] in emission order; kind is on_time | late | dup.
    lags (seconds, e.g. measured by S6) replaces P2: every record is delayed by a delay drawn from them."""
    rng = random.Random(seed)
    heap = []
    for seq, (i, ts) in enumerate(zip(df.index, df["ts_utc"])):
        t = ts.to_pydatetime()
        if lags:
            heap.append((t + timedelta(seconds=rng.choice(lags)), seq, i, "late"))
        elif rng.random() < late_share:
            heap.append((t + timedelta(minutes=rng.expovariate(1 / late_mean_min)), seq, i, "late"))
        else:
            heap.append((t, seq, i, "on_time"))
        if rng.random() < dup_share:
            heap.append((t + timedelta(minutes=rng.uniform(1, 60)), seq, i, "dup"))
    heapq.heapify(heap)
    return [heapq.heappop(heap) for _ in range(len(heap))]


def message(row: pd.Series, ingest: datetime) -> bytes:
    body = {k: (None if pd.isna(row[k]) else row[k].item() if hasattr(row[k], "item") else row[k]) for k in FIELDS}
    body["datetime"] = row["ts_utc"].strftime("%Y-%m-%dT%H:%M:%SZ")
    body["ingest_ts"] = ingest.strftime("%Y-%m-%dT%H:%M:%S.") + f"{ingest.microsecond // 1000:03d}Z"
    body["source"] = "replay"
    return json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def producer(bootstrap: str):
    from confluent_kafka import Producer  # imported here so the pure functions are testable without it
    return Producer({"bootstrap.servers": bootstrap, "acks": "all", "enable.idempotence": True,
                     "linger.ms": 20, "compression.type": "lz4", "client.id": "aqp-replayer",
                     "delivery.timeout.ms": 120000})


def replay(prod, df: pd.DataFrame, plan, speed: float, topic: str = TOPIC, stop=lambda: False,
           clock=time.monotonic, sleep=time.sleep, now=lambda: datetime.now(timezone.utc)) -> dict:
    stats = {"sent": 0, "delivered": 0, "failed": 0, "on_time": 0, "late": 0, "dup": 0, "partitions": {}}

    def report(err, msg):
        if err is not None:
            stats["failed"] += 1
            return
        stats["delivered"] += 1
        p = str(msg.partition())
        stats["partitions"][p] = stats["partitions"].get(p, 0) + 1

    if not plan:
        return stats
    start, wall0 = plan[0][0], clock()
    for emit, _, i, kind in plan:
        if stop():
            break
        if speed > 0:
            wait = (emit - start).total_seconds() / speed - (clock() - wall0)
            if wait > 0:
                prod.poll(0)
                sleep(wait)
        row = df.loc[i]
        while True:
            try:
                prod.produce(topic, key=str(int(row["station_id"])).encode(), value=message(row, now()),
                             on_delivery=report)
                break
            except BufferError:  # local queue full: let deliveries drain
                prod.poll(0.5)
        stats["sent"] += 1
        stats[kind] += 1
        prod.poll(0)
    prod.flush(120)
    return stats


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--from", dest="first", required=True, type=datetime.fromisoformat, help="UTC, e.g. 2024-01-01T00:00")
    p.add_argument("--to", dest="last", required=True, type=datetime.fromisoformat, help="UTC, excluded")
    p.add_argument("--countries", help="e.g. VN,TH (default: all)")
    p.add_argument("--speed", type=float, default=0, help="event seconds per wall second; 0 = as fast as possible")
    p.add_argument("--late-share", type=float, default=0.0)
    p.add_argument("--late-mean-min", type=float, default=60.0)
    p.add_argument("--dup-share", type=float, default=0.0)
    p.add_argument("--late-from-csv", type=Path, help="CSV with a column lag_s: measured delays, replaces --late-share")
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--limit", type=int, help="replay at most N records (after scheduling)")
    p.add_argument("--all-flags", action="store_true", help="also replay rows whose qc_flag is not ok")
    p.add_argument("--topic", default=TOPIC, help="scenario runs use openaq.replay: old event times next to live "
                                                  "ones would be behind the live speed layer's watermark")
    a = p.parse_args()
    first, last = (d.replace(tzinfo=timezone.utc) for d in (a.first, a.last))
    t = time.time()
    df = read_curated(first, last, a.countries.split(",") if a.countries else None, a.all_flags)
    df = df.sort_values(["ts_utc", "station_id", "sensors_id"], kind="stable").reset_index(drop=True)
    read_s = time.time() - t
    lags = pd.read_csv(a.late_from_csv)["lag_s"].tolist() if a.late_from_csv else None
    plan = schedule(df, a.late_share, a.late_mean_min, a.dup_share, a.seed, lags)[: a.limit]
    stopping = []
    signal.signal(signal.SIGTERM, lambda *_: stopping.append(1))
    t = time.time()
    stats = replay(producer(os.environ.get("KAFKA_BOOTSTRAP") or "kafka1:9092"), df, plan, a.speed, topic=a.topic,
                   stop=lambda: bool(stopping))
    wall = time.time() - t
    stats.update({"from": first.isoformat(), "to": last.isoformat(), "countries": a.countries or "all",
                  "rows": len(df), "read_seconds": round(read_s, 1), "replay_seconds": round(wall, 1),
                  "events_per_s": round(stats["sent"] / wall, 1) if wall else None, "speed": a.speed,
                  "late_model": (f"measured delays from {a.late_from_csv.name} ({len(lags)} values)" if lags
                                 else f"exponential mean {a.late_mean_min} min (stand-in)"),
                  "late_share": a.late_share, "dup_share": a.dup_share, "seed": a.seed, "topic": a.topic,
                  "stopped": bool(stopping)})
    print("REPLAY_STATS " + json.dumps(stats))
    sys.exit(0 if stats["failed"] == 0 and stats["delivered"] == stats["sent"] else 1)


if __name__ == "__main__":
    main()
