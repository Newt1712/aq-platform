"""analysis/deweathering.py on made-up data with known answers; needs no project data."""
import numpy as np
import pandas as pd
import pytest

from aqp.analysis import deweathering as dw


def _hourly(days: int = 3, wind: float = 2.0) -> pd.DataFrame:
    utc = pd.date_range("2017-01-01", periods=24 * days, freq="h", tz="Asia/Ho_Chi_Minh").tz_convert("UTC")
    hour = np.arange(24 * days) % 24
    return pd.DataFrame({"utc": utc, "wind_speed_10m": wind, "wind_direction_10m": 90.0, "precipitation": 0.0,
                         "boundary_layer_height": np.where(hour < 7, 100.0, 800.0),
                         "temperature_2m": 15.0 + hour / 2, "relative_humidity_2m": 80.0,
                         "surface_pressure": 1015.0})


def test_daily_weather_uses_local_days_night_hours_and_the_daily_range():
    d = dw.daily_weather(_hourly())
    assert len(d) == 3 and d.blh_night.iloc[0] == 100.0 and d.blh_day.iloc[0] == 800.0
    assert d.temperature_range.iloc[0] == pytest.approx(11.5)
    # wind blowing FROM the east: the vector points west
    assert d.wind_u.iloc[0] == pytest.approx(-2.0) and d.wind_v.iloc[0] == pytest.approx(0.0, abs=1e-9)


def test_a_day_without_24_hours_is_empty():
    h = _hourly()
    h = h.drop(index=30)
    d = dw.daily_weather(h)
    assert d.iloc[1].isna().all() and d.iloc[[0, 2]].notna().all().all()


def test_lags_follow_the_calendar_and_dry_spells_are_counted():
    w = pd.DataFrame({"wind_speed": [1.0, 2.0, np.nan, 4.0], "rain": [5.0, 0.0, 0.0, 2.0], "blh_day": 1.0},
                     index=pd.date_range("2017-01-01", periods=4))
    f = dw.add_features(w)
    assert np.isnan(f.wind_speed_lag1.iloc[3]) and f.wind_speed_lag2.iloc[3] == 2.0
    assert f.days_since_rain.tolist() == [0, 1, 2, 0]
    assert dw.days_since_rain(pd.Series([0.0] * 20)).max() == dw.MAX_DRY


def _table(seed: int = 0) -> pd.DataFrame:
    """Four years. PM2.5 depends on the season, today's boundary layer and yesterday's wind (not today's)."""
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2016-01-01", "2019-12-31")
    w = pd.DataFrame({"wind_speed": rng.gamma(2, 1, len(idx)), "rain": rng.exponential(2, len(idx)),
                      "blh_day": rng.normal(700, 100, len(idx))}, index=idx)
    for c in ("wind_u", "wind_v", "temperature", "humidity", "pressure", "blh_night", "temperature_range"):
        w[c] = rng.normal(0, 1, len(idx))
    d = dw.add_features(w)
    d["log_fires"] = 0.0
    d["y"] = 3.5 + 0.6 * np.cos(2 * np.pi * idx.day_of_year / 365.25) - 0.4 * d.wind_speed_lag1.fillna(2) \
        - 0.004 * (d.blh_day - 700) + rng.normal(0, 0.1, len(idx))
    d["special"] = False
    d.loc["2017-01-25":"2017-02-02", "special"] = True
    d["month"] = idx.month
    return d


def test_cross_validation_never_learns_the_year_it_predicts():
    d = _table()
    pred, fitted = dw.cross_validate(d, {"M1": dw.FEATURES_M1})
    assert {y for y, _ in fitted} == {2016, 2017, 2018, 2019}
    # M0 of a year is the month mean of the OTHER years
    other = d[(d.index.year != 2016) & (d.month == 1) & ~d.special].y.mean()
    assert pred.M0["2016-01-15"] == pytest.approx(other)


def test_lagged_weather_shows_up_as_a_gain_of_m2_over_m1():
    d = _table()
    pred, _ = dw.cross_validate(d)
    se = dw.squared_errors(d, pred)
    assert se.loc["2017-01-30"].isna().all()  # special days are not scored
    table, tests = dw.scores(se, reps=200)
    t = tests.set_index("test")
    assert t.loc["D1_weather_beats_month_means", "verdict"] == "supported"
    assert t.loc["D2_accumulation_and_inversion_help", "verdict"] == "supported"
    lost = dw.blocks(se).set_index("without").lost
    assert lost["accumulation"] > lost["inversion_proxies"]


def test_r2_is_relative_to_the_baseline():
    assert dw.r2(np.array([1.0, 1.0]), np.array([2.0, 2.0])) == 0.5
    assert dw.r2(np.array([3.0, np.nan]), np.array([2.0, 2.0])) == -0.5
