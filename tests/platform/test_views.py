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
    # end label: start + 1 h; value -1 / +1 alternately (mean = value for even n), so the day is not flat (V10)
    return [rec(str(start + timedelta(hours=i + 1)), value + (1 if i % 2 else -1)) for i in range(n)]


def test_daily_local_date_and_min_hours(spark, conventions):
    rows = day_rows("2024-01-04 17:00:00", 18, 10.0) + day_rows("2024-01-05 17:00:00", 17, 30.0)
    d = {str(r.date): r for r in V.daily(V.hourly(V.hour_label(curated(spark, rows), conventions))).collect()}
    assert (d["2024-01-05"].n_hours, d["2024-01-05"].value) == (18, 10.0)  # 17:00 UTC = 00:00 local next day
    assert (d["2024-01-06"].n_hours, d["2024-01-06"].value) == (17, None)  # V5: kept, not valid


def test_coverage_monthly_stations(spark, conventions):
    rows = day_rows("2024-01-04 17:00:00", 18, 10.0) + day_rows("2024-01-05 17:00:00", 17, 30.0)
    rows += [rec(str(r[9]), 20.0 + r[8], station=2, sensor=20, loc=8) for r in day_rows("2024-01-04 17:00:00", 24, 0)]
    rows[-1] = rec(str(rows[-1][9]), 21.0, station=2, sensor=20, loc=9, name="Site renamed")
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


def test_v9_pm25_ceiling_not_averaged_other_parameters_kept(spark, conventions):
    rows = [rec("2024-01-05 10:00:00", 20.0, sensor=11), rec("2024-01-05 10:00:00", 985.0, sensor=12),
            rec("2024-01-05 10:00:00", 990.0, sensor=13, par="pm10")]
    h = {(r.parameter, str(r.hour_start)): r for r in
         V.hourly(V.hour_label(curated(spark, rows), conventions)).collect()}
    assert (h[("pm25", "2024-01-05 09:00:00")].value, h[("pm25", "2024-01-05 09:00:00")].n_sensors) == (20.0, 1)
    assert h[("pm10", "2024-01-05 09:00:00")].value == 990.0


def test_v11_garbage_values_and_codes_not_averaged(spark, conventions):
    t = "2024-01-05 10:00:00"
    rows = [rec(t, 9.46e30, sensor=11, par="no2"), rec(t, 40.0, sensor=12, par="no2"),
            rec(t, 99999.01, sensor=13, par="pm10"), rec(t, 9999.9, sensor=14, par="pm10"),
            rec(t, 80.0, sensor=15, par="pm10"), rec(t, 65535.0, sensor=16, par="um003")]
    h = {r.parameter: (r.value, r.n_sensors) for r in
         V.hourly(V.hour_label(curated(spark, rows), conventions)).collect()}
    assert h == {"no2": (40.0, 1), "pm10": (80.0, 1), "um003": (65535.0, 1)}


def test_v10_flat_pm25_day_is_not_valid_row_kept(spark, conventions):
    start = datetime.fromisoformat("2024-01-04 17:00:00")
    flat = [rec(str(start + timedelta(hours=i + 1)), 0.0) for i in range(24)]
    flat10 = [rec(str(start + timedelta(hours=i + 1)), 5.0, sensor=30, station=3, par="pm10") for i in range(24)]
    d = {(r.station_id, r.parameter): r for r in
         V.daily(V.hourly(V.hour_label(curated(spark, flat + flat10), conventions))).collect()}
    assert (d[(1, "pm25")].n_hours, d[(1, "pm25")].value) == (24, None)
    assert d[(3, "pm10")].value == 5.0


def test_local_day_follows_the_country(spark, conventions):
    """V4: the same UTC hour (15:00-16:00) is still 5 January in India and Taiwan, already 6 January in Korea."""
    rows = [rec("2024-01-05 16:00:00", 10.0, sensor=i, station=i, country=c) for i, c in ((1, "IN"), (2, "TW"), (3, "KR"))]
    d = V.daily(V.hourly(V.hour_label(curated(spark, rows), conventions))).collect()
    assert {r.country: str(r.date) for r in d} == {"IN": "2024-01-05", "TW": "2024-01-05", "KR": "2024-01-06"}


def test_countries_rebuild_only_their_partitions(spark, tmp_path):
    cur, out = tmp_path.as_uri() + "/curated", tmp_path.as_uri() + "/views"
    conv = tmp_path / "conv.csv"
    conv.write_text("location_id,sensors_id,label,until_archive_utc\n", encoding="utf-8", newline="\n")
    vn_day = day_rows("2024-01-04 19:00:00", 20, 12.5)  # a valid local day in both zones: no view is empty
    in_day = [rec(str(r[9]), r[8], sensor=20, station=2, country="IN") for r in vn_day]
    N.write(curated(spark, vn_day + in_day).select(N.COLUMNS), cur)
    V.run(spark, cur, conv.as_uri(), out, False, ["VN"])
    vn = V.checksum(spark.read.parquet(f"{out}/hourly"))
    stats = V.run(spark, cur, conv.as_uri(), out, True, ["IN"])
    assert (stats["hourly"]["rows"], stats["monthly"]["rows"]) == (20, 1)
    assert V.checksum(V.scope(spark.read.parquet(f"{out}/hourly"), ["VN"])) == vn


