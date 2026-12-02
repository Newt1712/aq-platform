"""analysis/q4_holidays.py on made-up station-days with known answers; needs no project data."""
import numpy as np
import pandas as pd
import pytest

from aqp.analysis.q4_holidays import dropped_offsets, effects, interval, placebo_starts, prepare, special_days

EVENTS = pd.DataFrame({"event": ["tet_2025", "le_30_4_2024", "tet_duong_lich_2025"],
                       "date_start": pd.to_datetime(["2025-01-25", "2024-04-27", "2025-01-01"]),
                       "date_end": pd.to_datetime(["2025-02-02", "2024-05-01", "2025-01-01"]),
                       "lunar_new_year_day": ["2025-01-29", np.nan, np.nan],
                       "makeup_workdays": [np.nan, "2024-05-04", np.nan]})
KEYS = ("wind_m2", "rain_1mm", "blh_m2", "fire_m2")


def _station_days(effect: float = 0.8, confound: float = 1.0) -> pd.DataFrame:
    """One station, Dec 2024 - Mar 2025. Event days have low wind; low-wind days are `confound` times dirtier."""
    dates = pd.date_range("2024-12-01", "2025-03-31")
    rng = np.random.default_rng(0)
    wind = rng.integers(1, 3, len(dates))
    tet = (dates >= "2025-01-25") & (dates <= "2025-02-02")
    wind[tet] = 1
    value = 40.0 * np.where(wind == 1, confound, 1.0) * np.where(tet, effect, 1.0)
    d = pd.DataFrame({"location_id": 1, "source": "hanoi_network", "local_date": dates.date, "pm25": value,
                      "pm25_ok": value, "pm25_hours": 24, "wind_m2": wind, "rain_1mm": False, "blh_m2": 1,
                      "fire_m2": 1, "wind_t3": 1, "blh_t3": 1, "wd_q4": "NE"})
    return prepare(d)


def test_special_days_cover_events_pre_tet_and_makeup():
    s = special_days(EVENTS)
    assert pd.Timestamp("2025-01-18") in s and pd.Timestamp("2025-01-24") in s
    assert pd.Timestamp("2025-01-17") not in s
    # 1 January is a special day itself, but the week before it is not a "pre-Tet" week
    assert pd.Timestamp("2025-01-01") in s and pd.Timestamp("2024-12-28") not in s
    assert pd.Timestamp("2024-05-04") in s and pd.Timestamp("2024-05-01") in s
    assert dropped_offsets(EVENTS.iloc[0]) == (4,) and dropped_offsets(EVENTS.iloc[0], True) == ()
    assert dropped_offsets(EVENTS.iloc[1]) == ()


def test_matching_removes_a_weather_confounder_that_raw_keeps():
    st = _station_days(effect=0.8, confound=1.5)
    e = EVENTS.iloc[0]
    r = effects(st, e.date_start, e.date_end, (4,), KEYS, special_days(EVENTS))
    assert r["matched"] == 8  # 9 days minus the new year day
    assert r["adj"] == pytest.approx(np.log(0.8))
    # raw compares the calm (dirtier) event days with days of every wind: the drop looks smaller than it is
    pool = st[st.date.between("2024-12-14", "2025-03-16") & ~st.date.between("2025-01-18", "2025-02-02")
              & (st.date != "2025-01-01")]
    assert r["raw"] == pytest.approx(np.log(40 * 0.8 * 1.5) - pool.y.mean())
    assert r["raw"] > r["adj"]


def test_too_few_controls_means_no_match():
    st = _station_days()
    st.loc[st.wind_m2 == "1", "y"] = np.where(st.date[st.wind_m2 == "1"] < "2025-01-25", np.nan,
                                              st.y[st.wind_m2 == "1"])
    st.loc[(st.date > "2025-02-02") & (st.wind_m2 == "1"), "y"] = np.nan
    e = EVENTS.iloc[0]
    r = effects(st, e.date_start, e.date_end, (4,), KEYS, special_days(EVENTS))
    assert r["matched"] == 0


def test_placebo_runs_avoid_special_days():
    s = special_days(EVENTS)
    starts = placebo_starts(9, s, pd.Timestamp("2025-01-01"), pd.Timestamp("2025-03-15"))
    for st in starts:
        assert not any(st + pd.Timedelta(days=i) in s for i in range(9))
    assert pd.Timestamp("2025-02-03") in starts and pd.Timestamp("2025-02-02") not in starts


def test_interval_subtracts_the_placebo_errors_and_needs_enough_of_them():
    errors = np.linspace(-0.2, 0.2, 101)
    lo, hi = interval(-0.3, errors)
    assert lo == pytest.approx(-0.3 - 0.19) and hi == pytest.approx(-0.3 + 0.19)
    assert np.isnan(interval(-0.3, errors[:10])[0])
