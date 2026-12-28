"""Speed layer: Kafka (measurements) -> Redis speed view + raw sink, with Spark Structured Streaming.

Reads   Kafka topic MEASUREMENTS_TOPIC (replayer.py or the live poller; JSON, see replayer.py)
        <conventions>  sensors whose stamps are NOT period ends (as views.py)
Writes  Redis (speed view, see SPEED VIEW below) and <raw> Parquet (raw sink: every parsed message,
        partitions ingest_date) for the batch layer to pick up later.
Two queries in one application, each with its own checkpoint (restart resumes from the last committed offsets).

Rules (the same definitions as the batch views, so S7 compares like with like)
  K1 valid      value not null, > SENTINEL_MAX and >= 0 (normalize N5 "ok"), and not a PM2.5 value >= the ceiling
                (views V9); the rest is counted, not averaged
  K2 hour label hour of (datetime - 1 s), or of datetime for sensors listed in <conventions> (views V2)
  K3 duplicates one record per (sensors_id, datetime) within the watermark (dropDuplicatesWithinWatermark)
  K4 late       watermark WATERMARK on the hour label: a record later than that is dropped by Spark and does
                not change a closed hour (counted per batch as `late_dropped` by the raw sink comparison, S6)
  K5 hourly     per hour, station, parameter: the mean of the sensors' means (views V3); the state keeps sum and
                count per sensor, and Redis gets the full aggregate of every changed group (update mode), so
                replaying a batch writes the same values (idempotent)
  K6 Redis down the micro-batch waits and retries until Redis answers; the query does not fail (S9)

SPEED VIEW (Redis)
  aq:h:<station>:<parameter>:<hour>  hash sensor -> "sum,count,max_ingest_ms"   expires after KEEP_HOURS
  aq:hours:<station>:<parameter>     sorted set of hours (score = epoch s)       trimmed to KEEP_HOURS
  aq:latest:<station>:<parameter>    hash: hour, value_1h, mean_24h, hours_24h, updated_ms, lag_ms
                                     value_1h = station mean of the newest hour; mean_24h = mean of the station
                                     hours in the 24 h ending with the newest hour (no minimum: a speed view)
  aq:stations                        set of "<station>:<parameter>" seen
  aq:batches                         list (newest first, 500 kept) of one JSON line per micro-batch:
                                     rows, groups, p50/p95 lag ms (write time - newest ingest_ts of the group)

Usage: spark-submit speed.py [--starting earliest|latest] [--watermark "2 hours"] [--trigger "5 seconds"]
       [--checkpoints DIR] [--raw URI] [--no-raw]
"""
import argparse
import json
import os
import time

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F
from pyspark.sql.types import DoubleType, LongType, StringType, StructField, StructType

import alerting as A
import normalize as N
import views as V

TOPIC = os.environ.get("MEASUREMENTS_TOPIC") or "openaq.measurements"
BOOTSTRAP = os.environ.get("KAFKA_BOOTSTRAP") or "kafka1:9092,kafka2:9092,kafka3:9092"
REDIS_URL = os.environ.get("REDIS_URL") or "redis://redis:6379/0"
RAW = f"s3a://{N.LANDING_BUCKET}/stream/openaq/"
CONVENTIONS = f"s3a://{N.LANDING_BUCKET}/openaq_meta/openaq_time_convention.csv"
KEEP_HOURS = 48
SCHEMA = StructType([StructField(c, t) for c, t in [
    ("station_id", LongType()), ("location_id", LongType()), ("sensors_id", LongType()),
    ("parameter", StringType()), ("units", StringType()), ("value", DoubleType()), ("lat", DoubleType()),
    ("lon", DoubleType()), ("country", StringType()), ("datetime", StringType()), ("ingest_ts", StringType()),
    ("source", StringType())]])


