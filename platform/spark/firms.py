"""Batch layer, FIRMS: landing (raw API answers, gzip CSV) -> curated active-fire events + daily coverage.

Reads   <landing>/firms/area/<sensor>/<SOURCE>_<first day>_<n>d.csv.gz   (platform/ingest/firms_landing.py)
Writes  <curated>/firms/events/year=*/month=*/       one row = one fire pixel detection, Parquet, one file per
                                                     partition (UTC month of the acquisition)
        <curated>/firms/coverage/                    one row = sensor x UTC day: detections, and the days the
                                                     satellite did not deliver

Rules
  FN1 time        acq_date + acq_time (HHMM UTC, the API drops leading zeros: "516" = 05:16) -> ts_utc
  FN2 confidence  one scale: VIIRS letters l / n / h and MODIS numbers (< 30 low, 30-79 nominal, >= 80 high, the
                  FIRMS definition) -> confidence_level low / nominal / high; the original stays in `confidence`
  FN3 duplicates  one row per (sensor, latitude, longitude, ts_utc, satellite); a standard-processing row wins over
                  a near-real-time one (version without "NRT")
  FN4 scope       coordinates inside the N1 box (the call box, so only a guard)
  FN5 outage      a day where VIIRS S-NPP has no detection while MODIS has some is a satellite outage, not zero
                  fires (checked 2026-11-24 for 2024-11-03..05, 2026-03-10..12, 2026-04-28..30): coverage.viirs_missing
Idempotent: partitions are rebuilt from landing; --verify prints rows and an order-independent checksum.

Usage: spark-submit firms.py [--landing URI] [--curated URI] [--verify]
"""
import argparse
import json

from pyspark.sql import DataFrame, SparkSession, Window
from pyspark.sql import functions as F

import normalize as N

BOX = {"lat": (5.0, 24.0), "lon": (97.0, 110.0)}
EVENTS = ["sensor", "satellite", "latitude", "longitude", "ts_utc", "acq_date", "confidence", "confidence_level",
          "brightness", "scan", "track", "frp", "daynight", "version", "year", "month"]


def read_sensor(spark: SparkSession, landing: str, sensor: str) -> DataFrame:
    path = f"{landing.rstrip('/')}/firms/area/{sensor}/"
    raw = spark.read.option("header", "true").option("inferSchema", "false").csv(path)
    bright = "bright_ti4" if sensor == "viirs-snpp" else "brightness"
    return (raw.withColumn("brightness", F.col(bright).cast("double"))
               .select(F.lit(sensor).alias("sensor"), "satellite", F.col("latitude").cast("double").alias("latitude"),
                       F.col("longitude").cast("double").alias("longitude"), "acq_date", "acq_time", "confidence",
                       "brightness", F.col("scan").cast("double").alias("scan"),
                       F.col("track").cast("double").alias("track"), F.col("frp").cast("double").alias("frp"),
                       "daynight", "version"))


def confidence_level(col: F.Column) -> F.Column:
    """FN2."""
    num = col.try_cast("int")
    return (F.when(col == "l", "low").when(col == "n", "nominal").when(col == "h", "high")
             .when(num < 30, "low").when(num < 80, "nominal").when(num >= 80, "high"))


def events(raw: DataFrame) -> DataFrame:
    """FN1-FN4."""
    t = (raw.withColumn("ts_utc", F.to_timestamp(F.concat_ws(" ", F.col("acq_date"),
                                                              F.lpad(F.col("acq_time"), 4, "0")), "yyyy-MM-dd HHmm"))
            .withColumn("confidence_level", confidence_level(F.col("confidence")))
            .withColumn("_nrt", F.col("version").contains("NRT").cast("int"))
            .where(F.col("ts_utc").isNotNull()
                   & F.col("latitude").between(*BOX["lat"]) & F.col("longitude").between(*BOX["lon"])))
    key = ["sensor", "latitude", "longitude", "ts_utc", "satellite"]
    w = F.row_number().over(Window.partitionBy(*key).orderBy("_nrt", "version", "frp", "brightness"))
    return (t.withColumn("_rn", w).where("_rn = 1").drop("_rn", "_nrt")
             .withColumn("acq_date", F.to_date("acq_date")).withColumn("year", F.year("ts_utc"))
             .withColumn("month", F.month("ts_utc")).select(*EVENTS))


def coverage(ev: DataFrame) -> DataFrame:
    """FN5: per UTC day."""
    d = (ev.withColumn("day", F.to_date("ts_utc"))
           .groupBy("day").pivot("sensor", ["viirs-snpp", "modis"]).agg(F.count("sensor"))
           .na.fill(0).withColumnRenamed("viirs-snpp", "n_viirs").withColumnRenamed("modis", "n_modis"))
    return d.withColumn("viirs_missing", (F.col("n_viirs") == 0) & (F.col("n_modis") > 0))


def checksum(df: DataFrame) -> dict:
    h = F.xxhash64(*[F.col(c) for c in sorted(df.columns)]).cast("decimal(38,0)")
    r = df.agg(F.count("*").alias("rows"), F.sum(h).cast("string").alias("checksum")).first()
    return {"rows": r["rows"], "checksum": r["checksum"]}


def run(spark: SparkSession, landing: str, curated: str, verify: bool) -> dict:
    raw = read_sensor(spark, landing, "viirs-snpp").unionByName(read_sensor(spark, landing, "modis"))
    ev = events(raw).persist()
    base = f"{curated.rstrip('/')}/firms"
    s3 = base.startswith("s3a://")
    ev.repartition("year", "month").sortWithinPartitions("year", "month", "sensor", "ts_utc", "latitude", "longitude") \
        .write.partitionBy("year", "month").mode("append" if s3 else "overwrite").parquet(f"{base}/events")
    coverage(ev).coalesce(1).sortWithinPartitions("day").write.mode("append" if s3 else "overwrite") \
        .parquet(f"{base}/coverage")
    stats = {}
    if verify:
        stats = {"events": checksum(spark.read.parquet(f"{base}/events")),
                 "coverage": checksum(spark.read.parquet(f"{base}/coverage"))}
    ev.unpersist()
    return stats


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--landing", default=N.LANDING.rsplit("/openaq/", 1)[0] + "/")
    p.add_argument("--curated", default=N.CURATED.rsplit("/openaq/", 1)[0] + "/")
    p.add_argument("--verify", action="store_true")
    a = p.parse_args()
    spark = N.session("aq-firms")
    spark.sparkContext.setLogLevel("WARN")
    print("FIRMS_STATS " + json.dumps(run(spark, a.landing, a.curated, a.verify)))
    spark.stop()


if __name__ == "__main__":
    main()
