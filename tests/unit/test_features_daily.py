"""Rules of integrate/features_daily.py on hand-made days (no data, no network)."""
import numpy as np
import pandas as pd
import pytest

from aqp.config import MAIN_END, MAIN_START, TZ
from aqp.integrate.features import connect
from aqp.integrate.features_daily import (COLUMNS, FIRE_COLS, build, calendar, cut_points, daily_fires,
                                          daily_weather, fire_cut_points, fire_level, groups, season_of)

DAY1 = pd.Timestamp("2024-03-01", tz=TZ)  # a Friday in spring
D1, D2 = DAY1.date(), (DAY1 + pd.Timedelta(days=1)).date()
HOURS = pd.date_range(DAY1.tz_convert("UTC"), periods=48, freq="h")  # two local days: 17:00 UTC 29/2 onwards
LOCAL_HOUR = HOURS.tz_convert(TZ).hour


def weather(**cols) -> pd.DataFrame:
    w = pd.DataFrame({"location_id": 1, "utc": HOURS, "grid_lat": 21.0, "grid_lon": 105.75, "wind_speed_10m": 2.0,
                      "wind_direction_10m": 0.0, "precipitation": 0.0, "boundary_layer_height": 500.0})
    for k, v in cols.items():
        w[k] = v
    return w


def test_day_is_the_local_date_over_all_24_hours():
    d = daily_weather(weather(wind_speed_10m=np.r_[np.full(24, 1.0), np.full(24, 3.0)]))
    assert d.local_date.tolist() == [D1, D2]  # 17:00 UTC on 29/2 is already 1/3 in Hanoi
    assert d.wind_speed.tolist() == [1.0, 3.0]


def test_wind_direction_is_the_mean_vector():
    wd = np.r_[np.tile([350.0, 10.0], 12), np.tile([90.0, 270.0], 12)]
    d = daily_weather(weather(wind_direction_10m=wd))
    first, second = d.iloc[0], d.iloc[1]
    assert min(first.wind_dir, 360 - first.wind_dir) < 1e-6  # north; a plain mean of the angles gives 180
    assert first.wind_steadiness == pytest.approx(np.cos(np.radians(10)))
    assert second.wind_steadiness < 1e-9  # east and west cancel: no direction that day


def test_rain_is_rounded_and_blh_uses_local_hours_9_to_17():
    # the hours of a real station-day (2161305, 2024-01-20): a groupby sum gives 0.9999999999999999
    rain = np.r_[[0, .1, 0, 0, .1, .1, .2, .1, .1], np.zeros(9), [.2, .1], np.zeros(28)]
    blh = np.where((LOCAL_HOUR >= 9) & (LOCAL_HOUR <= 17), LOCAL_HOUR * 100.0, 99999.0)
    d = daily_weather(weather(precipitation=rain, boundary_layer_height=blh))
    assert d.rain.tolist() == [1.0, 0.0]
    assert d.blh_day.tolist() == [1300.0, 1300.0]  # mean of 900..1700: both ends in, no other hour


def test_incomplete_day_is_refused():
    with pytest.raises(SystemExit):
        daily_weather(weather().iloc[:-1])
    with pytest.raises(SystemExit):
        daily_weather(weather(precipitation=np.r_[np.nan, np.zeros(47)]))


def test_cut_points_come_from_the_main_period_only_and_apply_to_every_day():
    dates = pd.date_range(MAIN_START.date() - pd.Timedelta(days=40), MAIN_END.date() + pd.Timedelta(days=40)).date
    days = pd.DataFrame({"location_id": 1, "local_date": dates})
    days["season"] = season_of(days.local_date).to_numpy()
    inside = (days.local_date >= MAIN_START.date()) & (days.local_date < MAIN_END.date())
    rng = np.random.default_rng(0)
    days["wind_speed"] = np.where(inside, rng.uniform(0, 3, len(days)), 100.0)  # outside values would move them
    days["blh_day"] = np.where(inside, rng.uniform(200, 1500, len(days)), 9999.0)
    cuts = cut_points(days).set_index(["variable", "season"])
    winter = days[inside & (days.season == "winter")].wind_speed
    assert cuts.loc[("wind_speed", "winter"), "t1"] == round(winter.quantile(1 / 3), 2)
    assert cuts.loc[("wind_speed", "winter"), "station_days"] == len(winter)
    assert cuts.t2.max() < 1500  # nothing from outside the main period
    g = groups(days.assign(rain=0.0, wind_dir=0.0), cuts.reset_index())
    assert (g.loc[~inside, ["wind_t3", "blh_t3"]] == 3).all().all()  # applied outside it, by season
    with pytest.raises(SystemExit):
        cut_points(days[days.season != "spring"])  # a season without cut points


