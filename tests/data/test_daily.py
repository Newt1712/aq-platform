"""Contract for data/processed/daily.parquet (transform/daily.py).

Each test encodes a rule from docs/problem.md 3.2 that would silently bias Q1/Q6 if broken.
Skipped when there is no local data (CI).
"""
import pandas as pd
import pytest

from aqp.config import TZ, data_dir
from aqp.transform.daily import MIN_HOURS, daily

DATA = data_dir()
DAILY = DATA / "processed" / "daily.parquet"
HOURLY = DATA / "processed" / "hourly_qc.parquet"
pytestmark = pytest.mark.skipif(not DAILY.exists(), reason="no local data (CI): run the pipeline first")


@pytest.fixture(scope="module")
def d():
    return pd.read_parquet(DAILY)


@pytest.fixture(scope="module")
def h():
    return pd.read_parquet(HOURLY)


def test_key_and_counts(d):
    assert not d.duplicated(["location_id", "parameter", "date"]).any()
    assert (d.n_hours <= 24).all()
    assert ((d.n_ok <= d.n_usable) & (d.n_usable <= d.n_hours)).all()


def test_value_only_on_valid_days(d):
    # a daily mean from 5 morning hours is not a daily mean (EPA 75 % rule)
    assert d.loc[d.n_usable < MIN_HOURS, "value"].isna().all()
    assert d.loc[d.n_usable >= MIN_HOURS, "value"].notna().all()
    assert d.loc[d.n_ok < MIN_HOURS, "value_ok"].isna().all()


def test_matches_hourly_table(d, h):
    # the table must be reproducible from the single source of truth
    assert d.n_hours.sum() == len(h)
    assert d.n_usable.sum() == (h.qc_level != "invalid").sum()


def test_invalid_hours_never_enter_the_mean():
    utc = pd.date_range("2024-01-14 17:00", periods=24, freq="h", tz="UTC")  # = 15/01 local day
    h = pd.DataFrame({"location_id": 1, "source": "x", "parameter": "pm25", "unit": "µg/m³", "utc": utc,
                      "value": [10.0] * 23 + [5000.0], "qc_level": ["ok"] * 23 + ["invalid"]})
    r = daily(h)
    assert len(r) == 1 and r.n_usable[0] == 23 and r.value[0] == 10.0


def test_day_is_local_calendar_day():
    # mistake to avoid: grouping by UTC date shifts 7 hours (00:00-06:59 local) into the previous day
    utc = pd.DatetimeIndex(["2024-01-15 16:00", "2024-01-15 17:00"], tz="UTC")
    h = pd.DataFrame({"location_id": 1, "source": "x", "parameter": "pm25", "unit": "µg/m³", "utc": utc,
                      "value": [1.0, 2.0], "qc_level": "ok"})
    r = daily(h)
    assert list(r.date.dt.strftime("%Y-%m-%d")) == ["2024-01-15", "2024-01-16"]
    assert pd.Timestamp("2024-01-15 17:00", tz="UTC").tz_convert(TZ).hour == 0


def test_known_fault_leaves_no_valid_day(d):
    # 2161292 Feb-Mar 2024 is a sensor fault (invalid): it must not produce daily values
    f = d[(d.location_id == 2161292) & (d.parameter == "pm25") & d.date.between("2024-02-01", "2024-03-31")]
    assert len(f) > 0 and f.value.isna().all()
