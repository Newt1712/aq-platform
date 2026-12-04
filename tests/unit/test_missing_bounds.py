"""analysis/missing_bounds.py on made-up days with known answers; needs no project data."""
import numpy as np
import pandas as pd
import pytest

from aqp.analysis import missing_bounds as B
from aqp.analysis import q1_cycles as Q1
from aqp.integrate.features_daily import season_of


def _weather(seed: int = 0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    idx = Q1.CALENDAR
    return B.codes(pd.DataFrame({"season": season_of(idx).to_numpy(), "wind_m2": rng.integers(1, 3, len(idx)),
                                 "blh_m2": rng.integers(1, 3, len(idx))}, index=idx))


def _city(w: pd.DataFrame, drop_bad_weather: float, seed: int = 1) -> pd.Series:
    """Weak-wind days are always above 50, others never; a share of the weak-wind days is missing."""
    rng = np.random.default_rng(seed)
    v = pd.Series(np.where(w.wind_m2 == 1, 80.0, 20.0), index=w.index)
    gone = (w.wind_m2 == 1) & (rng.random(len(w)) < drop_bad_weather)
    return v.mask(gone)


def test_weather_adjustment_undoes_missingness_that_depends_on_weather():
    w = _weather()
    truth = 100 * (w.wind_m2 == 1).mean()
    r = B.estimate(_city(w, 0.6), w, 50.0, B.SEASONS, reps=100)
    assert r["share_q6"] < truth - 10                       # plain share is biased low
    assert r["weather_adjusted"] == pytest.approx(truth, abs=0.5)
    assert r["lower_bound"] <= truth <= r["upper_bound"]


def test_no_missing_days_gives_equal_estimates_and_tight_bounds():
    w = _weather()
    r = B.estimate(_city(w, 0.0), w, 50.0, B.SEASONS, reps=100)
    assert r["missing_days"] == 0
    assert r["share_q6"] == pytest.approx(r["calendar_weighted"]) == pytest.approx(r["weather_adjusted"])
    assert r["lower_bound"] == pytest.approx(r["upper_bound"])


def test_calendar_weights_correct_uneven_months():
    w = _weather()
    v = pd.Series(np.where(w.index.month == 1, 80.0, 20.0), index=w.index)
    v[(w.index.month != 1) & (w.index.day > 5)] = np.nan          # other months keep only 5 days each
    r = B.estimate(v, w, 50.0, B.SEASONS, reps=100)
    assert r["calendar_weighted"] == pytest.approx(100 * 31 / len(w), abs=0.01)
    assert r["share_q6"] > r["calendar_weighted"] + 20


def test_thin_group_falls_back_to_the_season_share():
    e = np.array([1.0, 1.0, np.nan, 0.0, 0.0, 0.0])
    group = np.array([1, 1, 2, 3, 3, 3])
    season = np.zeros(6, int)
    weights = {1: (2, 0), 2: (1, 0), 3: (3, 0)}
    assert B.weighted(e, group, season, weights, minimum=2) == pytest.approx((2 * 1 + 1 * 0.4 + 0) / 6)
