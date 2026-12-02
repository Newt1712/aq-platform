"""integrate/history_features.py on made-up data with known answers; needs no project data."""
import numpy as np
import pandas as pd
import pytest

from aqp.integrate import history_features as hf

CUTS = pd.DataFrame([{"variable": v, "season": s, "t1": t1, "median": m, "t2": t2}
                     for v, t1, m, t2 in (("wind_speed", 1.0, 2.0, 3.0), ("blh_day", 500.0, 700.0, 900.0))
                     for s in ("winter", "spring", "summer", "autumn")])


def _doc(hours: int, wind: float = 1.5, blh: float = 800.0) -> dict:
    times = pd.date_range("2016-12-31T00:00", periods=hours, freq="h").strftime("%Y-%m-%dT%H:%M").tolist()
    values = {k: [1.0] * hours for k in hf.weather.VARIABLES}
    values["wind_speed_10m"], values["boundary_layer_height"] = [wind] * hours, [blh] * hours
    values["precipitation"] = [0.0] * hours
    return {"latitude": 21.0, "longitude": 105.75, "utc_offset_seconds": 0,
            "hourly_units": dict(hf.weather.VARIABLES), "hourly": {"time": times, **values}}


def test_days_use_the_cut_points_given_to_them_not_their_own():
    days = hf.local_days(hf.weather_hourly(_doc(96)), CUTS, pd.Timestamp("2017-01-01"), pd.Timestamp("2017-01-02"))
    assert len(days) == 2
    # every day has the same wind: a refit on these days could not split them; the main cut points can
    assert (days.wind_m2 == 1).all() and (days.blh_m2 == 2).all() and not days.rain_1mm.any()


def test_pm25_days_outside_the_weather_days_are_dropped_and_counted():
    first, last = pd.Timestamp("2017-01-01"), pd.Timestamp("2017-01-02")
    days = hf.local_days(hf.weather_hourly(_doc(96)), CUTS, first, last)
    daily = pd.DataFrame({"location_id": 7441, "parameter": "pm25",
                          "date": pd.to_datetime(["2017-01-01", "2017-01-02", "2017-01-03"]),
                          "value": [1.0, np.nan, 2.0], "value_ok": [1.0, np.nan, 2.0], "n_usable": [24, 5, 24]})
    table, dropped = hf.join_pm25(daily, days, first, last)
    assert len(table) == 2 and dropped == 1 and table.wind_speed.notna().all()


def _table(valid=True):
    dates = pd.date_range("2016-12-01", "2017-03-31")
    return pd.DataFrame({"location_id": 7441, "local_date": dates.date, "valid": valid, "wind_m2": 1,
                         "rain_1mm": False, "blh_m2": 1})


def test_tet_matches_leaves_out_the_new_year_day_and_needs_three_controls():
    new_years = {2017: "2017-01-28"}
    out = hf.tet_matches(_table(), new_years).iloc[0]
    assert out.tet_days_valid == 8 and out.matched_weather_only == 8
    # +-42 days of 24/1..1/2 is 85 control days, less the 7 days before the event and 1 January
    assert out.control_days_valid == 2 * 42 - 7 - 1
    t = _table()
    t.loc[pd.to_datetime(t.local_date).between("2017-01-24", "2017-02-01"), "wind_m2"] = 2  # unseen weather
    assert hf.tet_matches(t, new_years).iloc[0].matched_weather_only == 0


def test_invalid_days_are_neither_events_nor_controls():
    t = _table()
    t.loc[pd.to_datetime(t.local_date) < "2017-01-28", "valid"] = False
    out = hf.tet_matches(t, {2017: "2017-01-28"}).iloc[0]
    assert out.tet_days_valid == 4 and out.control_days_valid == 42


def test_day_flags_keeps_what_the_matching_needs():
    t = _table().drop(columns="valid").assign(pm25=np.nan)
    flags = hf.day_flags(t)
    assert not flags.valid.any()
    assert len(hf.tet_matches(flags, {2017: "2017-01-28"})) == 1


def test_history_weather_must_be_the_city_cell():
    hf.city_cell_check({"latitude": 21.0, "longitude": 105.75})
    with pytest.raises(SystemExit):
        hf.city_cell_check({"latitude": 21.0, "longitude": 106.0})


def test_fires_by_year_counts_high_fire_days_without_outages():
    days = pd.DataFrame({"local_date": pd.to_datetime(["2017-01-01", "2017-01-02", "2017-01-03"]).date,
                         "fire_missing": [False, False, True], "fires_up_day": pd.array([0, 9, None], "Int32"),
                         "fire_m2": pd.array([1, 2, None], "Int8")})
    out = hf.fires_by_year(days).iloc[0]
    assert out.fire_missing_days == 1 and out.share_fire_high == 0.5
