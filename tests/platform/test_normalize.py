"""platform/spark/normalize.py: rules N1-N5 and idempotent writes, on tiny in-memory data (local Spark).

Needs pyspark + Java: runs in the Spark image, skipped elsewhere:
  docker compose --profile batch run --rm --entrypoint python3 spark -m pytest -q tests/platform
"""
import json
import sys
from pathlib import Path

import pytest

pytest.importorskip("pyspark")
from pyspark.sql import SparkSession  # noqa: E402

for p in (Path(__file__).resolve().parents[2] / "platform" / "spark", Path(__file__).resolve().parents[2]):
    if (p / "normalize.py").exists():
        sys.path.insert(0, str(p))
import normalize as N  # noqa: E402

BROKEN = "�g/m�"  # how the archive spells µg/m³


@pytest.fixture(scope="module")
def spark():
    s = (SparkSession.builder.master("local[2]").appName("test-normalize")
         .config("spark.sql.sources.partitionOverwriteMode", "dynamic")
         .config("spark.sql.session.timeZone", "UTC")
         .config("spark.sql.shuffle.partitions", "4")
         .config("spark.ui.enabled", "false").getOrCreate())
    yield s
    s.stop()


def raw(spark, rows):
    """rows: (location_id, sensors_id, datetime, parameter, units, value, year, month[, station_id]);
    station_id = the landing folder, by default the same as location_id."""
    full = [(r[0], r[1], "Site", r[2], 21.0, 105.8, *r[3:8], r[8] if len(r) > 8 else r[0]) for r in rows]
    return spark.createDataFrame(full, N.CSV_SCHEMA.simpleString()[7:-1] + ",year:int,month:int,station_id:long")


@pytest.fixture
def catalog(spark):
    return spark.createDataFrame([(1, "VN"), (2, "TH")], "station_id long, country string")


def rows_of(df):
    return sorted(tuple(r) for r in df.select(N.COLUMNS).collect())


def test_rules(spark, catalog):
    df = N.normalize(raw(spark, [
        (1, 10, "2024-01-05T07:00:00+07:00", "PM25", BROKEN, 30.0, 2024, 1),
        (1, 10, "2024-01-05T07:00:00+07:00", "pm25", BROKEN, 30.0, 2024, 1),    # N4 exact duplicate
        (1, 11, "2024-01-05T07:00:00+07:00", "pm10", BROKEN, -999.0, 2024, 1),  # N5 sentinel
        (1, 11, "2024-01-05T08:00:00+07:00", "pm10", BROKEN, -2.0, 2024, 1),    # N5 negative
        (1, 11, "2024-01-05T09:00:00+07:00", "pm10", BROKEN, None, 2024, 1),    # N5 missing
        (9, 90, "2024-01-05T07:00:00+07:00", "no2", "PPB", 5.0, 2024, 1),       # N3 not in catalog
        (1, 12, "not a time", "pm25", BROKEN, 5.0, 2024, 1),                     # N1 unkeyed
        (1, None, "2024-01-05T07:00:00+07:00", "pm25", BROKEN, 5.0, 2024, 1),    # N1 unkeyed
    ]), catalog)
    got = {(r.sensors_id, str(r.ts_utc)): r for r in df.collect()}
    assert len(got) == df.count() == 5
    pm = got[(10, "2024-01-05 00:00:00")]  # 07:00 +07:00 = 00:00 UTC
    assert (pm.units, pm.parameter, pm.qc_flag, pm.country) == ("µg/m³", "pm25", "ok", "VN")
    assert [got[(11, f"2024-01-05 0{h}:00:00")].qc_flag for h in (0, 1, 2)] == ["sentinel", "negative", "missing"]
    assert (got[(90, "2024-01-05 00:00:00")].country, got[(90, "2024-01-05 00:00:00")].units) == ("unknown", "ppb")


def test_country_comes_from_the_folder_not_the_csv_location_id(spark, catalog):
    """N1: folder locationid=353741 (TH, in the catalog) holds rows whose CSV location_id is 353749 (not)."""
    out = N.normalize(raw(spark, [(353749, 70, "2022-10-14T01:00:00+07:00", "pm25", BROKEN, 9.0, 2022, 10, 2)]),
                      catalog).collect()
    assert [(r.country, r.station_id, r.location_id) for r in out] == [("TH", 2, 353749)]


def test_dedupe_keeps_valid_value_whatever_the_order(spark, catalog):
    rows = [(1, 10, "2024-01-05T07:00:00+07:00", "pm25", BROKEN, v, 2024, 1) for v in (None, 12.0, 40.0)]
    for order in (rows, rows[::-1], rows[1:] + rows[:1]):
        out = N.normalize(raw(spark, order), catalog).collect()
        assert [r.value for r in out] == [40.0]


def test_write_is_idempotent_and_overwrites_only_its_months(spark, catalog, tmp_path):
    out = tmp_path.as_uri() + "/curated"
    jan = (1, 10, "2024-01-31T23:00:00+07:00", "pm25", BROKEN, 10.0, 2024, 1)  # UTC is still January
    feb = (1, 10, "2024-02-01T01:00:00+07:00", "pm25", BROKEN, 20.0, 2024, 2)  # UTC is January 31: partition
    N.write(N.normalize(raw(spark, [jan, feb]), catalog), out)                 # follows the landing file
    first = N.checksums(spark.read.parquet(out))
    assert sorted(first) == ["VN/2024-01", "VN/2024-02"]

    N.write(N.normalize(raw(spark, [jan, feb]), catalog), out)  # rerun: same result
    assert N.checksums(spark.read.parquet(out)) == first

    feb2 = feb[:5] + (25.0,) + feb[6:]  # landing for February corrected, January not part of this run
    N.write(N.normalize(raw(spark, [feb2]), catalog), out)
    after = N.checksums(spark.read.parquet(out))
    assert after["VN/2024-01"] == first["VN/2024-01"]
    assert after["VN/2024-02"] != first["VN/2024-02"] and after["VN/2024-02"]["rows"] == 1


