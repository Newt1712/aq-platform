"""analysis/q1_cycles.py rules Y1-Y4 on made-up data with a known answer."""
import numpy as np
import pandas as pd

from aqp.analysis import q1_cycles as Q

EVENTS = pd.DataFrame({"date_start": [pd.Timestamp("2024-04-27")], "date_end": [pd.Timestamp("2024-05-01")],
                       "makeup_workdays": ["2024-05-04"]})


def daily(values_by_station):
    return pd.concat([pd.DataFrame({"location_id": i, "source": "hanoi_network", "parameter": "pm25",
                                    "date": Q.CALENDAR, "value": v}) for i, v in values_by_station.items()])


def test_city_value_needs_three_stations_and_keeps_the_calendar():
    v = np.full(len(Q.CALENDAR), 10.0)
    few = np.where(np.arange(len(v)) < 5, np.nan, 30.0)
    city = Q.city_daily(daily({1: v, 2: v + 10, 3: few}), "hanoi_network")
    assert city.index.equals(Q.CALENDAR)
    assert city.iloc[:5].isna().all() and (city.iloc[5:] == 20).all()  # median of 10, 20, 30


def test_holidays_and_makeup_days_are_left_out():
    lab = Q.day_labels(EVENTS)
    assert (lab[pd.date_range("2024-04-27", "2024-05-01")] == -1).all() and lab["2024-05-04"] == -1
    assert lab["2024-05-02"] == 1 and lab["2024-05-05"] == 0  # a Thursday, a Sunday


def test_week_test_finds_a_real_difference_and_not_an_absent_one():
    lab = Q.day_labels(EVENTS)
    noise = np.random.default_rng(0).normal(0, 1, len(Q.CALENDAR))
    higher = pd.Series(30 + 5 * (lab.to_numpy() == 1) + noise, index=Q.CALENDAR)
    r = Q.week_test(higher, lab, reps=300)
    assert 4 < r["difference"] < 6 and r["ci_low"] > 0 and r["verdict"] == "supported"
    same = pd.Series(30 + noise, index=Q.CALENDAR)
    assert Q.week_test(same, lab, reps=300)["verdict"] == "not supported"


def test_season_test_sign_decides():
    month = Q.CALENDAR.month
    city = pd.Series(np.where(month.isin([12, 1]), 60.0, 20.0), index=Q.CALENDAR)
    r = Q.season_test(city, reps=100)
    assert (r["difference"], r["a_days"], r["b_days"], r["verdict"]) == (40, 62, 92, "consistent")
    assert Q.season_test(80 - city, reps=100)["verdict"] == "inconsistent"


def test_diurnal_curve_and_peaks():
    dates = pd.date_range("2024-06-03", "2024-06-09").date  # one summer week
    shape = {h: 10.0 + (20 if h == 7 else 0) + h / 10 for h in range(24)}  # morning peak; evening rises to 23 h
    h = pd.DataFrame([{"location_id": s, "source": "hanoi_network", "local_date": d, "local_hour": hr,
                       "season": "summer", "pm25": shape[hr] + s, "pm25_qc": "ok"}
                      for s in (1, 2, 3) for d in dates for hr in range(24)])
    curve = Q.diurnal(h, Q.day_labels(EVENTS), "hanoi_network", lambda q: q != "invalid")
    assert set(curve.day_type) == {"weekday", "weekend"} and curve[curve.day_type == "weekend"].days.max() == 2
    p = Q.peaks(curve).set_index(["day_type", "peak"])
    assert p.loc[("weekday", "morning"), ["hour", "at_edge"]].tolist() == [7, False]
    assert p.loc[("weekday", "evening"), ["hour", "at_edge"]].tolist() == [23, True]
