"""platform/spark/small_files.py (S10): both layouts give the same answer, counts are right.

Runs in the Spark image like test_normalize.py (skipped elsewhere).
"""
import gzip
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
import small_files as S  # noqa: E402

HEADER = "location_id,sensors_id,location,datetime,lat,lon,parameter,units,value"
HN, BKK = (21.02, 105.84), (13.75, 100.5)


@pytest.fixture(scope="module")
def spark():
    s = (SparkSession.builder.master("local[2]").appName("test-small-files")
         .config("spark.sql.sources.partitionOverwriteMode", "dynamic")
         .config("spark.sql.session.timeZone", "UTC")
         .config("spark.sql.shuffle.partitions", "4")
         .config("spark.ui.enabled", "false").getOrCreate())
    yield s
    s.stop()


def day_file(root: Path, loc: int, day: str, rows: list[str]) -> None:
    y, m, _ = day.split("-")
    d = root / f"locationid={loc}" / f"year={y}" / f"month={m}"
    d.mkdir(parents=True, exist_ok=True)
    with gzip.open(d / f"location-{loc}-{day.replace('-', '')}.csv.gz", "wt", encoding="utf-8") as f:
        f.write("\n".join([HEADER, *rows]) + "\n")


def row(loc, sen, dt, where, par, val):
    return f"{loc},{sen},Site,{dt},{where[0]},{where[1]},{par},µg/m³,{'' if val is None else val}"


@pytest.fixture
def lake(spark, tmp_path):
    landing = tmp_path / "landing"
    day_file(landing, 1, "2024-01-05", [
        row(1, 10, "2024-01-05T07:00:00+07:00", HN, "pm25", 30),
        row(1, 10, "2024-01-05T07:00:00+07:00", HN, "pm25", -999),  # duplicate: the valid value must win
        row(1, 10, "2024-01-05T08:00:00+07:00", HN, "pm25", 50),
        row(1, 11, "2024-01-05T07:00:00+07:00", HN, "pm10", 80),     # other parameter
    ])
    day_file(landing, 1, "2024-01-06", [row(1, 10, "2024-01-06T07:00:00+07:00", HN, "pm25", 20)])
    day_file(landing, 1, "2018-12-31", [row(1, 10, "2018-12-31T07:00:00+07:00", HN, "pm25", 99)])  # before 2019
    day_file(landing, 2, "2024-01-05", [row(2, 20, "2024-01-05T07:00:00+07:00", BKK, "pm25", 40)])  # not Hanoi
    cat = tmp_path / "locations.json"
    cat.write_text(json.dumps({"VN": [{"id": 1}], "TH": [{"id": 2}]}), encoding="utf-8")
    curated = tmp_path.as_uri() + "/curated"
    N.write(N.normalize(N.read_landing(spark, landing.as_uri()), N.read_catalog(spark, cat.as_uri())), curated)
    return landing.as_uri(), cat.as_uri(), curated


def test_both_layouts_give_the_same_answer(spark, lake):
    landing, cat, curated = lake
    raw = N.read_landing(spark, landing)
    before = S.measure(spark, "landing", landing, S.landing_rows(spark, raw, cat), raw)
    cur = spark.read.parquet(curated)
    after = S.measure(spark, "curated", curated, cur, cur)
    assert before["objects"] == 4 and before["query"] == after["query"]
    assert before["query"]["rows"] == 2  # location 1 on 2024-01-05 and 2024-01-06 (UTC)


def test_query_values(spark, lake):
    _, _, curated = lake
    got = {str(r.day): (r.pm25, r.n) for r in S.hanoi_daily(spark.read.parquet(curated)).collect()}
    assert got == {"2024-01-05": (40.0, 2), "2024-01-06": (20.0, 1)}


def test_folder_is_the_station(spark, tmp_path):
    """N3/N6 on a real landing layout: CSV location_id 99 inside folder locationid=1 (VN in the catalog)."""
    landing = tmp_path / "landing"
    day_file(landing, 1, "2022-10-14", [row(99, 70, "2022-10-14T07:00:00+07:00", HN, "pm25", 9),
                                        row(1, 10, "2022-10-14T07:00:00+07:00", HN, "pm25", 8)])
    cat = tmp_path / "locations.json"
    cat.write_text(json.dumps({"VN": [{"id": 1}]}), encoding="utf-8")
    curated = tmp_path.as_uri() + "/curated"
    stats = N.run(spark, landing.as_uri(), cat.as_uri(), curated, None, True)
    assert (stats["N3_unknown_country"], stats["N6_location_id_not_station"], stats["rows_out"]) == (0, 1, 2)
    got = {r.sensors_id: (r.station_id, r.location_id, r.country) for r in spark.read.parquet(curated).collect()}
    assert got == {70: (1, 99, "VN"), 10: (1, 1, "VN")}


def test_summary_does_not_depend_on_row_order(spark):
    """N1 S10 bug: as doubles, 0.1+0.2+0.3 and 0.3+0.2+0.1 differ, so the two layouts' checksums did too."""
    def rows(values):
        return spark.createDataFrame(
            [(7, f"2024-01-05 0{h}:00:00", 21.0, 105.8, 2024, "pm25", "ok", v) for h, v in enumerate(values)],
            "station_id long, ts_utc string, lat double, lon double, year int, parameter string, "
            "qc_flag string, value double").withColumn("ts_utc", S.F.to_timestamp("ts_utc")).coalesce(1)
    assert (0.1 + 0.2) + 0.3 != (0.3 + 0.2) + 0.1
    a, b = S.hanoi_daily(rows([0.1, 0.2, 0.3])), S.hanoi_daily(rows([0.3, 0.2, 0.1]))
    assert S.summary(a) == S.summary(b)
