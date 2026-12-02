"""analysis/method_check.py on made-up days with known answers; needs no project data."""
import numpy as np
import pandas as pd
import pytest

from aqp.analysis import method_check as mc
from aqp.analysis import q4m_tet_years as Q

NEW_YEARS = {2017: "2017-01-28", 2019: "2019-02-05"}


def _st(effect: float = 0.7, seed: int = 0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    parts = []
    for year in NEW_YEARS:
        dates = pd.date_range(f"{year - 1}-08-01", f"{year}-05-31")
        start, end, _ = Q.tet_period(year, NEW_YEARS)
        tet = (dates >= start) & (dates <= end)
        wind = rng.integers(1, 3, len(dates))
        value = 40 * np.exp(rng.normal(0, 0.15, len(dates))) * np.where(tet, effect, 1.0)
        parts.append(pd.DataFrame({"location_id": Q.STATION, "local_date": dates.date, "pm25": value,
                                   "wind_m2": wind, "rain_1mm": False, "blh_m2": 1, "fire_m2": 1}))
    return Q.prepare(pd.concat(parts, ignore_index=True))


def _residuals(st: pd.DataFrame, value: float = 0.05) -> pd.Series:
    return pd.Series(value, index=pd.DatetimeIndex(st.date))


def test_injection_moves_both_methods_by_exactly_the_injected_change():
    st = _st()
    special = Q.special_days(NEW_YEARS)
    res = _residuals(st)
    base = mc.periods(st, res, list(NEW_YEARS), special, NEW_YEARS)
    shifted = mc.periods(st, res, list(NEW_YEARS), special, NEW_YEARS, delta=-0.2)
    inj = mc.injection(base, shifted, -0.2)
    assert (inj.max_abs_error < 1e-9).all() and inj.same_matched_days.all()
    tet = base[base.kind == "tet"]
    assert len(tet) == 2 and tet.m.mean() == pytest.approx(np.log(0.7), abs=0.1)
    assert np.allclose(base.w, 0.05) and np.allclose(base.g, base.m - 0.05)
    assert base.near_tet.equals(base.days_from_tet.abs() <= mc.NEAR_DAYS)


def test_near_sets_fall_back_to_every_period_of_a_thin_year():
    df = pd.DataFrame({"year": [1] * 6 + [2] * 3, "kind": "placebo", "near_tet": [True] * 5 + [False] + [True, False, False],
                       "m": 0.0, "w": 0.0, "g": 0.0})
    sets, fallback = mc.near_sets(df)
    assert len(sets[1]) == 5 and len(sets[2]) == 3 and fallback == [2]


def test_gap_reading():
    placebo = pd.DataFrame({"year": [1] * 50 + [2] * 50, "kind": "placebo", "near_tet": True,
                            "g": np.r_[np.linspace(-1, 1, 50), np.linspace(-1, 1, 50)], "m": 0.0, "w": 0.0})
    tet = lambda gap: pd.DataFrame({"year": [1, 2], "kind": "tet", "near_tet": True, "g": gap, "m": gap, "w": 0.0})  # noqa: E731
    sets, _ = mc.near_sets(placebo)
    assert mc.gap(pd.concat([placebo, tet(0.0)]), sets, draws=2000)["reading"] == "typical for the time of year"
    assert mc.gap(pd.concat([placebo, tet(1.5)]), sets, draws=2000)["reading"] == "unusual at Tet"