def parse(kafka: DataFrame) -> DataFrame:
    """Kafka rows -> typed measurement rows (+ topic position, for the raw sink)."""
    m = F.from_json(F.col("value").cast("string"), SCHEMA)
    return (kafka.select(m.alias("m"), "partition", "offset", F.col("timestamp").alias("kafka_ts"))
                 .select("m.*", "partition", "offset", "kafka_ts")
                 .withColumn("event_time", F.to_timestamp("datetime"))
                 .withColumn("ingest_time", F.to_timestamp("ingest_ts")))


def label(parsed: DataFrame, conventions: DataFrame) -> DataFrame:
    """K1, K2."""
    starts = F.col("_start_until").isNotNull() & (F.col("event_time") <= F.col("_start_until"))
    above = (F.col("parameter") == V.CHECKED) & (F.col("value") >= V.CEILING)  # V9
    return (parsed.where(F.col("value").isNotNull() & (F.col("value") > N.SENTINEL_MAX) & (F.col("value") >= 0)
                         & ~above & F.col("event_time").isNotNull() & F.col("sensors_id").isNotNull())
                  .join(F.broadcast(conventions), "sensors_id", "left")
                  .withColumn("label_time", F.when(starts, F.col("event_time"))
                              .otherwise(F.col("event_time") - F.expr("INTERVAL 1 SECOND")))
                  .drop("_start_until"))


def hourly_state(labelled: DataFrame, watermark: str) -> DataFrame:
    """K3-K5: sum, count, newest ingest per (station, parameter, hour, sensor)."""
    w = labelled.withWatermark("label_time", watermark)
    # a static frame (tests, a backfill) has no watermark state: a plain dropDuplicates is the same rule there
    deduped = (w.dropDuplicatesWithinWatermark(["sensors_id", "datetime"]) if labelled.isStreaming
               else w.dropDuplicates(["sensors_id", "datetime"]))
    return (deduped.groupBy(F.window("label_time", "1 hour").alias("w"), "station_id", "parameter", "units",
                             "sensors_id")
                    .agg(F.sum("value").alias("total"), F.count("*").alias("n"),
                         F.max("ingest_time").alias("newest_ingest"))
                    .select(F.col("w.start").alias("hour_start"), "station_id", "parameter", "units", "sensors_id",
                            "total", "n", "newest_ingest"))


def station_hours(fields: dict[str, str]) -> float | None:
    """Station mean of one hour from its sensor fields "sum,count,max_ingest_ms" (mean of sensor means)."""
    means = []
    for v in fields.values():
        total, n, _ = v.split(",")
        if int(n) > 0:
            means.append(float(total) / int(n))
    return sum(means) / len(means) if means else None


def latest(hours: dict[int, float | None]) -> dict:
    """aq:latest fields from {hour epoch s: station mean}: newest hour and the 24 h ending with it."""
    valid = {h: v for h, v in hours.items() if v is not None}
    if not valid:
        return {}
    newest = max(valid)
    window = [v for h, v in valid.items() if newest - 23 * 3600 <= h <= newest]
    return {"hour": newest, "value_1h": round(valid[newest], 4), "mean_24h": round(sum(window) / len(window), 4),
            "hours_24h": len(window)}


