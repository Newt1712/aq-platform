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
    """rows: (location_id, sensors_id, datetime, parameter, units, value, year, month)"""
    full = [(loc, sen, "Site", dt, 21.0, 105.8, par, uni, val, y, m) for loc, sen, dt, par, uni, val, y, m in rows]
    return spark.createDataFrame(full, N.CSV_SCHEMA.simpleString()[7:-1] + ",year:int,month:int")


@pytest.fixture
def catalog(spark):
    return spark.createDataFrame([(1, "VN"), (2, "TH")], "location_id long, country string")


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
    cat = {r.location_id: r.country for r in N.read_catalog(spark, f.as_uri()).collect()}
    assert cat == {1: "VN", 2: "TH"}
