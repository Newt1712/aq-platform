"""platform/spark/fire_exposure.py: rules X1-X5 on tiny data, with distances checked by hand (local Spark)."""
import sys
from datetime import date, datetime
from math import asin, cos, radians, sin, sqrt
from pathlib import Path

import pytest

pytest.importorskip("pyspark")
from pyspark.sql import SparkSession  # noqa: E402

for p in (Path(__file__).resolve().parents[2] / "platform" / "spark", Path(__file__).resolve().parents[2]):
    if (p / "fire_exposure.py").exists():
        sys.path.insert(0, str(p))
import fire_exposure as X  # noqa: E402


def hav(a, b, c, d):
    p1, p2 = radians(a), radians(c)
    h = sin((p2 - p1) / 2) ** 2 + cos(p1) * cos(p2) * sin(radians(d - b) / 2) ** 2
    return 2 * 6371.0088 * asin(sqrt(h))


@pytest.fixture(scope="module")
def spark():
    s = (SparkSession.builder.master("local[2]").appName("test-fire-exposure")
         .config("spark.sql.session.timeZone", "UTC").config("spark.sql.shuffle.partitions", "4")
         .config("spark.ui.enabled", "false").getOrCreate())
    yield s
    s.stop()


STATION = (1, "VN", 21.0, 105.8)
EV_SCHEMA = "sensor string, latitude double, longitude double, ts_utc timestamp, confidence_level string, frp double"


def events(spark, rows):
    return spark.createDataFrame(rows, EV_SCHEMA)


def run(spark, ev, cov_days):
    stations = spark.createDataFrame([STATION], "station_id long, country string, lat double, lon double")
    daily = spark.createDataFrame([(1, "VN", date(2025, 3, d)) for d in (10, 11, 12, 13)],
                                  "station_id long, country string, date date")
    cov = spark.createDataFrame([(date(2025, 3, d), 10, 1, miss) for d, miss in cov_days],
                                "day date, n_viirs long, n_modis long, viirs_missing boolean")
    return {str(r.date): r for r in X.exposure(events(spark, ev), stations, cov, daily).collect()}


COV = [(9, False), (10, False), (11, False), (12, False), (13, False)]


def test_distance_radius_window_and_confidence(spark):
    near = (21.2, 105.8)        # ~22 km
    mid = (21.6, 105.8)         # ~67 km
    far = (23.0, 105.8)         # ~222 km: beyond every radius
    assert 20 < hav(21.0, 105.8, *near) < 25 and 60 < hav(21.0, 105.8, *mid) < 70
    # 2025-03-10 05:00 UTC = 12:00 local (UTC+7), the same local day
    ev = [("viirs-snpp", *near, datetime(2025, 3, 10, 5), "nominal", 5.0),
          ("viirs-snpp", *mid, datetime(2025, 3, 10, 5), "high", 7.0),
          ("viirs-snpp", *far, datetime(2025, 3, 10, 5), "high", 9.0),
          ("viirs-snpp", *near, datetime(2025, 3, 10, 5), "low", 99.0),     # X1: low confidence not counted
          ("modis", *near, datetime(2025, 3, 10, 5), "high", 99.0)]         # X1: MODIS not mixed in
    r = run(spark, ev, COV)
    d10, d11, d12 = r["2025-03-10"], r["2025-03-11"], r["2025-03-12"]
    assert (d10.fires_r50, d10.fires_r100, d10.frp_r100) == (1, 2, 12.0)
    assert (d11.fires_r50, d11.fires_r100) == (1, 2)                       # X3: still counts the next day
    assert (d12.fires_r50, d12.fires_r100, d12.frp_r100) == (0, 0, 0.0)    # X5: zero, satellite delivered


def test_local_day_boundary(spark):
    # 2025-03-10 18:00 UTC = 01:00 on 03-11 local: the detection belongs to local day 03-11 (and 03-12)
    r = run(spark, [("viirs-snpp", 21.1, 105.8, datetime(2025, 3, 10, 18), "high", 3.0)], COV)
    assert r["2025-03-10"].fires_r50 == 0 and r["2025-03-11"].fires_r50 == 1 and r["2025-03-12"].fires_r50 == 1


def test_satellite_outage_is_null_not_zero(spark):
    r = run(spark, [], [(9, False), (10, False), (11, True), (12, False), (13, False)])
    assert r["2025-03-10"].fires_r50 == 0
    assert r["2025-03-11"].fires_r50 is None and r["2025-03-11"].frp_r100 is None   # no data on D
    assert r["2025-03-12"].fires_r50 is None                                          # no data on D - 1
    assert r["2025-03-13"].fires_r50 == 0
