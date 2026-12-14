"""S8 batch truth: Hanoi PM2.5 episodes from the batch hourly view, with the same rule as the speed layer
(alerting.py A1-A4) applied to the complete series.

Usage: spark-submit episodes.py --from 2025-01-01T00:00 --to 2025-02-01T00:00
Prints one JSON line starting with EPISODES: {stations, city_hours, episodes: [{start, hour, mean_24h, threshold}]}.
"""
import argparse
import json
from datetime import datetime, timezone

from pyspark.sql import functions as F

import alerting as A
import normalize as N
import views as V


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--from", dest="first", required=True, type=datetime.fromisoformat)
    p.add_argument("--to", dest="last", required=True, type=datetime.fromisoformat)
    p.add_argument("--views", default=V.VIEWS)
    a = p.parse_args()
    spark = N.session("aq-episodes")
    spark.sparkContext.setLogLevel("WARN")
    views = a.views.rstrip("/")
    st = spark.read.parquet(f"{views}/stations").select("station_id", "lat", "lon").collect()
    hanoi = sorted(r.station_id for r in st if A.in_hanoi(r.lat, r.lon))
    rows = (spark.read.parquet(f"{views}/hourly")
            .where((F.col("parameter") == "pm25") & F.col("station_id").isin(hanoi)
                   & (F.col("hour_start") >= a.first) & (F.col("hour_start") < a.last))
            .select("station_id", "hour_start", "value").collect())
    per: dict[int, dict[int, float]] = {}
    for r in rows:
        per.setdefault(r.station_id, {})[int(r.hour_start.replace(tzinfo=timezone.utc).timestamp())] = r.value
    city = A.city_hours(per)
    lo, hi = (int(d.replace(tzinfo=timezone.utc).timestamp()) for d in (a.first, a.last))
    eps = A.episodes(city, lo, hi - 3600)
    print("EPISODES " + json.dumps({"stations": len(hanoi), "stations_with_data": len(per), "city_hours": len(city),
                                    "episodes": eps}))
    spark.stop()


if __name__ == "__main__":
    main()
