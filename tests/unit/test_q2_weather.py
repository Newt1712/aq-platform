"""analysis/q2_weather.py on made-up days with known answers; needs no project data."""
import numpy as np
import pandas as pd
import pytest

from aqp.analysis.q1_cycles import CALENDAR
from aqp.analysis.q2_weather import (PRIMARY, cells_table, contrast, cv_predictions, group_counts, variance,
                                     verdict)
from aqp.integrate.features_daily import season_of


def _days(seed: int = 1) -> pd.DataFrame:
    """Random weather groups over the main-period calendar."""
    rng = np.random.default_rng(seed)
    n = len(CALENDAR)
    d = pd.DataFrame({"season": season_of(CALENDAR).to_numpy()}, index=CALENDAR)
    for var in ("wind", "blh"):
        d[f"{var}_t3"] = rng.integers(1, 4, n)
        d[f"{var}_m2"] = rng.integers(1, 3, n)
    d["rain_1mm"] = rng.random(n) < 0.4
    d["rain_01mm"] = d.rain_1mm | (rng.random(n) < 0.2)
    d["wind_steadiness"] = rng.random(n)
    return d


def test_counts_take_only_flags():
    days = _days()
    with pytest.raises(SystemExit):
        group_counts(days, pd.Series(10.0, index=CALENDAR))
    has = pd.Series(True, index=CALENDAR)
    t = group_counts(days, has)
    rain = t[t.definition == "rain_1mm"].set_index("season")
    assert (rain.bad_days + rain.good_days == rain.days).all()
    assert rain.days.sum() == len(CALENDAR)
    nothing = group_counts(days, ~has)
    assert nothing.days.sum() == 0 and not nothing.enough.any()


def test_contrast_recovers_a_known_ratio():
    days = _days()
    bad = (days.wind_m2 == 1) & (days.blh_m2 == 1)
    city = pd.Series(np.where(bad, 20.0, 10.0), index=CALENDAR)
    total, seasons = contrast(days, city, PRIMARY, require_all=True, reps=50)
    assert total["percent"] == pytest.approx(100.0)
    assert (total["ci_low"], total["ci_high"]) == (pytest.approx(100.0), pytest.approx(100.0))
    assert total["verdict"] == "supported" and len(total["seasons"].split()) == 4
    assert seasons.difference.tolist() == pytest.approx([10.0] * 4)


def test_every_season_weighs_the_same_and_levels_do_not():
    days = _days()
    bad = (days.wind_m2 == 1) & (days.blh_m2 == 1)
    level = days.season.map({"winter": 100.0, "spring": 10.0, "summer": 10.0, "autumn": 10.0})
    ratio = days.season.map({"winter": 16.0, "spring": 1.0, "summer": 1.0, "autumn": 1.0})
    city = pd.Series(np.where(bad, level * ratio, level), index=CALENDAR)
    total, _ = contrast(days, city, PRIMARY, require_all=True, reps=20)
    assert total["percent"] == pytest.approx(100.0)  # geometric mean of 16, 1, 1, 1 is 2


def test_a_thin_season_is_left_out_and_the_primary_refuses():
    days = _days()
    winter_good = (days.season == "winter") & (days.wind_m2 == 2) & (days.blh_m2 == 2)
    days.loc[winter_good, "blh_m2"] = 1
    city = pd.Series(10.0, index=CALENDAR)
    with pytest.raises(SystemExit):
        contrast(days, city, PRIMARY, require_all=True, reps=20)
    total, seasons = contrast(days, city, PRIMARY, reps=20)
    assert total["seasons"] == "spring summer autumn"
    assert seasons.set_index("season").enough.to_dict()["winter"] is False


def test_a_day_filter_removes_days_without_moving_the_calendar():
    days = _days()
    city = pd.Series(10.0, index=CALENDAR)
    total, _ = contrast(days[days.wind_steadiness >= 0.2], city, "rain_1mm", reps=20)
    kept = (days.wind_steadiness >= 0.2).sum()
    assert total["bad_days"] + total["good_days"] == kept


@pytest.mark.parametrize("estimate, low, high, expected", [
    (10.0, 2.0, 20.0, "supported"), (10.0, -1.0, 20.0, "not supported"), (-10.0, -20.0, -2.0, "contradicted"),
    (5.0, 0.0, 9.0, "not supported")])
def test_verdict_rule(estimate, low, high, expected):
    assert verdict(estimate, low, high) == expected


def test_the_held_out_week_is_never_learned_from():
    """A cell that exists in one week only has nothing to learn from, so it falls back to the season mean."""
    index = pd.date_range("2024-06-03", periods=28, freq="D")
    week = pd.Series(np.repeat([0, 1, 2, 3], 7), index=index)
    y = pd.Series(week.to_numpy(dtype=float), index=index)
    p = cv_predictions(y, pd.Series("summer", index=index), week.astype(str), week)
    assert p.fallback.all()
    assert p.model.equals(p.base)
    assert p.base.iloc[0] == pytest.approx(2.0)  # mean of weeks 1, 2, 3


def test_variance_is_high_for_a_real_effect_and_not_positive_for_noise():
    days = _days()
    effect = np.exp(np.where(days.wind_m2 == 1, 1.0, 0.0) + np.where(days.rain_1mm, -0.5, 0.0))
    rng = np.random.default_rng(3)
    real, by_season = variance(days, pd.Series(10 * effect * np.exp(rng.normal(0, 0.05, len(CALENDAR))),
                                               index=CALENDAR), reps=30)
    assert real["r2_cv"] > 0.95 and len(by_season) == 4
    noise, _ = variance(days, pd.Series(10 * np.exp(rng.normal(0, 0.5, len(CALENDAR))), index=CALENDAR), reps=30)
    assert noise["r2_cv"] < 0.03 < noise["r2_in_sample"]  # in-sample is inflated by the number of cells


def test_cells_hide_the_median_of_thin_cells():
    days = _days()
    t = cells_table(days, pd.Series(10.0, index=CALENDAR))
    assert len(t) == 4 * 2 * 2 * 2 and t.days.sum() == len(CALENDAR)
    assert t[t.days < 5]["median"].isna().all() and t[t.days >= 5]["median"].notna().all()
