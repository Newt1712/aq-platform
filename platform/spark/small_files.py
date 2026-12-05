"""Scenario S10 (small files): the same storage measured before and after normalize.

  before  <landing>  raw csv.gz, one file per location and local day, folders locationid=/year=/month=
  after   <curated>  Parquet, one file per country and month, folders country=/year=/month=

Per layout it measures: object count and bytes (one recursive LIST, timed), Spark input partitions (= read
tasks) and the time of one query, "daily mean PM2.5 in Hanoi, 2019-2025". On landing the query has to open
every file: the folders say which location, not which country. Hanoi = the box used by the DS project
(src/aqp/config.py HANOI_BBOX); every query also returns its row count and a checksum, so both layouts can
be checked to answer the same thing (values are compared after the N1-N5 rules on landing).

Usage: spark-submit small_files.py [--layouts landing,curated] [--landing URI] [--curated URI]
Prints one JSON line starting with S10_STATS.
"""
import argparse
import json
import time

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F

import normalize as N

HANOI = {"lat": (20.5, 21.4), "lon": (105.2, 106.1)}  # = src/aqp/config.py HANOI_BBOX
YEARS = (2019, 2025)


def list_objects(spark: SparkSession, uri: str) -> dict:
    """One recursive listing through the Hadoop FileSystem API (S3A: paged LIST requests)."""
    jvm = spark.sparkContext._jvm
    path = jvm.org.apache.hadoop.fs.Path(uri)
    fs = path.getFileSystem(spark.sparkContext._jsc.hadoopConfiguration())
    t = time.time()
    it = fs.listFiles(path, True)
    n = size = 0
    while it.hasNext():
        st = it.next()
        n += 1
        size += st.getLen()
    return {"objects": n, "bytes": size, "list_seconds": round(time.time() - t, 1)}


def in_scope():
    return (F.col("lat").between(*HANOI["lat"]) & F.col("lon").between(*HANOI["lon"])
            & F.col("year").between(*YEARS) & (F.col("parameter") == "pm25"))


def hanoi_daily(df: DataFrame) -> DataFrame:
    """Daily mean PM2.5 per station in the Hanoi box (date = UTC day), valid values only. The mean is taken
    in decimal: a double sum depends on the order rows arrive in, so landing and curated differed by up to
    1e-13 (N1: 3,492 of 8,175 days, one of them across a 6th-decimal rounding edge); a decimal sum is exact."""
    return (df.where(in_scope() & (F.col("qc_flag") == "ok"))
              .groupBy("station_id", F.to_date("ts_utc").alias("day"))
              .agg(F.avg(F.col("value").cast("decimal(24,6)")).alias("pm25"), F.count("*").alias("n")))


def summary(df: DataFrame) -> dict:
    h = F.xxhash64("station_id", "day", F.round("pm25", 6), "n").cast("decimal(38,0)")
    r = df.agg(F.count("*").alias("rows"), F.sum(h).cast("string").alias("checksum")).first()
    return {"rows": r["rows"], "checksum": r["checksum"]}


def landing_rows(spark: SparkSession, raw: DataFrame, catalog: str) -> DataFrame:
    """Landing with the same N1-N5 rules as curated, so the two answers can be compared. The scope filter
    comes before the dedupe (a sensor's copies share its location and parameter), so only the Hanoi rows
    are shuffled; every file is still opened. `raw` is passed in: listing 505,614 files twice keeps two
    file indexes on the driver."""
    parsed = N.parse(raw, N.read_catalog(spark, catalog))
    return N.dedupe(parsed.where(in_scope())).select(N.COLUMNS)


def measure(spark: SparkSession, layout: str, uri: str, rows: DataFrame, scan: DataFrame) -> dict:
    out = {"layout": layout, "uri": uri, **list_objects(spark, uri)}
    out["read_tasks"] = scan.rdd.getNumPartitions()
    t = time.time()
    out["query"] = summary(hanoi_daily(rows))
    out["query_seconds"] = round(time.time() - t, 1)
    print(f"S10 {layout} {json.dumps(out)}", flush=True)
    return out


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--layouts", default="landing,curated")
    p.add_argument("--landing", default=N.LANDING)
    p.add_argument("--catalog", default=N.CATALOG)
    p.add_argument("--curated", default=N.CURATED)
    a = p.parse_args()
    spark = N.session("aq-s10-small-files")
    spark.sparkContext.setLogLevel("WARN")
    stats = {"master": spark.sparkContext.master, "hanoi_box": HANOI, "years": YEARS}
    for layout in a.layouts.split(","):
        if layout == "landing":
            raw = N.read_landing(spark, a.landing)
            stats["landing"] = measure(spark, "landing", a.landing, landing_rows(spark, raw, a.catalog), raw)
        elif layout == "curated":
            cur = spark.read.parquet(a.curated)
            stats["curated"] = measure(spark, "curated", a.curated, cur, cur)
        else:
            raise SystemExit(f"unknown layout {layout}")
    if "landing" in stats and "curated" in stats:
        stats["same_answer"] = stats["landing"]["query"] == stats["curated"]["query"]
    print("S10_STATS " + json.dumps(stats))
    spark.stop()


if __name__ == "__main__":
    main()
