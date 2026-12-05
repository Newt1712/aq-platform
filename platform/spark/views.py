"""Batch layer, step 2: curated (clean Parquet) -> batch views, recomputed in full from curated every run.

Reads   <curated>/country=*/year=*/month=*/      one row = sensor x timestamp (normalize.py)
        <conventions>  CSV location_id,sensors_id,label,until_archive_utc,...: sensors whose stamps are
                       NOT period ends (same file as the DS side, data/external/openaq_time_convention.csv)
Writes  <views>/<name>/... Parquet, one file per partition:
  hourly    station_id x parameter x units x UTC hour      partitions country/year/month (UTC)
  daily     station_id x parameter x units x local date    partitions country/year (local)
  coverage  station_id x parameter x units x local month   partition country
  monthly   country x parameter x units x local month      partition country
  stations  station_id                                     partition country

Rules
  V1 valid      only qc_flag == "ok" rows are averaged (N5); deeper QC belongs to the consumers
  V2 hour label OpenAQ's `datetime` is the END of the measurement period, so the hour a record belongs to is
                the hour that contains (ts_utc - 1 s): 10:00 -> 09:00-10:00, 10:05 -> 10:00-11:00, whatever
                the sensor's interval. Sensors listed in <conventions> with label "start" carry the START up
                to until_archive_utc: their hour is the hour of ts_utc. hour_start = start of the hour (UTC)
  V3 hourly     mean per sensor and hour first, then the mean of the sensors of the station: a sensor that
                repeats a period (as at a label change) is not counted twice, a 5-minute sensor counts once
  V4 local day  calendar date of hour_start in the country's time zone (TZ; all N1 countries are UTC+7)
  V5 valid day  value = mean of the hourly values if the day has >= MIN_HOURS hours, else null (the row
                stays, so coverage can count it). Same rule as the DS side (transform/daily.py D3)
  V6 coverage   per station, parameter and local month: days with any hour, valid days, share of the
                month's days that are valid
  V7 monthly    per country: mean of the valid station-days, number of stations and station-days
  V8 stations   per station: latest name and position, first and last record, parameters, how many
                location_ids the archive used for it (normalize N6)

Idempotent: every view is rebuilt from curated; rerunning on the same curated gives the same rows
(--verify prints rows and an order-independent checksum per view).

Usage: spark-submit views.py [--curated URI] [--conventions URI] [--views URI] [--verify]
"""
import argparse
import json

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F

import normalize as N

VIEWS = f"s3a://{N.CURATED_BUCKET}/views/"
CONVENTIONS = f"s3a://{N.LANDING_BUCKET}/openaq_meta/openaq_time_convention.csv"
MIN_HOURS = 18
TZ = {"VN": "Asia/Ho_Chi_Minh", "LA": "Asia/Vientiane", "KH": "Asia/Phnom_Penh", "TH": "Asia/Bangkok"}
PARTITIONS = {"hourly": ["country", "year", "month"], "daily": ["country", "year"], "coverage": ["country"],
              "monthly": ["country"], "stations": ["country"]}
SORT = {"hourly": ["station_id", "parameter", "units", "hour_start"],
        "daily": ["station_id", "parameter", "units", "date"],
        "coverage": ["station_id", "parameter", "units", "month_start"],
        "monthly": ["parameter", "units", "month_start"], "stations": ["station_id"]}


def read_conventions(spark: SparkSession, path: str) -> DataFrame:
    c = spark.read.option("header", "true").csv(path)
    return (c.where(F.col("label") == "start")
             .select(F.col("sensors_id").cast("long").alias("sensors_id"),
                     F.to_timestamp("until_archive_utc").alias("_start_until")))


def hour_label(curated: DataFrame, conventions: DataFrame) -> DataFrame:
    """V1, V2: valid rows with hour_start."""
    starts = (F.col("_start_until").isNotNull() & (F.col("ts_utc") <= F.col("_start_until")))
    return (curated.where(F.col("qc_flag") == "ok")
                   .join(F.broadcast(conventions), "sensors_id", "left")
                   .withColumn("hour_start", F.when(starts, F.date_trunc("hour", "ts_utc"))
                               .otherwise(F.date_trunc("hour", F.col("ts_utc") - F.expr("INTERVAL 1 SECOND"))))
                   .drop("_start_until"))


def hourly(labelled: DataFrame) -> DataFrame:
    """V3."""
    keys = ["country", "station_id", "parameter", "units", "hour_start"]
    per_sensor = (labelled.groupBy(*keys, "sensors_id")
                  .agg(F.avg(F.col("value").cast("decimal(24,6)")).alias("v"), F.count("*").alias("n")))
    return (per_sensor.groupBy(*keys)
            .agg(F.avg("v").cast("double").alias("value"), F.count("*").alias("n_sensors"),
                 F.sum("n").alias("n_records"))
            .withColumn("year", F.year("hour_start")).withColumn("month", F.month("hour_start")))


