"""S15 batch view: how many active-fire detections lie near each station, per local day.

Reads   <curated>/firms/events/, <curated>/firms/coverage/     (firms.py)
        <views>/stations/, <views>/daily/                      (views.py)
Writes  <views>/fire_exposure/   one row = station x local date of the daily PM2.5 view, partitioned by country

Rules
  X1 events    VIIRS S-NPP detections of confidence nominal or high (375 m pixels, fewer false alarms than MODIS);
               MODIS is not mixed in: the same fire would count twice
  X2 distance  haversine, exact (no grid approximation): a detection counts for a station within R km,
               R in {50, 100}. The join is bucketed by 1-degree cells (3 x 3 cells around the station) only to
               avoid comparing every pair; the distance filter decides
  X3 window    a detection on local day d counts for the station's days d and d + 1 (smoke arrives with a lag):
               fires_r50 / fires_r100 over the 48 h ending at the end of day D (local calendar days, TZ of the
               country as in views.py), frp_r100 = sum of fire radiative power within 100 km
  X4 outage    if the satellite delivered nothing on day D or D - 1 (coverage.viirs_missing) the exposure is NULL,
               not 0: no data is not "no fire"
  X6 scope     only countries inside the FIRMS box (views.CORE): elsewhere no detection was ever fetched, and X5
               would report that as 0 fires
  X5 zero      a station-day with no detection within R km (satellite delivered) has 0
Idempotent: rebuilt from its inputs; --verify prints rows and an order-independent checksum.

Not done: "upwind". It needs the wind at each station; only the Hanoi stations have weather data (DS side).

Usage: spark-submit fire_exposure.py [--from 2025-03-01] [--to 2025-04-01] [--views URI] [--verify]
"""
import argparse
import json

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F

import normalize as N
import views as V

RADII = (50, 100)
CELL = 1.0  # degrees; 1 degree of latitude = 111 km >= the largest radius
EARTH_KM = 6371.0088


def haversine_km(lat1, lon1, lat2, lon2) -> F.Column:
    """X2."""
    p1, p2 = F.radians(lat1), F.radians(lat2)
    a = (F.sin((p2 - p1) / 2) ** 2) + F.cos(p1) * F.cos(p2) * (F.sin(F.radians(lon2 - lon1) / 2) ** 2)
    return F.lit(2 * EARTH_KM) * F.asin(F.sqrt(a))


def cell(x: F.Column) -> F.Column:
    return F.floor(x / CELL).cast("int")


def fire_events(events: DataFrame) -> DataFrame:
    """X1: the detections that count, with their 1-degree cell."""
    e = (events.where((F.col("sensor") == "viirs-snpp") & F.col("confidence_level").isin("nominal", "high"))
               .select("latitude", "longitude", "frp", "ts_utc"))
    return (e.withColumn("ci", cell(F.col("latitude"))).withColumn("cj", cell(F.col("longitude"))))


def neighbours(stations: DataFrame) -> DataFrame:
    """Each station in its own cell and the 8 around it (X2)."""
    offs = F.array(*[F.struct(F.lit(i).alias("di"), F.lit(j).alias("dj")) for i in (-1, 0, 1) for j in (-1, 0, 1)])
    s = stations.withColumn("ci0", cell(F.col("lat"))).withColumn("cj0", cell(F.col("lon")))
    return (s.withColumn("o", F.explode(offs))
             .withColumn("ci", F.col("ci0") + F.col("o.di")).withColumn("cj", F.col("cj0") + F.col("o.dj"))
             .drop("o", "ci0", "cj0"))


