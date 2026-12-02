"""analysis/q6_exceedance.py on made-up days with known answers; needs no project data."""
import numpy as np
import pandas as pd
import pytest

from aqp.analysis.q1_cycles import CALENDAR
from aqp.analysis.q6_exceedance import (exceeds, majority_test, qcvn_level, who_levels, winter_test,
                                        winters)
from aqp.integrate.features_daily import season_of

THRESHOLDS = pd.DataFrame([
    *[{"standard": "WHO2021", "pollutant": "pm25", "averaging": "24h", "level": k, "value": v,
       "valid_from": np.nan, "valid_to": np.nan}
      for k, v in {"AQG": 15, "IT4": 25, "IT3": 37.5, "IT2": 50, "IT1": 75}.items()],
    {"standard": "WHO2021", "pollutant": "pm25", "averaging": "annual", "level": "AQG", "value": 5,
     "valid_from": np.nan, "valid_to": np.nan},
    {"standard": "QCVN05:2023", "pollutant": "pm25", "averaging": "24h", "level": "limit", "value": 50,
     "valid_from": np.nan, "valid_to": "2025-12-31"},
    {"standard": "QCVN05:2023", "pollutant": "pm25", "averaging": "24h", "level": "limit", "value": 45,
     "valid_from": "2026-01-01", "valid_to": np.nan},
])


def test_levels_and_the_qcvn_change_date():
    assert who_levels(THRESHOLDS) == {"AQG": 15.0, "IT4": 25.0, "IT3": 37.5, "IT2": 50.0, "IT1": 75.0}
    q = qcvn_level(THRESHOLDS, pd.DatetimeIndex(["2025-12-31", "2026-01-01"]))
    assert q.tolist() == [50.0, 45.0]
    gap = THRESHOLDS[~((THRESHOLDS.standard == "QCVN05:2023") & (THRESHOLDS.value == 45))]
    with pytest.raises(SystemExit):
        qcvn_level(gap, pd.DatetimeIndex(["2026-01-01"]))


def test_exactly_at_the_level_is_not_an_exceedance_and_missing_stays_missing():
    city = pd.Series([15.0, 15.0001, np.nan, 3.0])
    e = exceeds(city, 15.0)
    assert e[:2].tolist() == [0.0, 1.0] and np.isnan(e[2]) and e[3] == 0.0


def test_majority_uses_days_with_a_value_as_denominator():
    v = np.where(np.arange(len(CALENDAR)) % 3 == 0, 30.0, 10.0)  # one day in three above
    v[::2] = np.nan
    city = pd.Series(v, index=CALENDAR)
    r = majority_test(city, 15.0, reps=50)
    expected = (v[~np.isnan(v)] > 15).mean()
    assert r["share"] == pytest.approx(100 * expected)
    assert r["days"] == int((~np.isnan(v)).sum())
    assert r["verdict"] == "inconsistent"


def test_winter_test_finds_a_real_difference_and_rejects_a_tie():
    season = season_of(CALENDAR).to_numpy()
    higher = pd.Series(np.where(season == "winter", 60.0, 10.0), index=CALENDAR)
    w = winter_test(higher, 15.0, reps=50)
    assert w.difference.tolist() == pytest.approx([100.0] * 3) and (w.comparison == "supported").all()
    tie = pd.Series(np.where(season == "summer", 10.0, 60.0), index=CALENDAR)
    w = winter_test(tie, 15.0, reps=50)
    assert w.set_index("other").comparison.to_dict() == {"spring": "not supported", "summer": "supported",
                                                         "autumn": "not supported"}


def test_winters_count_only_complete_winters_and_both_qcvn_versions():
    days = pd.date_range("2025-11-01", "2026-03-31")
    values = pd.DataFrame({"hanoi_network": 47.0, "us_embassy": np.nan}, index=days)
    counts = pd.Series(4, index=days)
    w = winters(values, counts, who_levels(THRESHOLDS), qcvn_level(THRESHOLDS, days))
    net = w[w.source == "hanoi_network"].iloc[0]
    assert w.winter.unique().tolist() == ["2025-26"] and net.calendar_days == 90
    dec = 31 / 90  # December 2025 is under the 50 limit, January-February 2026 under 45
    assert net.pct_above_QCVN == pytest.approx(100 * (1 - dec)) and net.pct_above_QCVN45 == pytest.approx(100.0)
    assert np.isnan(w[w.source == "us_embassy"].iloc[0].pct_above_AQG)
