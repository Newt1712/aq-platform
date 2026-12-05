"""analysis/descriptive.py on made-up days with known answers; needs no project data."""
import numpy as np
import pandas as pd
import pytest

from aqp.analysis import descriptive as D
from aqp.analysis import q1_cycles as Q1


def test_bland_altman_finds_a_constant_ratio_without_proportional_bias():
    rng = np.random.default_rng(0)
    emb = pd.Series(np.exp(rng.normal(3.5, 0.5, len(Q1.CALENDAR))), index=Q1.CALENDAR)
    net = emb * 0.77 * np.exp(rng.normal(0, 0.05, len(emb)))
    net[::10] = np.nan
    s, pairs = D.bland_altman(net, emb, reps=200)
    log = s.set_index("scale").loc["log"]
    assert log.ratio == pytest.approx(0.77, rel=0.02)
    assert log.ratio_ci_low < 0.77 < log.ratio_ci_high or abs(log.ratio - 0.77) < 0.01
    assert abs(log.slope) < 0.03
    assert log.days == len(pairs) == int(net.notna().sum())
    assert s.set_index("scale").loc["ug_m3", "slope"] < -0.1  # in ug/m3 the gap grows with the level


def test_theil_sen_ignores_an_outlier():
    t = np.arange(20, dtype=float)
    y = 0.5 * t
    y[3] = 100
    assert D.theil_sen(t, y) == pytest.approx(0.5)


def _embassy(trend: float, seed: int = 0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    dates = pd.date_range("2016-01-01", "2023-12-31")
    t = dates.year + dates.day_of_year / 365.25
    season = 0.6 * np.cos(2 * np.pi * (dates.day_of_year - 15) / 365.25)
    v = 40 * np.asarray(np.exp(season + trend * (t - 2016) + rng.normal(0, 0.3, len(dates))))
    v[(dates.year == 2019) & (dates.month <= 6)] = np.nan   # a gap: those months are not used
    return pd.DataFrame({"local_date": dates.date, "pm25": v})


def test_trend_recovers_a_known_decline_and_skips_thin_months():
    days = _embassy(trend=np.log(0.95))
    months = D.monthly_series(days)
    assert not months[months.month.str.startswith("2019-0")].iloc[:6].used.any()
    tr = D.trend(months, reps=200).iloc[0]
    assert tr.pct_per_year == pytest.approx(-5.0, abs=1.5)
    assert tr.ci_low < -5.0 < tr.ci_high
    flat = D.trend(D.monthly_series(_embassy(trend=0.0)), reps=200).iloc[0]
    assert flat.ci_low < 0 < flat.ci_high


def test_distribution_bands_add_up():
    c = pd.Series([10.0, 20, 30, 40, 60, 80, np.nan], index=Q1.CALENDAR[:7])
    dist, bins = D.distribution({"hanoi_network": c})
    assert dist.days.iloc[0] == 6 and bins.days.sum() == 6
    assert bins.set_index("band").days.tolist() == [1, 1, 1, 1, 1, 1]


def test_scale_factor_from_slope_and_from_effect_pairs():
    ba = pd.DataFrame({"scale": ["log"], "slope": [0.146], "slope_ci_low": [0.093], "slope_ci_high": [0.198]})
    q2 = pd.DataFrame({"source": ["hanoi_network", "us_embassy"], "variant": "main", "contrast": "wind_blh_2groups",
                       "percent": [39.855, 32.127]})
    f = D.scale_factor(ba, None, q2).set_index("item")
    assert f.loc["predicted from Bland-Altman slope", "factor"] == pytest.approx(1.157, abs=0.002)
    assert f.loc["Q2 weak wind + low BLH", "factor"] == pytest.approx(np.log(1.39855) / np.log(1.32127))
