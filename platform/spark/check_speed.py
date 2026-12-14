"""Check the speed layer against the batch layer (S5 restart, S7 speed vs batch).

  1. every station-hour of the speed view (Redis) whose hour is in [--from, --to) vs the batch hourly view:
     equal (|diff| <= 1e-6), different (split by record count: fewer in speed = records the stream dropped as
     too late), only in speed; hours only in batch, for station-parameters the stream carried (keep windows
     shorter than the 48 h Redis keeps per station, else this counts trimmed hours too)
  2. raw sink: rows and distinct Kafka positions (partition, offset): equal = every message written once,
     across restarts (the file sink is exactly-once)
Prints one JSON line starting with CHECK_SPEED.

Usage: spark-submit check_speed.py --from 2025-03-22T00:00 --to 2025-03-29T00:00
"""
import argparse
import json
from datetime import datetime, timedelta, timezone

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
    # hours [from, to - 1 h): the last hour of a window is incomplete in a replay of [from, to), because its
    # period-end record is stamped `to` itself (V2), and between() would also take the hour starting at `to`
    lo, hi = (int(d.replace(tzinfo=timezone.utc).timestamp()) for d in (a.first, a.last))
    hi -= 3600
    speed, speed_n = {}, {}
    for sp in r.smembers(f"{a.prefix}:stations"):
        st, par = sp.split(":")
        for h in r.zrangebyscore(f"{a.prefix}:hours:{sp}", lo, hi - 1):
            fields = r.hgetall(f"{a.prefix}:h:{sp}:{h}")
            v = S.station_hours(fields)
            if v is not None:
                speed[(int(st), par, int(h))] = v
                speed_n[(int(st), par, int(h))] = sum(int(x.split(",")[1]) for x in fields.values())
    spark = N.session("aq-check-speed")
    spark.sparkContext.setLogLevel("WARN")
    b = (spark.read.parquet(f"{a.views.rstrip('/')}/hourly").where((F.col("hour_start") >= a.first)
                                                                     & (F.col("hour_start") < a.last - timedelta(hours=1)))
         .select("station_id", "parameter", "hour_start", "value", "n_records").collect())
    batch = {(x.station_id, x.parameter, int(x.hour_start.replace(tzinfo=timezone.utc).timestamp())): x.value
             for x in b}
    batch_n = {(x.station_id, x.parameter, int(x.hour_start.replace(tzinfo=timezone.utc).timestamp())): x.n_records
               for x in b}
    seen = {(k[0], k[1]) for k in speed}  # station-parameters the stream carried
    only_batch = [k for k in batch if (k[0], k[1]) in seen and k not in speed]
    both = [k for k in speed if k in batch]
    diff = [k for k in both if abs(speed[k] - batch[k]) > 1e-6]
    raw = spark.read.parquet(a.raw).agg(F.count("*").alias("rows"),
                                        F.count_distinct("partition", "offset").alias("positions")).first()
    out = {"from": a.first.isoformat(), "to": a.last.isoformat(), "speed_hours": len(speed), "equal": len(both) - len(diff),
           "different": len(diff), "only_speed": len(speed) - len(both),
           "max_abs_diff": max((abs(speed[k] - batch[k]) for k in both), default=0.0),
           # causes: fewer records in speed = records dropped (late beyond the watermark); same count = other
           "different_fewer_records": sum(speed_n[k] < batch_n[k] for k in diff),
           "different_same_records": sum(speed_n[k] == batch_n[k] for k in diff),
           "different_more_records": sum(speed_n[k] > batch_n[k] for k in diff),
           "only_batch_hours": len(only_batch),
           # records the stream counted vs records the batch has, over the station-hours it should have seen
           "records_speed": sum(speed_n.values()),
           "records_batch": sum(batch_n[k] for k in [*both, *only_batch]),
           "mean_abs_pct_diff": round(100 * sum(abs(speed[k] - batch[k]) / batch[k] for k in diff if batch[k])
                                      / len(both), 4) if both else None,
           "raw_rows": raw["rows"], "raw_positions": raw["positions"],
           "examples_different": [[*k, speed[k], batch[k]] for k in diff[:5]]}
    print("CHECK_SPEED " + json.dumps(out))
    spark.stop()


if __name__ == "__main__":
    main()
