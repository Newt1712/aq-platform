"""Duplicates in the raw sink: rows vs distinct (sensors_id, datetime), for one source, ingested since a time.
Used by S13 (a restarted poller must not send a measurement twice).

Usage: spark-submit check_duplicates.py --source poller --since 2026-12-05T15:00:00 [--raw URI]
Prints one JSON line starting with CHECK_DUPLICATES.
"""
import argparse
import json
from datetime import datetime

from pyspark.sql import functions as F

import normalize as N
import speed as S


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--source", default="poller")
    p.add_argument("--since", required=True, type=datetime.fromisoformat, help="UTC")
    p.add_argument("--raw", default=S.RAW)
    a = p.parse_args()
    spark = N.session("aq-check-duplicates")
    spark.sparkContext.setLogLevel("WARN")
    d = spark.read.parquet(a.raw).where((F.col("source") == a.source) & (F.col("ingest_time") >= a.since))
    r = d.agg(F.count("*").alias("rows"), F.count_distinct("sensors_id", "datetime").alias("keys"),
              F.min("ingest_time").alias("first"), F.max("ingest_time").alias("last")).first()
    dup = (d.groupBy("sensors_id", "datetime").count().where("count > 1").limit(5).collect())
    print("CHECK_DUPLICATES " + json.dumps({"source": a.source, "since": a.since.isoformat(), "rows": r["rows"],
                                           "distinct_keys": r["keys"], "duplicates": r["rows"] - r["keys"],
                                           "first_ingest": str(r["first"]), "last_ingest": str(r["last"]),
                                           "examples": [x.asDict() for x in dup]}, default=str))
    spark.stop()


if __name__ == "__main__":
    main()