def exposure(events: DataFrame, stations: DataFrame, coverage: DataFrame, daily: DataFrame) -> DataFrame:
    """X1-X5. stations: station_id, country, lat, lon. daily: station_id, country, date (local)."""
    st = neighbours(stations)
    ev = fire_events(events)
    pairs = (ev.join(st, ["ci", "cj"])
               .withColumn("km", haversine_km(F.col("lat"), F.col("lon"), F.col("latitude"), F.col("longitude")))
               .where(F.col("km") <= max(RADII))
               .withColumn("d0", F.to_date(F.from_utc_timestamp("ts_utc", V.local_tz()))))
    # X3: a detection of local day d counts for D = d and D = d + 1
    pairs = pairs.withColumn("D", F.explode(F.array(F.col("d0"), F.date_add(F.col("d0"), 1))))
    agg = pairs.groupBy("station_id", "D").agg(
        *[F.sum((F.col("km") <= r).cast("int")).alias(f"fires_r{r}") for r in RADII],
        F.sum(F.when(F.col("km") <= 100, F.col("frp"))).alias("frp_r100"))
    cov = coverage.select(F.col("day").alias("D"), F.col("viirs_missing").alias("miss0"))
    base = (daily.select("station_id", "country", F.col("date").alias("D")).distinct()
                 .join(agg, ["station_id", "D"], "left")
                 .join(cov, "D", "left")
                 .join(cov.select(F.date_add(F.col("D"), 1).alias("D"), F.col("miss0").alias("miss1")), "D", "left"))
    outage = F.coalesce(F.col("miss0"), F.lit(False)) | F.coalesce(F.col("miss1"), F.lit(False))  # X4
    cols = [f"fires_r{r}" for r in RADII] + ["frp_r100"]
    out = base.select("country", "station_id", F.col("D").alias("date"),
                      *[F.when(outage, F.lit(None)).otherwise(F.coalesce(F.col(c), F.lit(0))).alias(c)  # X5
                        for c in cols])
    return out.withColumn("fires_r50", F.col("fires_r50").cast("long")) \
              .withColumn("fires_r100", F.col("fires_r100").cast("long")) \
              .withColumn("frp_r100", F.col("frp_r100").cast("double"))


def checksum(df: DataFrame) -> dict:
    h = F.xxhash64(*[F.col(c) for c in sorted(df.columns)]).cast("decimal(38,0)")
    r = df.agg(F.count("*").alias("rows"), F.sum(h).cast("string").alias("checksum")).first()
    return {"rows": r["rows"], "checksum": r["checksum"]}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--curated", default=N.CURATED.rsplit("/openaq/", 1)[0] + "/")
    p.add_argument("--views", default=V.VIEWS)
    p.add_argument("--from", dest="first", help="first local date (default: all)")
    p.add_argument("--to", dest="last", help="last local date, excluded")
    p.add_argument("--parameter", default="pm25")
    p.add_argument("--verify", action="store_true")
    a = p.parse_args()
    spark = N.session("aq-fire-exposure")
    spark.sparkContext.setLogLevel("WARN")
    views = a.views.rstrip("/")
    events = spark.read.parquet(f"{a.curated.rstrip('/')}/firms/events")
    coverage = spark.read.parquet(f"{a.curated.rstrip('/')}/firms/coverage")
    stations = spark.read.parquet(f"{views}/stations").select("station_id", "country", "lat", "lon")
    daily = V.scope(spark.read.parquet(f"{views}/daily"), V.CORE).where(F.col("parameter") == a.parameter)  # X6
    if a.first:
        daily = daily.where(F.col("date") >= a.first)
    if a.last:
        daily = daily.where(F.col("date") < a.last)
        events = events.where(F.col("acq_date") < F.date_add(F.lit(a.last).cast("date"), 1))
    if a.first:
        # local day D-1 starts the evening before in UTC (UTC+7): 2 days back, else the first day is undercounted
        events = events.where(F.col("acq_date") >= F.date_sub(F.lit(a.first).cast("date"), 2))
    out = exposure(events, stations, coverage, daily)
    uri = f"{views}/fire_exposure"
    out.repartition("country").sortWithinPartitions("country", "station_id", "date").write.partitionBy("country") \
        .mode("append" if uri.startswith("s3a://") else "overwrite").parquet(uri)
    print("FIRE_EXPOSURE_STATS " + json.dumps(checksum(spark.read.parquet(uri)) if a.verify else {}))
    spark.stop()


if __name__ == "__main__":
    main()
