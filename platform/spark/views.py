"""Batch layer, step 2: curated (clean Parquet) -> batch views, recomputed in full from curated every run.

Reads   <curated>/country=*/year=*/month=*/      one row = sensor x timestamp (normalize.py)
        <conventions>  CSV location_id,sensors_id,label,until_archive_utc,...: sensors whose stamps are
                       NOT period ends (same file as the DS side, data/external/openaq_time_convention.csv)
        <stream>       only with --stream: the speed layer's raw sink, Parquet, one row per Kafka message (speed.py)
Writes  <views>/<name>/... Parquet, one file per partition:
  hourly    station_id x parameter x units x UTC hour      partitions country/year/month (UTC)
  daily     station_id x parameter x units x local date    partitions country/year (local)
  coverage  station_id x parameter x units x local month   partition country
  monthly   country x parameter x units x local month      partition country
  stations  station_id                                     partition country
  latest    station_id x parameter x units                 partition country

Rules
  V1 valid      only qc_flag == "ok" rows are averaged (N5); deeper QC belongs to the consumers
  V2 hour label OpenAQ's `datetime` is the END of the measurement period, so the hour a record belongs to is
                the hour that contains (ts_utc - 1 s): 10:00 -> 09:00-10:00, 10:05 -> 10:00-11:00, whatever
                the sensor's interval. Sensors listed in <conventions> with label "start" carry the START up
                to until_archive_utc: their hour is the hour of ts_utc. hour_start = start of the hour (UTC)
  V3 hourly     mean per sensor and hour first, then the mean of the sensors of the station: a sensor that
                repeats a period (as at a label change) is not counted twice, a 5-minute sensor counts once
  V4 local day  calendar date of hour_start in the country's time zone (TZ; a country without one stops the
                job). India is UTC+5:30: the hour 18:00-19:00 UTC straddles local midnight and goes to the day
                it starts in
  V5 valid day  value = mean of the hourly values if the day has >= MIN_HOURS hours, else null (the row
                stays, so coverage can count it). Same rule as the DS side (transform/daily.py D3)
  V6 coverage   per station, parameter and local month: days with any hour, valid days, share of the
                month's days that are valid
  V7 monthly    per country: mean of the valid station-days, number of stations and station-days
  V8 stations   per station: latest name and position, first and last record, parameters, how many
                location_ids the archive used for it (normalize N6)
  V9 ceiling    a PM2.5 record >= CEILING µg/m³ is not a measurement and is not averaged: 985 is the
                out-of-range value of a reference monitor, values near 1,670 and 3,333 are saturated low-cost
                sensors (found 2026-12-23: 4,710 of 9,954,412 PM2.5 station-hours in N1). Other parameters keep
                their values (no evidence for them; PM10 can be that high in dust)
  V10 stuck     a PM2.5 day whose hours all have the same value is a stuck sensor, not air: value null, the row
                stays (as V5). N1 2026-12-23: 1,144 such days, most of them at 0
  V11 garbage   whatever the parameter, a record >= GARBAGE or equal to a code in CODES is not a measurement
                and is not averaged. India 2026-12-29: 10,676 of 268,551,934 rows, up to 9.5e30, with the
                out-of-range codes 99999.01 and 9999.9; none in the other seven places. The highest real
                readings kept are CO near 78,000 µg/m³ and particle counts up to 65,535

  V12 latest    per station, parameter and unit: the newest hour of the hourly view and its value. The dashboard's
                Now page needs only this row; without the view it had to read months of the hourly view
  V13 stream    with --stream, the live measurements of the raw sink that curated does not hold are added before
                the views are built. Only messages of the poller (a replayed one is not a measurement of today),
                measured at most MAX_AGE_HOURS before they were fetched (as poller L7), of a station curated
                knows (its name and country come from curated), one per (sensors_id, ts_utc), with the same
                unit spelling and qc_flag as the archive (N2, N5). Where curated has the same key, curated wins,
                so a later archive load replaces the live copy. curated itself is not written

Idempotent: every view is rebuilt from curated; rerunning on the same curated (and, with --stream, the same raw
sink) gives the same rows (--verify prints rows and an order-independent checksum per view).
Use --stream on every run or on none: a run without it replaces the partitions curated has with archive rows
only, and a partition that only the stream had (a month after the last archive load) stays as it was.

--countries rebuilds only the partitions of those countries (every view is partitioned by country).
--latest-only builds only `latest`, from the hourly view already in <views> (curated is not read).

Usage: spark-submit views.py [--countries IN,KR] [--curated URI] [--conventions URI] [--views URI] [--stream [URI]]
       [--latest-only] [--verify]
"""
import argparse
import json

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F

