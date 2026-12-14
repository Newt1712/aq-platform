"""platform/spark/firms.py: rules FN1-FN5 on tiny CSV files (local Spark). Runs in the Spark image."""
import gzip
import sys
from pathlib import Path

import pytest

pytest.importorskip("pyspark")
from pyspark.sql import SparkSession  # noqa: E402

for p in (Path(__file__).resolve().parents[2] / "platform" / "spark", Path(__file__).resolve().parents[2]):
    if (p / "firms.py").exists():
        sys.path.insert(0, str(p))
import firms as FI  # noqa: E402

VIIRS = "latitude,longitude,bright_ti4,scan,track,acq_date,acq_time,satellite,instrument,confidence,version,bright_ti5,frp,daynight"
MODIS = "latitude,longitude,brightness,scan,track,acq_date,acq_time,satellite,instrument,confidence,version,bright_t31,frp,daynight"


@pytest.fixture(scope="module")
def spark():
    s = (SparkSession.builder.master("local[2]").appName("test-firms")
         .config("spark.sql.session.timeZone", "UTC").config("spark.sql.shuffle.partitions", "4")
         .config("spark.ui.enabled", "false").getOrCreate())
    yield s
    s.stop()


def put(root: Path, sensor: str, name: str, header: str, rows: list[str]) -> None:
    d = root / "firms" / "area" / sensor
    d.mkdir(parents=True, exist_ok=True)
    with gzip.open(d / name, "wt", encoding="utf-8") as f:
        f.write("\n".join([header, *rows]) + "\n")


@pytest.fixture
def landing(tmp_path):
    put(tmp_path, "viirs-snpp", "VIIRS_SNPP_SP_2024-03-01_5d.csv.gz", VIIRS, [
        "21.0,105.8,330.0,0.4,0.4,2024-03-01,516,N,VIIRS,n,2.0,290.0,3.5,D",        # 05:16, FN1
        "21.1,105.9,340.0,0.4,0.4,2024-03-01,1304,N,VIIRS,h,2.0,291.0,4.5,N",
        "50.0,105.9,340.0,0.4,0.4,2024-03-01,1304,N,VIIRS,h,2.0,291.0,4.5,N",       # outside the box, FN4
    ])
    put(tmp_path, "viirs-snpp", "VIIRS_SNPP_NRT_2024-03-01_5d.csv.gz", VIIRS, [
        "21.0,105.8,331.0,0.4,0.4,2024-03-01,516,N,VIIRS,n,2.0NRT,290.0,3.6,D",     # same pixel as SP: SP wins, FN3
    ])
    put(tmp_path, "modis", "MODIS_SP_2024-03-01_5d.csv.gz", MODIS, [
        "21.0,105.8,310.0,1.0,1.0,2024-03-01,516,Terra,MODIS,25,6.1,290.0,10.0,D",   # 25 -> low, FN2
        "21.2,105.7,310.0,1.0,1.0,2024-03-02,300,Terra,MODIS,85,6.1,290.0,12.0,D",   # 85 -> high; no VIIRS that day
    ])
    return tmp_path.as_uri() + "/"


def test_rules_fn1_to_fn4(spark, landing):
    raw = FI.read_sensor(spark, landing, "viirs-snpp").unionByName(FI.read_sensor(spark, landing, "modis"))
    ev = {(r.sensor, r.latitude, str(r.ts_utc)): r for r in FI.events(raw).collect()}
    assert len(ev) == 4                                                    # outside box and NRT copy gone
    v = ev[("viirs-snpp", 21.0, "2024-03-01 05:16:00")]
    assert (v.frp, v.version, v.confidence_level) == (3.5, "2.0", "nominal")  # SP row kept
    assert ev[("viirs-snpp", 21.1, "2024-03-01 13:04:00")].confidence_level == "high"
    assert ev[("modis", 21.0, "2024-03-01 05:16:00")].confidence_level == "low"
    assert ev[("modis", 21.2, "2024-03-02 03:00:00")].confidence_level == "high"


def test_coverage_marks_a_viirs_outage(spark, landing):
    raw = FI.read_sensor(spark, landing, "viirs-snpp").unionByName(FI.read_sensor(spark, landing, "modis"))
    cov = {str(r.day): (r.n_viirs, r.n_modis, r.viirs_missing) for r in FI.coverage(FI.events(raw)).collect()}
    assert cov == {"2024-03-01": (2, 1, False), "2024-03-02": (0, 1, True)}


def test_rerun_gives_the_same_checksums(spark, landing, tmp_path):
    out = tmp_path.as_uri() + "/curated/"
    first = FI.run(spark, landing, out, True)
    assert first == FI.run(spark, landing, out, True)
    assert first["events"]["rows"] == 4 and first["coverage"]["rows"] == 2