def local_tz() -> F.Column:
    tz = F.create_map(*[x for k, v in TZ.items() for x in (F.lit(k), F.lit(v))])
    return F.coalesce(tz[F.col("country")], F.lit("UTC"))


def daily(hourly_view: DataFrame) -> DataFrame:
    """V4, V5."""
    d = hourly_view.withColumn("date", F.to_date(F.from_utc_timestamp("hour_start", local_tz())))
    return (d.groupBy("country", "station_id", "parameter", "units", "date")
             .agg(F.count("*").alias("n_hours"), F.avg(F.col("value").cast("decimal(24,6)")).alias("_mean"))
             .withColumn("value", F.when(F.col("n_hours") >= MIN_HOURS, F.col("_mean").cast("double")))
             .drop("_mean").withColumn("year", F.year("date")))


def coverage(daily_view: DataFrame) -> DataFrame:
    """V6."""
    m = daily_view.withColumn("month_start", F.trunc("date", "month"))
    return (m.groupBy("country", "station_id", "parameter", "units", "month_start")
             .agg(F.count("*").alias("days_with_data"), F.count("value").alias("valid_days"),
                  F.sum("n_hours").alias("hours"))
             .withColumn("days_in_month", F.dayofmonth(F.last_day("month_start")))
             .withColumn("valid_share", F.round(F.col("valid_days") / F.col("days_in_month"), 4)))


def monthly(daily_view: DataFrame) -> DataFrame:
    """V7."""
    m = daily_view.where(F.col("value").isNotNull()).withColumn("month_start", F.trunc("date", "month"))
    return (m.groupBy("country", "parameter", "units", "month_start")
             .agg(F.avg(F.col("value").cast("decimal(24,6)")).cast("double").alias("value"),
                  F.count_distinct("station_id").alias("stations"), F.count("*").alias("station_days")))


def stations(curated: DataFrame) -> DataFrame:
    """V8 (all rows, whatever their qc_flag: a station exists even when its values are not valid)."""
    last = F.struct("ts_utc", "location", "lat", "lon")
    s = (curated.groupBy("country", "station_id")
         .agg(F.max(last).alias("_last"), F.min("ts_utc").alias("first_utc"), F.max("ts_utc").alias("last_utc"),
              F.array_sort(F.collect_set("parameter")).alias("parameters"),
              F.count_distinct("location_id").alias("location_ids"), F.count("*").alias("rows")))
    return s.select("country", "station_id", F.col("_last.location").alias("name"), F.col("_last.lat").alias("lat"),
                    F.col("_last.lon").alias("lon"), "first_utc", "last_utc", "parameters", "location_ids", "rows")


def build(curated: DataFrame, conventions: DataFrame) -> dict[str, DataFrame]:
    h = hourly(hour_label(curated, conventions)).persist()
    d = daily(h).persist()
    return {"hourly": h, "daily": d, "coverage": coverage(d), "monthly": monthly(d), "stations": stations(curated)}


def write(name: str, df: DataFrame, views: str) -> None:
    """One file per partition, rows sorted; replaces the partitions present (as normalize.write)."""
    parts = PARTITIONS[name]
    w = df.repartition(*parts).sortWithinPartitions(*parts, *SORT[name]).write.partitionBy(*parts)
    uri = f"{views.rstrip('/')}/{name}"
    w.mode("append" if uri.startswith("s3a://") else "overwrite").parquet(uri)


def checksum(df: DataFrame) -> dict:
    cols = sorted(df.columns)
    h = F.xxhash64(*[F.col(c) for c in cols]).cast("decimal(38,0)")
    r = df.agg(F.count("*").alias("rows"), F.sum(h).cast("string").alias("checksum")).first()
    return {"rows": r["rows"], "checksum": r["checksum"]}


def run(spark: SparkSession, curated: str, conventions: str, views: str, verify: bool) -> dict:
    built = build(spark.read.parquet(curated), read_conventions(spark, conventions))
    stats = {}
    for name, df in built.items():
        write(name, df, views)
        stats[name] = {}
    for df in built.values():
        df.unpersist()
    if verify:
        for name in built:
            stats[name] = checksum(spark.read.parquet(f"{views.rstrip('/')}/{name}"))
    return stats


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--curated", default=N.CURATED)
    p.add_argument("--conventions", default=CONVENTIONS)
    p.add_argument("--views", default=VIEWS)
    p.add_argument("--verify", action="store_true", help="read back: rows and checksum per view")
    a = p.parse_args()
    spark = N.session("aq-views")
    spark.sparkContext.setLogLevel("WARN")
    stats = run(spark, a.curated, a.conventions, a.views, a.verify)
    print("VIEWS_STATS " + json.dumps({"min_hours": MIN_HOURS, **stats}))
    spark.stop()


if __name__ == "__main__":
    main()