def test_v12_latest_hour_per_station_parameter_and_unit(spark, conventions, tmp_path):
    rows = [rec("2024-01-05 10:00:00", 20.0), rec("2024-03-01 08:00:00", 30.0), rec("2024-03-01 09:00:00", -999.0, qc="sentinel"),
            rec("2023-06-01 01:00:00", 5.0, station=2, sensor=20), rec("2024-01-05 10:00:00", 7.0, sensor=11, par="no2")]
    h = V.hourly(V.hour_label(curated(spark, rows), conventions))
    got = {(r.station_id, r.parameter): (str(r.hour_start), r.value) for r in V.latest(h).collect()}
    assert got == {(1, "pm25"): ("2024-03-01 07:00:00", 30.0), (2, "pm25"): ("2023-06-01 00:00:00", 5.0),
                   (1, "no2"): ("2024-01-05 09:00:00", 7.0)}  # a station that stopped long ago keeps its own last hour
    out = tmp_path.as_uri() + "/views"
    V.write("hourly", h, out)
    assert V.run_latest(spark, out)["latest"]["rows"] == 3  # --latest-only gives the same rows as the full run
    assert V.checksum(spark.read.parquet(f"{out}/latest")) == V.checksum(V.latest(h))


STREAM_SCHEMA = ("station_id long, location_id long, sensors_id long, parameter string, units string, value double, "
                 "lat double, lon double, country string, datetime string, ingest_ts string, source string")


def msg(ts, value, sensor=10, station=1, ingest=None, source="poller"):
    """A raw sink row as speed.py writes it: the fields of a poller message."""
    t = datetime.fromisoformat(ts)
    fetched = datetime.fromisoformat(ingest) if ingest else t + timedelta(hours=1)
    return (station, station, sensor, "pm25", "µg/m³", value, 21.0, 105.8, "VN", f"{t.isoformat()}Z",
            f"{fetched.isoformat()}.000Z", source)


def test_v13_stream_adds_only_what_curated_lacks(spark):
    stream = spark.createDataFrame([
        msg("2024-01-05 10:00:00", 99.0),                                   # curated has it: curated wins
        msg("2024-01-05 11:00:00", 30.0), msg("2024-01-05 11:00:00", 30.0),  # sent twice: once
        msg("2024-01-05 12:00:00", 40.0, source="replay"),                  # a replay is not live data
        msg("2019-03-01 00:00:00", 50.0, ingest="2024-01-05 12:00:00"),     # the last value of a stopped sensor
        msg("2024-01-05 11:00:00", 60.0, sensor=70, station=7),             # a station curated does not know
        msg("2024-01-05 13:00:00", -999.0)],                                # kept with its flag, not averaged
        STREAM_SCHEMA)
    rows = V.stream_rows(stream, curated(spark, [rec("2024-01-05 10:00:00", 20.0)]))
    assert rows.columns == N.COLUMNS
    assert sorted((str(r.ts_utc), r.value, r.qc_flag, r.country, r.location) for r in rows.collect()) == [
        ("2024-01-05 11:00:00", 30.0, "ok", "VN", "Site"), ("2024-01-05 13:00:00", -999.0, "sentinel", "VN", "Site")]


def test_v13_run_with_stream_extends_the_views_and_leaves_curated(spark, tmp_path):
    cur, raw = tmp_path.as_uri() + "/curated", tmp_path.as_uri() + "/stream"
    conv = tmp_path / "conv.csv"
    conv.write_text("location_id,sensors_id,label,until_archive_utc\n", encoding="utf-8", newline="\n")
    N.write(curated(spark, day_rows("2024-01-04 17:00:00", 20, 12.5)).select(N.COLUMNS), cur)  # a valid day
    spark.createDataFrame([msg("2024-03-01 09:00:00", 35.0)], STREAM_SCHEMA).write.parquet(raw)
    batch = V.run(spark, cur, conv.as_uri(), tmp_path.as_uri() + "/batch", True)
    both = V.run(spark, cur, conv.as_uri(), tmp_path.as_uri() + "/both", True, stream=raw)
    assert (batch["hourly"]["rows"], both["hourly"]["rows"], both["stream_rows"]) == (20, 21, 1)
    latest = spark.read.parquet(tmp_path.as_uri() + "/both/latest").collect()
    assert [(str(r.hour_start), r.value) for r in latest] == [("2024-03-01 08:00:00", 35.0)]
    stations = spark.read.parquet(tmp_path.as_uri() + "/both/stations").collect()
    assert [(r.name, str(r.last_utc)) for r in stations] == [("Site", "2024-03-01 09:00:00")]
    assert spark.read.parquet(cur).count() == 20


def test_v13_default_stream_is_the_raw_sink_of_the_speed_layer():
    import speed as S
    assert V.STREAM == S.RAW


def test_a_country_without_time_zone_stops_the_job(spark, tmp_path):
    cur = tmp_path.as_uri() + "/curated"
    conv = tmp_path / "conv.csv"
    conv.write_text("location_id,sensors_id,label,until_archive_utc\n", encoding="utf-8", newline="\n")
    N.write(curated(spark, [rec("2024-01-05 10:00:00", 1.0, country="JP")]).select(N.COLUMNS), cur)
    with pytest.raises(SystemExit, match="JP"):
        V.run(spark, cur, conv.as_uri(), tmp_path.as_uri() + "/views", False)
