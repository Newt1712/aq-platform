"""analysis/q1_extras.py rules E1-E4 on made-up data with a known answer."""
import numpy as np
import pandas as pd

from aqp.analysis import q1_cycles as Q
from aqp.analysis import q1_extras as E

EVENTS = pd.DataFrame({"date_start": [pd.Timestamp("2024-04-27")], "date_end": [pd.Timestamp("2024-05-01")],
                       "makeup_workdays": ["2024-05-04"]})


def city_hours(value_of):
    rows = [(d, h, value_of(d, h)) for d in Q.CALENDAR for h in range(24)]
    return pd.DataFrame(rows, columns=["date", "local_hour", "pm25"])


def test_weekday_tables_leave_out_holidays_and_count_days():
    label = Q.day_labels(EVENTS)
    day = pd.Series(Q.CALENDAR.day_of_week + 1.0, index=Q.CALENDAR)
    day[label == -1] = 1000.0  # must not enter
    t = E.weekday_tables(day, city_hours(lambda d, h: d.day_of_week + 1.0), label)
    w = t["by_weekday"].set_index("weekday")
    assert w["median"].tolist() == [1, 2, 3, 4, 5, 6, 7]
    assert w.days.sum() == (label >= 0).sum() and w.q75.max() == 7
    assert set(t["weekday_hour"].hour) == set(range(24))
    assert t["month_weekday_hour"].days.max() <= 5


def test_season_stretches_are_contiguous():
    season = pd.Series(Q.season_of(Q.CALENDAR).to_numpy(), index=Q.CALENDAR)
    winter = E.stretches(season.index[season == "winter"])
    assert [(p.min().month, len(p)) for p in winter] == [(2, 29), (12, 62)]  # Feb 2024, then Dec-Jan
    assert len(E.stretches(season.index[season == "summer"])) == 1


def test_hourly_interval_contains_the_median_and_needs_enough_days():
    label = Q.day_labels(EVENTS)
    season = pd.Series(Q.season_of(Q.CALENDAR).to_numpy(), index=Q.CALENDAR)
    rng = np.random.default_rng(0)
    ch = city_hours(lambda d, h: 20 + h + rng.normal(0, 3))
    ch = ch[~((ch.local_hour == 5) & (ch.date > pd.Timestamp("2024-02-05")))]  # hour 5: only a few days
    out = E.diurnal_ci(ch, label, season, reps=200)
    summer = out[(out.season == "summer") & (out.day_type == "weekday")].set_index("hour")
    assert len(summer) == 23 and 5 not in summer.index  # no summer value at all for hour 5
    assert ((summer.ci_low <= summer["median"]) & (summer["median"] <= summer.ci_high)).all()
    assert (summer.ci_high - summer.ci_low).max() < 5
    few = out[(out.season == "winter") & (out.hour == 5)]
    assert few.ci_low.isna().all() and (few.days < E.MIN_CI_DAYS).all()


def test_gap_check_compares_within_the_month():
    days = Q.CALENDAR
    network = pd.Series(1.0, index=days)
    gap = days.day.isin([3, 4, 5, 17, 18])
    network[gap] = np.nan
    seasonal = pd.Series(10.0 * days.month, index=days)  # strong season, nothing special on gap days
    dirty = seasonal + np.where(gap, 15.0, 0.0)
    noise = np.random.default_rng(0).normal(0, 1, len(days))
    out = E.gap_check(network, {"same": seasonal + noise, "dirty": dirty + noise}, reps=300).set_index("series")
    assert out.loc["same", "gap_days"] == int(gap.sum())
    assert out.loc["same", "finding"] == "no sign found" and abs(out.loc["same", "median_deviation"]) < 1
    assert out.loc["dirty", "finding"] == "sign of non-random loss" and 13 < out.loc["dirty", "median_deviation"] < 17


def test_calendar_keeps_every_day_and_marks_missing():
    d = pd.DataFrame({"location_id": [1, 2, 3, 7441], "source": ["hanoi_network"] * 3 + ["us_embassy"],
                      "parameter": "pm25", "date": pd.Timestamp("2024-03-01"), "value": [10.0, 20.0, 90.0, 40.0]})
    values, counts = E.calendar_values(d, Q.MIN_STATIONS)
    assert len(values) == 1461 and values.index.is_monotonic_increasing
    assert values.loc["2024-03-01"].tolist() == [20.0, 40.0]
    assert values.notna().sum().tolist() == [1, 1] and counts.sum() == 3
