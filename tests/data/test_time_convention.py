"""Gate for rule B6 on real data: no record may contradict its declared time label, every station is proven.

Fails when a new station or a new period is added without evidence, or when OpenAQ changes its convention
and `aqp ingest openaq-periods` downloads an answer that shows it. Skipped without local evidence (CI).
"""
import pandas as pd
import pytest

from aqp.config import data_dir
from aqp.ingest.openaq_periods import station_ids
from aqp.profiling import timestamps as T

DATA = data_dir()
pytestmark = pytest.mark.skipif(not (DATA / "raw" / "openaq_api_periods").exists(),
                                reason="no local data (CI): run `aqp ingest openaq-periods`")


@pytest.fixture(scope="module")
def judged():
    return T.judge(T.sampled_records(DATA), pd.read_csv(DATA / "external" / "openaq_time_convention.csv"))


def test_no_record_contradicts_the_declared_label(judged):
    assert T.problems(judged, station_ids(DATA)) == []


def test_both_conventions_of_the_embassy_are_proven(judged):
    e = judged[judged.location_id == 7441]
    assert ((e.declared == "start") & (e.cls == "start")).sum() > 5000
    assert ((e.declared == "end") & (e.cls == "end")).sum() > 3000


def test_one_row_per_hour_in_the_hourly_table():
    h = pd.read_parquet(DATA / "interim" / "openaq_hourly.parquet", columns=["location_id", "parameter", "utc", "n_raw",
                                                                             "n_expected"])
    e = h[h.location_id == 7441]
    assert not e.duplicated(["parameter", "utc"]).any()
    assert (e.n_raw <= e.n_expected).all()  # the hour reported twice at the change is counted once