def test_only_months(spark, catalog):
    df = raw(spark, [(1, 10, "2024-01-05T07:00:00+07:00", "pm25", BROKEN, 1.0, 2024, 1),
                     (1, 10, "2024-02-05T07:00:00+07:00", "pm25", BROKEN, 1.0, 2024, 2)])
    assert N.only_months(df, ["2024-02"]).count() == 1 and N.only_months(df, None).count() == 2


def test_catalog_from_api_dump(spark, tmp_path):
    f = tmp_path / "locations.json"
    f.write_text(json.dumps({"VN": [{"id": 1, "country": {"code": "VN"}}], "TH": [{"id": 2}, {"id": 2}]}),
                 encoding="utf-8", newline="\n")
    cat = {r.station_id: r.country for r in N.read_catalog(spark, f.as_uri()).collect()}
    assert cat == {1: "VN", 2: "TH"}


def test_cluster_mode_shares_the_commit_file_system():
    env = {"S3_ENDPOINT": "http://example.invalid"}
    assert "spark.hadoop.fs.defaultFS" not in N.s3a_settings(env)
    cluster = N.s3a_settings({**env, "AQP_CLUSTER": "1"})
    assert cluster["spark.hadoop.fs.defaultFS"] == f"s3a://{N.CURATED_BUCKET}"


def test_missing_endpoint_stops_the_job():
    with pytest.raises(SystemExit, match="S3_ENDPOINT"):
        N.s3a_settings({})


def test_tls_and_region_follow_the_environment():
    plain = N.s3a_settings({"S3_ENDPOINT": "http://example.invalid"})
    assert plain["spark.hadoop.fs.s3a.connection.ssl.enabled"] == "false"
    assert plain["spark.hadoop.fs.s3a.endpoint.region"] == "us-east-1"
    remote = N.s3a_settings({"S3_ENDPOINT": "https://example.invalid", "S3_REGION": "auto"})
    assert remote["spark.hadoop.fs.s3a.endpoint"] == "https://example.invalid"
    assert remote["spark.hadoop.fs.s3a.connection.ssl.enabled"] == "true"
    assert remote["spark.hadoop.fs.s3a.endpoint.region"] == "auto"
    assert remote["spark.hadoop.fs.s3a.connection.timeout"] == "60s"  # a stalled request must not hang the job
    assert remote["spark.hadoop.fs.s3a.input.stream.type"] == "classic"  # "analytics" keeps per-file stats


def test_9999_is_an_error_code_for_every_pollutant(spark, catalog):
    out = N.normalize(raw(spark, [
        (1, 10, "2026-01-05T07:00:00+09:00", "pm25", BROKEN, 9999.0, 2026, 1),
        (1, 11, "2026-01-05T07:00:00+09:00", "no2", "ppm", 9999.0, 2026, 1),
        (1, 12, "2026-01-05T07:00:00+09:00", "co", BROKEN, 9998.0, 2026, 1),  # high CO in µg/m³ is possible
    ]), catalog).collect()
    assert {r.sensors_id: r.qc_flag for r in out} == {10: "sentinel", 11: "sentinel", 12: "ok"}


def test_countries_read_only_their_folders_and_leave_the_others(spark, tmp_path):
    head = "location_id,sensors_id,location,datetime,lat,lon,parameter,units,value\n"
    landing, curated = tmp_path / "landing", tmp_path.as_uri() + "/curated"

    def put(station, value):
        d = landing / f"locationid={station}" / "year=2024" / "month=01"
        d.mkdir(parents=True, exist_ok=True)
        (d / "a.csv").write_text(f"{head}{station},{station}0,Site,2024-01-05T07:00:00+07:00,21.0,105.8,pm25,ug,{value}\n",
                                 encoding="utf-8", newline="\n")

    cat = tmp_path / "locations.json"
    cat.write_text(json.dumps({"VN": [{"id": 1}], "IN": [{"id": 2}, {"id": 3}]}), encoding="utf-8", newline="\n")
    put(1, 10.0), put(2, 20.0)  # station 3 is in the catalog but has no folder
    N.run(spark, landing.as_uri(), cat.as_uri(), curated, None, True, ["VN"])
    first = N.checksums(spark.read.parquet(curated))
    assert sorted(first) == ["VN/2024-01"]
    put(1, 99.0)  # must not be read by the run for IN
    stats = N.run(spark, landing.as_uri(), cat.as_uri(), curated, None, True, ["IN"])
    after = N.checksums(spark.read.parquet(curated))
    assert stats["rows_in"] == 1 and sorted(after) == ["IN/2024-01", "VN/2024-01"]
    assert after["VN/2024-01"] == first["VN/2024-01"]
    with pytest.raises(SystemExit, match="no landing folder"):
        N.run(spark, landing.as_uri(), cat.as_uri(), curated, None, False, ["KR"])