import normalize as N

VIEWS = f"s3a://{N.CURATED_BUCKET}/views/"
CONVENTIONS = f"s3a://{N.LANDING_BUCKET}/openaq_meta/openaq_time_convention.csv"
STREAM = f"s3a://{N.LANDING_BUCKET}/stream/openaq/"  # the raw sink of speed.py (speed.RAW)
MAX_AGE_HOURS = 48  # V13, as the poller's --max-age-hours
MIN_HOURS = 18
CEILING = 985.0
CHECKED = "pm25"  # parameter that V9 and V10 apply to
GARBAGE = 99999.0
CODES = (9999.9,)
TZ = {"VN": "Asia/Ho_Chi_Minh", "LA": "Asia/Vientiane", "KH": "Asia/Phnom_Penh", "TH": "Asia/Bangkok",
      "IN": "Asia/Kolkata", "KR": "Asia/Seoul", "TW": "Asia/Taipei", "HK": "Asia/Hong_Kong"}
CORE = ("VN", "LA", "KH", "TH")  # countries inside the FIRMS box: the fire and forecast jobs use only these
PARTITIONS = {"hourly": ["country", "year", "month"], "daily": ["country", "year"], "coverage": ["country"],
              "monthly": ["country"], "stations": ["country"], "latest": ["country"]}
SORT = {"hourly": ["station_id", "parameter", "units", "hour_start"],
        "daily": ["station_id", "parameter", "units", "date"],
        "coverage": ["station_id", "parameter", "units", "month_start"],
        "monthly": ["parameter", "units", "month_start"], "stations": ["station_id"],
        "latest": ["parameter", "station_id", "units"]}


def read_conventions(spark: SparkSession, path: str) -> DataFrame:
    c = spark.read.option("header", "true").csv(path)
    return (c.where(F.col("label") == "start")
             .select(F.col("sensors_id").cast("long").alias("sensors_id"),
                     F.to_timestamp("until_archive_utc").alias("_start_until")))


