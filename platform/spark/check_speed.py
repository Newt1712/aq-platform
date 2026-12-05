"""Check the speed layer against the batch layer (S5 restart, S7 speed vs batch).

  1. every station-hour of the speed view (Redis) whose hour is in [--from, --to) vs the batch hourly view:
     equal (|diff| <= 1e-6), different, only in speed. Hours only in batch are not counted: Redis keeps 48 h
     per station, and a stream may not have seen every hour
  2. raw sink: rows and distinct Kafka positions (partition, offset): equal = every message written once,
     across restarts (the file sink is exactly-once)
Prints one JSON line starting with CHECK_SPEED.

Usage: spark-submit check_speed.py --from 2025-03-22T00:00 --to 2025-03-29T00:00
"""
import argparse
import json
from datetime import datetime, timezone

from pyspark.sql import functions as F

import normalize as N
import speed as S
import views as V


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--from", dest="first", required=True, type=datetime.fromisoformat)
    p.add_argument("--to", dest="last", required=True, type=datetime.fromisoformat)
    p.add_argument("--views", default=V.VIEWS)
    p.add_argument("--raw", default=S.RAW)
    p.add_argument("--prefix", default="aq", help="Redis key prefix of the speed instance")
    a = p.parse_args()
    import redis
    r = redis.Redis.from_url(S.REDIS_URL, decode_responses=True)
    lo, hi = (int(d.replace(tzinfo=timezone.utc).timestamp()) for d in (a.first, a.last))
    speed = {}
    for sp in r.smembers(f"{a.prefix}:stations"):
        st, par = sp.split(":")
        for h in r.zrangebyscore(f"{a.prefix}:hours:{sp}", lo, hi - 1):
            v = S.station_hours(r.hgetall(f"{a.prefix}:h:{sp}:{h}"))
            if v is not None:
                speed[(int(st), par, int(h))] = v
    spark = N.session("aq-check-speed")
    spark.sparkContext.setLogLevel("WARN")
    b = (spark.read.parquet(f"{a.views.rstrip('/')}/hourly").where(F.col("hour_start").between(a.first, a.last))
         .select("station_id", "parameter", "hour_start", "value").collect())
    batch = {(x.station_id, x.parameter, int(x.hour_start.replace(tzinfo=timezone.utc).timestamp())): x.value
             for x in b}
    both = [k for k in speed if k in batch]
    diff = [k for k in both if abs(speed[k] - batch[k]) > 1e-6]
    raw = spark.read.parquet(a.raw).agg(F.count("*").alias("rows"),
                                        F.count_distinct("partition", "offset").alias("positions")).first()
    out = {"from": a.first.isoformat(), "to": a.last.isoformat(), "speed_hours": len(speed), "equal": len(both) - len(diff),
           "different": len(diff), "only_speed": len(speed) - len(both),
           "max_abs_diff": max((abs(speed[k] - batch[k]) for k in both), default=0.0),
           "raw_rows": raw["rows"], "raw_positions": raw["positions"],
           "examples_different": [[*k, speed[k], batch[k]] for k in diff[:5]]}
    print("CHECK_SPEED " + json.dumps(out))
    spark.stop()


if __name__ == "__main__":
    main()