def test_groups_at_the_edges():
    cuts = pd.DataFrame({"variable": ["wind_speed", "blh_day"], "season": "spring",
                         "t1": [1.0, 500.0], "median": [1.5, 600.0], "t2": [2.0, 700.0]})
    d = pd.DataFrame({"season": "spring", "wind_speed": [1.0, 1.01, 1.5, 1.51, 2.0, 2.01], "blh_day": 600.0,
                      "rain": [0.0, 0.1, 0.9, 1.0, 5.0, 0.0],
                      "wind_dir": [0.0, 89.99, 90.0, 180.0, 270.0, 359.99]})
    g = groups(d, cuts)
    assert g.wind_t3.tolist() == [1, 2, 2, 2, 2, 3]  # a value on a cut point goes to the lower group
    assert g.wind_m2.tolist() == [1, 1, 1, 2, 2, 2]
    assert g.blh_t3.tolist() == [2] * 6 and g.blh_m2.tolist() == [1] * 6
    assert g.rain_1mm.tolist() == [False, False, False, True, True, False]
    assert g.rain_01mm.tolist() == [False, True, True, True, True, False]
    assert g.wd_q4.tolist() == ["NE", "NE", "SE", "SW", "NW", "NW"]
    s8 = groups(d.assign(wind_dir=[22.49, 22.5, 337.49, 337.5, 180.0, np.nan]), cuts).wd_8
    assert s8.iloc[:5].tolist() == ["N", "NE", "NW", "N", "S"] and pd.isna(s8.iloc[5])
    with pytest.raises(SystemExit):
        groups(d.assign(season="winter"), cuts)


def fire_world(outage_utc_day=None):
    """Wind from the north all day; one upwind fire late on local day 1, one just after local midnight."""
    con = connect()
    con.register("weather_hourly", weather())
    con.register("fire_points", pd.DataFrame({
        "sensor": "viirs-snpp", "usable": True, "bearing_deg": 10.0, "region": "north_mountains", "within_300km": True,
        "utc": [pd.Timestamp("2024-03-01 16:30", tz="UTC"),    # 23:30 local on 1/3
                pd.Timestamp("2024-03-01 17:30", tz="UTC")]}))  # 00:30 local on 2/3
    days = pd.DataFrame({"date": pd.date_range("2024-02-29", "2024-03-02").date})
    days["snpp_missing"] = days.date == outage_utc_day
    con.register("fire_days", days)
    return daily_fires(con, DAY1, DAY1 + pd.Timedelta(days=2)).set_index("local_date")


def test_fires_are_counted_by_local_day():
    f = fire_world()
    assert f.index.tolist() == [D1, D2]
    assert f.fires_north_mountains_day.tolist() == [1, 1] and f.fires_north_mountains_up_day.tolist() == [1, 1]
    assert f.fires_rrd_day.tolist() == [0, 0] and not f.fire_missing.any()


def test_outage_day_is_null_not_zero():
    f = fire_world(outage_utc_day=pd.Timestamp("2024-03-02").date())  # touches local 2/3 only
    assert not f.loc[D1, "fire_missing"] and f.loc[D1, "fires_r300_day"] == 1
    assert f.loc[D2, "fire_missing"] and f.loc[D2, list(FIRE_COLS)].isna().all()