def hour_label(curated: DataFrame, conventions: DataFrame) -> DataFrame:
    """V1, V2, V9, V11: valid rows with hour_start."""
    starts = (F.col("_start_until").isNotNull() & (F.col("ts_utc") <= F.col("_start_until")))
    above = (F.col("parameter") == CHECKED) & (F.col("value") >= CEILING)
    garbage = (F.col("value") >= GARBAGE) | F.col("value").isin(*CODES)
    return (curated.where((F.col("qc_flag") == "ok") & ~above & ~garbage)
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
    """V4, V5, V10."""
    d = hourly_view.withColumn("date", F.to_date(F.from_utc_timestamp("hour_start", local_tz())))
    stuck = (F.col("parameter") == CHECKED) & (F.col("_lo") == F.col("_hi"))
    return (d.groupBy("country", "station_id", "parameter", "units", "date")
             .agg(F.count("*").alias("n_hours"), F.avg(F.col("value").cast("decimal(24,6)")).alias("_mean"),
                  F.min("value").alias("_lo"), F.max("value").alias("_hi"))
             .withColumn("value", F.when((F.col("n_hours") >= MIN_HOURS) & ~stuck, F.col("_mean").cast("double")))
             .drop("_mean", "_lo", "_hi").withColumn("year", F.year("date")))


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


def latest(hourly_view: DataFrame) -> DataFrame:
    """V12."""
    return (hourly_view.groupBy("country", "station_id", "parameter", "units")
            .agg(F.max(F.struct("hour_start", "value")).alias("_last"))
            .select("country", "station_id", "parameter", "units", "_last.hour_start", "_last.value"))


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
    return {"hourly": h, "daily": d, "coverage": coverage(d), "monthly": monthly(d), "latest": latest(h),
            "stations": stations(curated)}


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


def scope(df: DataFrame, countries: list[str] | None) -> DataFrame:
    return df.where(F.col("country").isin(list(countries))) if countries else df


def stream_rows(stream: DataFrame, curated: DataFrame) -> DataFrame:
    """V13: the raw sink's live measurements that curated does not hold, in curated's columns."""
    age = F.unix_timestamp(F.try_to_timestamp("ingest_ts")) - F.unix_timestamp(F.try_to_timestamp("datetime"))
    fresh = (stream.where((F.col("source") == "poller") & (age <= MAX_AGE_HOURS * 3600))
                   .select("station_id", "location_id", "sensors_id", "parameter", "units", "value", "lat", "lon",
                           "datetime"))
    known = (curated.where(F.col("country") != "unknown").groupBy("station_id")
             .agg(F.max(F.struct("ts_utc", "country", "location")).alias("_last"))
             .select("station_id", "_last.country", "_last.location"))
    rows = N.label(fresh, known).where(F.col("_keyed") & (F.col("country") != "unknown"))  # N1, N2, N5
    rows = N.dedupe(rows.withColumn("year", F.year("ts_utc")).withColumn("month", F.month("ts_utc")))  # N4
    since = rows.agg(F.min("ts_utc")).first()[0]  # only curated rows this recent can hold the same keys
    if since is not None:
        have = curated.where(F.col("ts_utc") >= F.lit(since)).select(N.KEY)
        rows = rows.join(have, N.KEY, "left_anti")
    return rows.select(N.COLUMNS)


def run(spark: SparkSession, curated: str, conventions: str, views: str, verify: bool,
        countries: list[str] | None = None, stream: str | None = None) -> dict:
    source = scope(spark.read.parquet(curated), countries)
    live = None
    if stream:  # V13
        live = stream_rows(spark.read.parquet(stream), source).persist()
        added = live.count()
        source = source.unionByName(live)
    no_tz = {r.country for r in source.select("country").distinct().collect()} - set(TZ) - {"unknown"}
    if no_tz:  # V4: a wrong day boundary would not show in any row count
        raise SystemExit(f"no time zone for {sorted(no_tz)}: add them to views.TZ")
    built = build(source, read_conventions(spark, conventions))
    stats = {}
    for name, df in built.items():
        write(name, df, views)
        stats[name] = {}
    for df in built.values():
        df.unpersist()
    if verify:
        for name in built:
            stats[name] = checksum(scope(spark.read.parquet(f"{views.rstrip('/')}/{name}"), countries))
    if live is not None:
        live.unpersist()
        stats["stream_rows"] = added
    return stats


def run_latest(spark: SparkSession, views: str, countries: list[str] | None = None) -> dict:
    write("latest", latest(scope(spark.read.parquet(f"{views.rstrip('/')}/hourly"), countries)), views)
    return {"latest": checksum(scope(spark.read.parquet(f"{views.rstrip('/')}/latest"), countries))}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--curated", default=N.CURATED)
    p.add_argument("--conventions", default=CONVENTIONS)
    p.add_argument("--views", default=VIEWS)
    p.add_argument("--countries", help="only these countries, e.g. IN,KR (default: all)")
    p.add_argument("--stream", nargs="?", const=STREAM,
                   help="add the live measurements of the raw sink that curated lacks (V13); no value: the live sink")
    p.add_argument("--latest-only", action="store_true", help="only `latest`, from the hourly view already written")
    p.add_argument("--verify", action="store_true", help="read back: rows and checksum per view")
    a = p.parse_args()
    if a.latest_only and a.stream:
        p.error("--latest-only reads the hourly view already written: --stream has no effect there")
    spark = N.session("aq-views")
    spark.sparkContext.setLogLevel("WARN")
    countries = a.countries.split(",") if a.countries else None
    stats = (run_latest(spark, a.views, countries) if a.latest_only else
             run(spark, a.curated, a.conventions, a.views, a.verify, countries, a.stream))
    print("VIEWS_STATS " + json.dumps({"min_hours": MIN_HOURS, **stats}))
    spark.stop()


if __name__ == "__main__":
    main()
