"""profiling/matchability.py: rules M1-M4 on made-up station-days, and the guarantee that it reads no PM2.5 value."""
import pandas as pd

from aqp.profiling import matchability as M

EVENTS = pd.DataFrame({"event": ["tet_2030"], "date_start": [pd.Timestamp("2030-03-01")],
                       "date_end": [pd.Timestamp("2030-03-02")], "makeup_workdays": ["2030-03-09"]})


def station_days(location=1, source="hanoi_network", hours=24):
    dates = pd.date_range("2030-01-01", "2030-05-01")
    return pd.DataFrame({"location_id": location, "source": source, "local_date": dates.date,
                         "event": [("tet_2030" if d.month == 3 and d.day <= 2 else None) for d in dates],
                         "pm25_hours": hours, "wind_m2": 1, "wind_t3": 1, "blh_m2": 1, "blh_t3": 1,
                         "rain_1mm": False, "wd_q4": "NE", "fire_m2": pd.array([1] * len(dates), dtype="Int8")})


def test_no_pm25_value_is_read():
    assert [c for c in M.COLUMNS if c.startswith("pm25")] == ["pm25_hours"]


def test_window_panel_and_controls():
    d = pd.concat([station_days(), station_days(2, hours=10)])  # station 2 never has a valid day
    d["date"] = pd.to_datetime(d.local_date)
    e = EVENTS.iloc[0]
    w = M.window_of(d, e)
    assert (w.date.min(), w.date.max()) == (pd.Timestamp("2030-01-18"), pd.Timestamp("2030-04-13"))
    assert M.panel(w, e, 0.70) == [1]
    c = M.controls(w[w.location_id == 1], e, {pd.Timestamp("2030-03-09")})
    gone = set(pd.date_range("2030-02-22", "2030-03-02")) | {pd.Timestamp("2030-03-09")}  # Tet gap, event, make-up
    assert not gone & set(c.date) and len(c) == w.date.nunique() - len(gone)


def test_matching_needs_three_controls_of_the_same_station_and_ignores_null_keys():
    d = station_days()
    d.loc[pd.to_datetime(d.local_date) == "2030-03-02", "wind_m2"] = 2  # no control has wind group 2
    out = M.matchability(d, EVENTS, {"tet_2030": 0.70}).set_index(["source", "scheme"])
    assert out.loc[("hanoi_network", "main"), ["matched_station_days", "matched_dates"]].tolist() == [1, 1]
    d["fire_m2"] = pd.array([pd.NA] * len(d), dtype="Int8")  # outage everywhere
    out = M.matchability(d, EVENTS, {"tet_2030": 0.70}).set_index(["source", "scheme"])
    assert out.loc[("hanoi_network", "main"), "matched_station_days"] == 0
    assert out.loc[("hanoi_network", "sens_no_fire"), "matched_station_days"] == 1
