"""platform/spark/views.py: rules V1-V8 on tiny in-memory curated data (local Spark).

Runs in the Spark image like test_normalize.py (skipped elsewhere).
"""
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pytest

pytest.importorskip("pyspark")
from pyspark.sql import SparkSession  # noqa: E402

for p in (Path(__file__).resolve().parents[2] / "platform" / "spark", Path(__file__).resolve().parents[2]):
    if (p / "views.py").exists():
        sys.path.insert(0, str(p))
import normalize as N  # noqa: E402
import views as V  # noqa: E402

SCHEMA = ("station_id long, location_id long, sensors_id long, location string, lat double, lon double, "
          "parameter string, units string, value double, ts_utc timestamp, datetime_local string, "
          "qc_flag string, country string, year int, month int")


@pytest.fixture(scope="module")
def spark():
    s = (SparkSession.builder.master("local[2]").appName("test-views")
         .config("spark.sql.sources.partitionOverwriteMode", "dynamic")
         .config("spark.sql.session.timeZone", "UTC")
         .config("spark.sql.shuffle.partitions", "4")
         .config("spark.ui.enabled", "false").getOrCreate())
    yield s
    s.stop()


def rec(ts, value, sensor=10, station=1, loc=None, qc="ok", par="pm25", name="Site", country="VN"):
    t = datetime.fromisoformat(ts)
    return (station, loc or station, sensor, name, 21.0, 105.8, par, "µg/m³", value, t, "", qc, country,
            t.year, t.month)


def curated(spark, rows):
    return spark.createDataFrame(rows, SCHEMA)


@pytest.fixture
def conventions(spark):
    return spark.createDataFrame([(99, datetime(2024, 6, 12, 17))], "sensors_id long, _start_until timestamp")


def hours(spark, rows, conventions):
    return {(r.station_id, str(r.hour_start)): r for r in
            V.hourly(V.hour_label(curated(spark, rows), conventions)).collect()}


def test_hour_label_end_by_default_start_for_listed_sensors(spark, conventions):
    h = hours(spark, [rec("2024-01-05 10:00:00", 1.0),                       # end of 09-10
                      rec("2024-01-05 10:05:00", 2.0, sensor=11, station=2),  # end of 10:00-10:05
                      rec("2024-06-12 17:00:00", 3.0, sensor=99, station=3),  # start label until 17:00
                      rec("2024-06-12 19:00:00", 4.0, sensor=99, station=3)], conventions)  # end label after
    assert set(h) == {(1, "2024-01-05 09:00:00"), (2, "2024-01-05 10:00:00"),
                      (3, "2024-06-12 17:00:00"), (3, "2024-06-12 18:00:00")}


def test_hourly_mean_per_sensor_then_per_station(spark, conventions):
    rows = [rec(f"2024-01-05 10:{m:02d}:00", v, sensor=11) for m, v in ((5, 10.0), (10, 20.0), (15, 30.0))]
    rows += [rec("2024-01-05 11:00:00", 40.0, sensor=12), rec("2024-01-05 11:00:00", 40.0, sensor=12, loc=7)]
    rows += [rec("2024-01-05 10:20:00", 999.0, sensor=11, qc="sentinel")]  # V1: not averaged
    r = hours(spark, rows, conventions)[(1, "2024-01-05 10:00:00")]
    assert (r.value, r.n_sensors, r.n_records) == (30.0, 2, 5)  # (20 + 40) / 2: sensor 12 not counted twice


def day_rows(day_utc_start: str, n: int, value: float):
    start = datetime.fromisoformat(day_utc_start)
    return [rec(str(start + timedelta(hours=i + 1)), value) for i in range(n)]  # end label: start + 1 h


def test_daily_local_date_and_min_hours(spark, conventions):
    rows = day_rows("2024-01-04 17:00:00", 18, 10.0) + day_rows("2024-01-05 17:00:00", 17, 30.0)
    d = {str(r.date): r for r in V.daily(V.hourly(V.hour_label(curated(spark, rows), conventions))).collect()}
    assert (d["2024-01-05"].n_hours, d["2024-01-05"].value) == (18, 10.0)  # 17:00 UTC = 00:00 local next day
    assert (d["2024-01-06"].n_hours, d["2024-01-06"].value) == (17, None)  # V5: kept, not valid


def test_coverage_monthly_stations(spark, conventions):
    rows = day_rows("2024-01-04 17:00:00", 18, 10.0) + day_rows("2024-01-05 17:00:00", 17, 30.0)
    rows += [rec(str(r[9]), 20.0, station=2, sensor=20, loc=8) for r in day_rows("2024-01-04 17:00:00", 24, 0)]
    rows[-1] = rec(str(rows[-1][9]), 20.0, station=2, sensor=20, loc=9, name="Site renamed")
    v = V.build(curated(spark, rows), conventions)
    cov = {r.station_id: r for r in v["coverage"].collect()}
    assert (cov[1].days_with_data, cov[1].valid_days, cov[1].days_in_month, cov[1].valid_share) == (2, 1, 31, 0.0323)
    mon = v["monthly"].collect()
    assert [(r.value, r.stations, r.station_days) for r in mon] == [(15.0, 2, 2)]  # (10 + 20) / 2, valid days only
    st = {r.station_id: r for r in v["stations"].collect()}
    assert (st[2].name, st[2].location_ids, st[2].parameters) == ("Site renamed", 2, ["pm25"])  # V8


def test_rerun_gives_the_same_views(spark, conventions, tmp_path):
    rows = day_rows("2024-01-04 17:00:00", 20, 12.5) + [rec("2024-02-01 03:00:00", 7.0, station=2, sensor=20)]
    cur = tmp_path.as_uri() + "/curated"
    N.write(curated(spark, rows), cur)
    conv = tmp_path / "conv.csv"
    conv.write_text("location_id,sensors_id,label,until_archive_utc\n3,99,start,2024-06-12T17:00:00Z\n",
                    encoding="utf-8")
    out = tmp_path.as_uri() + "/views"
    first = V.run(spark, cur, conv.as_uri(), out, True)
    assert first == V.run(spark, cur, conv.as_uri(), out, True)
    assert first["daily"]["rows"] == 2 and first["hourly"]["rows"] == 21 and first["stations"]["rows"] == 2
