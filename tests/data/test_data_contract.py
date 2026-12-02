"""Data contract for the hourly QC table. Each test encodes a mistake that was actually made
(or nearly made) in this project, so it cannot silently happen again.

Run after the pipeline:  python -m pytest -q   (skipped when there is no local data, e.g. on CI)
"""
import pandas as pd
import pytest

from aqp.config import REPORTS_DIR, TZ, data_dir

DATA = data_dir()
QC_TABLE = DATA / "processed" / "hourly_qc.parquet"
pytestmark = pytest.mark.skipif(not QC_TABLE.exists(), reason="no local data (CI): run the pipeline first")


@pytest.fixture(scope="module")
def qc():
    return pd.read_parquet(QC_TABLE)


@pytest.fixture(scope="module")
def stations():
    return pd.read_csv(DATA / "interim" / "stations.csv")


def test_hanoi_only(qc, stations):
    # mistake: a gap count once included Ho Chi Minh City stations
    assert not set(qc.location_id) & {7440, 3276359, 6068138}
    assert stations.lat.between(20.5, 21.4).all() and stations.lon.between(105.2, 106.1).all()
    assert set(qc.location_id) <= set(stations.location_id)


def test_no_sentinel_values(qc):
    # mistake: -999 / -9999 "no data" codes once inflated coverage (embassy 2019: 97% -> 60%)
    assert (qc.value > -50).all()


def test_window_and_key(qc):
    local = qc.utc.dt.tz_convert(TZ)
    assert local.min() >= pd.Timestamp("2022-11-01", tz=TZ)
    assert local.max() < pd.Timestamp("2026-11-01", tz=TZ)
    assert not qc.duplicated(["location_id", "parameter", "utc"]).any()
    assert str(qc.utc.dt.tz) == "UTC"


def test_units_and_sources(qc):
    assert set(qc.unit) == {"µg/m³"}
    assert set(qc.source) == {"us_embassy", "hanoi_network"}
    assert set(qc.loc[qc.location_id == 7441, "source"]) == {"us_embassy"}


def test_known_sensor_fault_is_invalid(qc):
    # mistake: the "February is unusually clean" observation came from this faulty sensor
    local = qc.utc.dt.tz_convert(TZ)
    fault = qc[(qc.location_id == 2161292) & (qc.parameter == "pm25") & (local.dt.year == 2024) & local.dt.month.isin([2, 3])]
    assert len(fault) > 500
    assert (fault.qc_level == "invalid").all()


def test_broken_station_never_ok(qc):
    # mistake: one broken station (values up to 4,988 µg/m³) pulled a pooled R² down to 0.12
    s = qc[(qc.location_id == 2161306) & (qc.parameter == "pm25")]
    assert len(s) > 0 and not (s.qc_level == "ok").any()


def test_extremes_are_invalid(qc):
    assert (qc.loc[(qc.parameter == "pm25") & (qc.value > 1000), "qc_level"] == "invalid").all()
    assert (qc.loc[(qc.parameter == "pm10") & (qc.value > 2000), "qc_level"] == "invalid").all()


def test_gas_faults_are_invalid(qc):
    # mistake: gases only had Q1 and Q3, so CO of about 1.5 µg/m³ for months passed as ok
    co, no2 = qc[qc.parameter == "co"], qc[qc.parameter == "no2"]
    assert (co.loc[co.value < 50, "qc_level"] == "invalid").all()
    assert (co.loc[co.value > 40000, "qc_level"] == "invalid").all()
    assert (no2.loc[no2.value > 500, "qc_level"] == "invalid").all()
    local = co.utc.dt.tz_convert(TZ)
    fault = co[(co.location_id == 2161306) & (local >= pd.Timestamp("2025-03-01", tz=TZ))
               & (local < pd.Timestamp("2025-07-01", tz=TZ))]
    # almost the whole stretch is below the floor; the rest stays flagged because the station is broken
    assert len(fault) > 1000 and (fault.value < 50).mean() > 0.9 and not (fault.qc_level == "ok").any()


def test_broken_station_gases_never_ok(qc):
    s = qc[(qc.location_id == 2161306) & qc.parameter.isin(["no2", "co", "o3", "so2"])]
    assert len(s) > 0 and not (s.qc_level == "ok").any()


def test_gas_rules_do_not_touch_pm(qc):
    pm = qc[qc.parameter.isin(["pm25", "pm10"])]
    assert not pm.qc_reasons.str.contains("Q9_|Q10_", regex=True).any()


def test_five_minute_stations_are_aggregated(qc):
    # three stations report every 5 minutes; taking the first value of each hour would be wrong
    five = qc[qc.location_id.isin([4946811, 4946812, 4946813])]
    assert (five.n_expected == 12).all()
    assert (five.n_raw <= 12).all()


def test_level_matches_reasons(qc):
    rules = pd.read_csv(REPORTS_DIR / "qc" / "qc_rules.csv")
    invalid = set(rules.rule[rules.level == "invalid"])
    reasons = qc.qc_reasons.fillna("").str.split(";")
    assert (qc.loc[qc.qc_level == "ok", "qc_reasons"].fillna("") == "").all()
    assert reasons[qc.qc_level == "invalid"].map(lambda r: bool(set(r) & invalid)).all()
    assert reasons[qc.qc_level == "suspect"].map(lambda r: not set(r) & invalid and r != [""]).all()