def spine_inputs():
    daily = pd.DataFrame({"location_id": 1, "source": "hanoi_network", "parameter": ["pm25", "pm25", "no2"],
                          "unit": "µg/m³", "date": pd.to_datetime([D1, D2, D1]), "n_hours": [24, 5, 24],
                          "n_usable": [24, 5, 24], "n_ok": [24, 5, 24], "value": [40.0, np.nan, 10.0],
                          "value_ok": [40.0, np.nan, 10.0]})
    fh = pd.DataFrame({"location_id": 1, "local_date": [D1, D1, D2], "source": "hanoi_network", "zone": "urban",
                       "dow": [5, 5, 6], "season": "spring", "season2": "dry", "event": None,
                       "workday": [True, True, False]})
    days = daily_weather(weather())
    days["season"] = season_of(days.local_date).to_numpy()
    cuts = pd.DataFrame({"variable": ["wind_speed", "blh_day"], "season": "spring",
                         "t1": [1.0, 400.0], "median": [1.5, 450.0], "t2": [2.5, 600.0]})
    fires = pd.DataFrame({"local_date": [D1, D2], **{c: pd.array([3, 0], dtype="Int32") for c in FIRE_COLS},
                          "fires_up_day": pd.array([6, 0], dtype="Int32"), "fire_m2": pd.array([2, 1], dtype="Int8"),
                          "fire_missing": False})
    return daily, fh, groups(days, cuts), fires


def test_fire_level_uses_the_upwind_sum_of_the_two_regions_and_calendar_day_medians():
    dates = pd.date_range(MAIN_START.date(), MAIN_END.date(), inclusive="left").date
    n = len(dates)
    f = pd.DataFrame({"local_date": dates, "fires_rrd_up_day": pd.array([1] * n, dtype="Int32"),
                      "fires_north_mountains_up_day": pd.array(np.arange(n) % 5, dtype="Int32"),
                      "fire_missing": False})
    f.loc[:2, "fire_missing"] = True
    f.loc[:2, ["fires_rrd_up_day", "fires_north_mountains_up_day"]] = pd.NA
    cuts = fire_cut_points(f)
    assert cuts.days.sum() == n - 3  # outage days do not enter the medians
    median = cuts.set_index("season")["median"]
    out = fire_level(f, cuts)
    assert out.loc[:2, ["fires_up_day", "fire_m2"]].isna().all().all()
    got = out.iloc[3:]
    total = (got.fires_rrd_up_day + got.fires_north_mountains_up_day).astype(int)
    assert (got.fires_up_day.astype(int) == total).all()
    above = total.to_numpy() > season_of(got.local_date).map(median).to_numpy()  # on the median = low
    assert (got.fire_m2.astype(int).to_numpy() == 1 + above).all()


def test_spine_is_the_pm25_days_and_invalid_days_stay():
    daily, fh, days, fires = spine_inputs()
    out = build(daily, calendar(fh), days, fires)
    assert list(out.columns) == COLUMNS
    assert out.local_date.tolist() == [D1, D2]  # the NO2 row adds nothing
    assert out.pm25.iloc[0] == 40 and np.isnan(out.pm25.iloc[1]) and out.pm25_hours.tolist() == [24, 5]
    assert out.wind_t3.tolist() == [2, 2] and out.fires_rrd_day.tolist() == [3, 0]


def test_every_join_must_find_its_row():
    daily, fh, days, fires = spine_inputs()
    with pytest.raises(SystemExit):
        build(daily, calendar(fh[fh.local_date == D1]), days, fires)  # no calendar for day 2
    with pytest.raises(SystemExit):
        build(daily, calendar(fh), days.iloc[:1], fires)  # no weather for day 2
    with pytest.raises(SystemExit):
        build(daily, calendar(fh), days, fires.iloc[:1])  # no fire row for day 2
    with pytest.raises(SystemExit):
        build(daily, calendar(fh.assign(season="winter")), days, fires)  # the two season rules disagree


def test_calendar_must_not_change_within_a_day():
    _, fh, _, _ = spine_inputs()
    with pytest.raises(SystemExit):
        calendar(fh.assign(event=["tet", None, None]))