def to_redis(client, rows: list, batch_id: int, now_ms=lambda: int(time.time() * 1000),
             prefix: str = "aq") -> dict:
    """K5: write the changed groups, recompute aq:latest of the changed station-parameters."""
    if not rows:
        return {"batch": batch_id, "rows": 0}
    p = client.pipeline(transaction=False)
    touched, lags, written = set(), [], now_ms()
    for r in rows:
        hour = int(r["hour_start"].timestamp())
        sp = f"{r['station_id']}:{r['parameter']}"
        key = f"{prefix}:h:{sp}:{hour}"
        ingest_ms = int(r["newest_ingest"].timestamp() * 1000) if r["newest_ingest"] else 0
        p.hset(key, str(r["sensors_id"]), f"{r['total']!r},{r['n']},{ingest_ms}")
        p.expire(key, KEEP_HOURS * 3600)
        p.zadd(f"{prefix}:hours:{sp}", {str(hour): hour})
        p.sadd(f"{prefix}:stations", sp)
        touched.add(sp)
        if ingest_ms:
            lags.append(written - ingest_ms)
    p.execute()
    for sp in touched:
        hours = [int(h) for h in client.zrange(f"{prefix}:hours:{sp}", 0, -1)]
        if not hours:
            continue
        newest = max(hours)
        client.zremrangebyscore(f"{prefix}:hours:{sp}", 0, newest - KEEP_HOURS * 3600)
        keep = [h for h in hours if h > newest - 24 * 3600]
        q = client.pipeline(transaction=False)
        for h in keep:
            q.hgetall(f"{prefix}:h:{sp}:{h}")
        values = {h: station_hours({k.decode() if isinstance(k, bytes) else k: v.decode() if isinstance(v, bytes) else v
                                    for k, v in f.items()}) for h, f in zip(keep, q.execute()) if f}
        fields = latest(values)
        if fields:
            fields["updated_ms"] = written
            client.hset(f"{prefix}:latest:{sp}", mapping=fields)
    lags.sort()
    stats = {"batch": batch_id, "rows": len(rows), "groups": len(touched), "written_ms": written,
             "p50_lag_ms": lags[len(lags) // 2] if lags else None,
             "p95_lag_ms": lags[min(len(lags) - 1, int(0.95 * len(lags)))] if lags else None}
    client.lpush(f"{prefix}:batches", json.dumps(stats))
    client.ltrim(f"{prefix}:batches", 0, 499)
    return stats


def evaluate_alerts(client, prefix: str, hanoi: set[int], written_ms: int) -> list[dict]:
    """S8 (alerting.py A1-A5): process the Hanoi city hours not yet processed, raise each episode once.
    State (cursor, counters) and the set of raised episodes live in Redis, so a restart neither repeats
    nor skips an alert."""
    keys = [f"{s}:pm25" for s in sorted(hanoi)]
    p = client.pipeline(transaction=False)
    for k in keys:
        p.zrange(f"{prefix}:hours:{k}", 0, -1)
    hour_lists = p.execute()
    q = client.pipeline(transaction=False)
    wanted = [(k, int(h if isinstance(h, (int, str)) else h.decode())) for k, hs in zip(keys, hour_lists) for h in hs]
    for k, h in wanted:
        q.hgetall(f"{prefix}:h:{k}:{h}")
    per_station: dict[int, dict[int, float]] = {}
    for (k, h), f in zip(wanted, q.execute()):
        if f:
            v = station_hours({(a.decode() if isinstance(a, bytes) else a): (b.decode() if isinstance(b, bytes) else b)
                               for a, b in f.items()})
            per_station.setdefault(int(k.split(":")[0]), {})[h] = v
    city = A.city_hours(per_station)
    if not city:
        return []
    raw = client.hgetall(f"{prefix}:alert:state")
    state = {(a.decode() if isinstance(a, bytes) else a): int(b) for a, b in raw.items()}
    m = A.Episodes(state)
    newest = max(city)
    first = m.state["cursor"] + 3600 if m.state["cursor"] else min(city)
    raised = []
    for h in range(first, newest, 3600):  # A5: not the newest hour, it may still be filling
        a = m.step(h, A.mean_24h(city, h))
        if a and client.set(f"{prefix}:alert:sent:{a['start']}", 1, nx=True):
            a.update({"emitted_ms": written_ms, "newest_hour": newest})
            client.lpush(f"{prefix}:alerts", json.dumps(a))
            raised.append(a)
    client.hset(f"{prefix}:alert:state", mapping=m.state)
    return raised


def hanoi_stations(spark, views: str) -> set[int]:
    """Station ids inside the Hanoi box, from the batch stations view (empty if the view is missing)."""
    try:
        rows = spark.read.parquet(f"{views.rstrip('/')}/stations").select("station_id", "lat", "lon").collect()
    except Exception as e:  # a fresh store without views: no alerts, said in the log
        print(f"no stations view ({type(e).__name__}): Hanoi alerts off", flush=True)
        return set()
    return {r.station_id for r in rows if A.in_hanoi(r.lat, r.lon)}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--starting", default="earliest", help="Kafka startingOffsets for a fresh checkpoint")
    p.add_argument("--watermark", default="2 hours")
    p.add_argument("--trigger", default="5 seconds")
    p.add_argument("--max-offsets", type=int, default=200000, help="maxOffsetsPerTrigger")
    p.add_argument("--checkpoints", default="/checkpoints")
    p.add_argument("--conventions", default=CONVENTIONS)
    p.add_argument("--raw", help=f"raw sink path (default {RAW}; another --name: .../stream/<name>/)")
    p.add_argument("--no-raw", action="store_true", help="do not run the raw sink query")
    p.add_argument("--topic", default=TOPIC)
    p.add_argument("--prefix", default="aq", help="Redis key prefix (scenario runs use their own)")
    p.add_argument("--name", default="speed", help="query name = checkpoint subfolder")
    p.add_argument("--views", default=f"s3a://{N.CURATED_BUCKET}/views/", help="for the Hanoi station list (S8)")
    a = p.parse_args()

    import redis  # in the Spark image (Dockerfile)
    from views import read_conventions

    spark = N.session("aq-speed")
    spark.sparkContext.setLogLevel("WARN")
    spark.conf.set("spark.sql.shuffle.partitions", "6")  # = topic partitions; state is small
    kafka = (spark.readStream.format("kafka").option("kafka.bootstrap.servers", BOOTSTRAP)
             .option("subscribe", a.topic).option("startingOffsets", a.starting)
             .option("maxOffsetsPerTrigger", a.max_offsets).option("failOnDataLoss", "false").load())
    parsed = parse(kafka)
    state = hourly_state(label(parsed, read_conventions(spark, a.conventions)), a.watermark)
    client = redis.Redis.from_url(REDIS_URL)
    hanoi = hanoi_stations(spark, a.views)
    print(f"Hanoi alert stations: {len(hanoi)}", flush=True)

    def sink(df: DataFrame, batch_id: int) -> None:
        """K6 serving down (S9): a Redis error does not fail the query; the batch is retried every 5 s until
        Redis answers. Spark commits the batch only when this returns, so nothing is skipped, and rewriting
        a batch gives the same values (K5), so a half-written batch is harmless."""
        rows, down = df.collect(), 0
        while True:
            try:
                stats = to_redis(client, rows, batch_id, prefix=a.prefix)
                if hanoi and stats.get("rows"):
                    stats["alerts"] = len(evaluate_alerts(client, a.prefix, hanoi, stats["written_ms"]))
                break
            except (redis.ConnectionError, redis.TimeoutError) as e:
                if down % 12 == 0:
                    print(f"SPEED_REDIS_DOWN batch {batch_id}: {type(e).__name__}, retrying every 5 s", flush=True)
                down += 1
                time.sleep(5)
        if down:
            stats["redis_down_s"] = down * 5
        print("SPEED_BATCH " + json.dumps(stats), flush=True)

    q = (state.writeStream.outputMode("update").foreachBatch(sink).trigger(processingTime=a.trigger)
         .option("checkpointLocation", f"{a.checkpoints.rstrip('/')}/{a.name}").queryName(a.name).start())
    if a.raw is None:
        a.raw = RAW if a.name == "speed" else f"s3a://{N.LANDING_BUCKET}/stream/{a.name}/"
    raw_name = "raw" if a.name == "speed" else f"{a.name}-raw"  # "raw": the live checkpoint from before --name
    if not a.no_raw:
        (parsed.withColumn("ingest_date", F.to_date("ingest_time")).writeStream.format("parquet")
         .partitionBy("ingest_date").option("path", a.raw)
         .option("checkpointLocation", f"{a.checkpoints.rstrip('/')}/{raw_name}").trigger(processingTime="1 minute")
         .queryName(raw_name).start())
    spark.streams.awaitAnyTermination()
    q.stop()


if __name__ == "__main__":
    main()
