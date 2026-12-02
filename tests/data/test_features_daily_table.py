"""Contract for data/processed/features_daily.parquet and reports/weather_groups.csv (integrate/features_daily.py).

Skipped when there is no local data (CI). The daily weather and the cut points are recomputed here a second
way (complex numbers for the wind vector, plain pandas for the rest) and compared with the pipeline's.
"""
import numpy as np
import pandas as pd
import pytest

from aqp.config import MAIN_END, MAIN_START, REPORTS_DIR, TZ, data_dir
from aqp.integrate.features_daily import CALENDAR, COLUMNS, FIRE_COLS

P = data_dir() / "processed"
OUT = P / "features_daily.parquet"
pytestmark = pytest.mark.skipif(not OUT.exists(), reason="no local data (CI): run the pipeline first")
KEYS = ["location_id", "local_date"]
MONTH_SEASON = {12: "winter", 1: "winter", 2: "winter", 3: "spring", 4: "spring", 9: "autumn", 10: "autumn",
                11: "autumn"}  # every other month is summer


@pytest.fixture(scope="module")
def f():
    return pd.read_parquet(OUT)


@pytest.fixture(scope="module")
def wday():
    """Every station-day of weather_hourly, recomputed without the pipeline code."""
    w = pd.read_parquet(P / "weather_hourly.parquet")
    local = w.utc.dt.tz_convert(TZ)
    w["local_date"] = local.dt.date
    w["z"] = w.wind_speed_10m * np.exp(1j * np.radians(w.wind_direction_10m))  # points to where the wind comes from
    w["blh9_17"] = w.boundary_layer_height.where((local.dt.hour >= 9) & (local.dt.hour <= 17))
    d = (w.groupby(KEYS)
          .agg(ws=("wind_speed_10m", "mean"), z=("z", "mean"), rain_sum=("precipitation", "sum"),
               blh=("blh9_17", "mean"), n=("z", "size"))
          .reset_index())
    d["wd"] = np.degrees(np.angle(d.z)) % 360
    d["steady"] = np.abs(d.z) / d.ws
    d["wx_season"] = pd.to_datetime(d.local_date).dt.month.map(MONTH_SEASON).fillna("summer")
    return d


def test_same_station_days_as_the_pm25_daily_table(f):
    d = pd.read_parquet(P / "daily.parquet")
    d = d[d.parameter == "pm25"].assign(local_date=lambda x: x.date.dt.date).set_index(KEYS).sort_index()
    assert list(f.columns) == COLUMNS
    assert not f.duplicated(KEYS).any()
    k = f.set_index(KEYS).sort_index()
    assert k.index.equals(d.index)
    assert np.allclose(k.pm25, d.value, equal_nan=True) and np.allclose(k.pm25_ok, d.value_ok, equal_nan=True)
    assert (k.pm25_hours == d.n_usable).all()


def test_weather_matches_a_second_computation(f, wday):
    assert (wday.n == 24).all()
    m = f.merge(wday, on=KEYS, how="left", validate="one_to_one")
    assert m.ws.notna().all()
    assert np.allclose(m.wind_speed, m.ws) and np.allclose(m.blh_day, m.blh)
    assert np.allclose(m.wind_steadiness, m.steady)
    assert (m.rain == m.rain_sum.round(1)).all()
    turn = np.abs((m.wind_dir - m.wd + 180) % 360 - 180)
    assert (turn[m.steady > 0.01] < 1e-6).all()
    assert (m.season.astype(str) == m.wx_season).all()
    assert f.wind_speed.between(0, 20).all() and f.blh_day.between(10, 4000).all() and (f.rain >= 0).all()


def test_cut_points_and_groups(f, wday):
    main = wday[(wday.local_date >= MAIN_START.date()) & (wday.local_date < MAIN_END.date())]
    cuts = pd.read_csv(REPORTS_DIR / "weather_groups.csv")
    assert len(cuts) == 8 and set(cuts.season) == {"winter", "spring", "summer", "autumn"}
    for r in cuts.itertuples():
        s = main[main.wx_season == r.season]
        x = s.ws if r.variable == "wind_speed" else s.blh
        assert r.station_days == len(x) == wday.location_id.nunique() * s.local_date.nunique(), r
        assert np.allclose([r.t1, r.median, r.t2], x.quantile([1 / 3, 1 / 2, 2 / 3]), atol=0.005 + 1e-9), r
    c = cuts.set_index(["variable", "season"])
    for var, prefix in (("wind_speed", "wind"), ("blh_day", "blh")):
        t1, med, t2 = (f.season.astype(str).map(c.loc[var][k]) for k in ("t1", "median", "t2"))
        assert (f[f"{prefix}_t3"] == 1 + (f[var] > t1).astype(int) + (f[var] > t2).astype(int)).all()
        assert (f[f"{prefix}_m2"] == 1 + (f[var] > med).astype(int)).all()
    assert (f.rain_1mm == (f.rain >= 1)).all() and (f.rain_01mm == (f.rain >= 0.1)).all()
    assert f.wd_q4.notna().all() and f.wd_8.notna().all()
    quadrant = np.array(["NE", "SE", "SW", "NW"])[(f.wind_dir // 90).astype(int) % 4]
    assert (f.wd_q4.astype(str) == quadrant).all()


def test_fires_equal_the_hourly_window_at_local_23(f):
    hourly = {c: c.replace("_day", "_24h") for c in FIRE_COLS}
    h = pd.read_parquet(P / "features_hourly.parquet",
                        columns=[*KEYS, "local_hour", "fire_missing", *hourly.values()])
    m = f.merge(h[h.local_hour == 23], on=KEYS, suffixes=("", "_h"), validate="one_to_one")
    assert len(m) > 1000  # most station-days have a measurement at 23:00
    assert (m.fire_missing == m.fire_missing_h).all()
    for day_col, hour_col in hourly.items():  # -1 stands for NULL so that NULL must meet NULL
        a, b = m[day_col].astype("Float64").fillna(-1), m[hour_col].astype("Float64").fillna(-1)
        assert (a == b).all(), day_col
    fires = f[list(FIRE_COLS)]
    assert (fires.isna().all(axis=1) == f.fire_missing).all() and (fires.notna().all(axis=1) == ~f.fire_missing).all()


def test_fire_level_matches_a_second_computation(f):
    cuts = pd.read_csv(REPORTS_DIR / "fire_groups.csv").set_index("season")
    assert set(cuts.index) == {"winter", "spring", "summer", "autumn"}
    ok = f[~f.fire_missing]
    total = ok.fires_rrd_up_day.astype(int) + ok.fires_north_mountains_up_day.astype(int)
    assert (ok.fires_up_day.astype(int) == total).all()
    assert (ok.fire_m2.astype(int) == 1 + (total > ok.season.astype(str).map(cuts["median"])).astype(int)).all()
    assert f.loc[f.fire_missing, ["fires_up_day", "fire_m2"]].isna().all().all()
    # city-wide counts: every date of the main period that has a PM2.5 station-day agrees with the medians
    main = ok[(ok.local_date >= MAIN_START.date()) & (ok.local_date < MAIN_END.date())].drop_duplicates("local_date")
    # this table only has dates with a PM2.5 station-day, a few fewer than the calendar days of the cut
    # points, so the median property is checked with a small margin instead of recomputing the value
    assert cuts.days.sum() - 10 <= len(main) <= cuts.days.sum()
    for season, g in main.groupby(main.season.astype(str)):
        x, median = g.fires_up_day.astype(float), cuts.loc[season, "median"]
        assert (x <= median).mean() >= 0.47 and (x < median).mean() <= 0.53, season


def test_known_outage_days_are_missing(f):
    days = pd.read_parquet(P / "fire_days.parquet")
    outage = set(days[days.snpp_missing].date)
    for d in ("2024-05-30", "2024-07-10", "2024-07-24"):  # data card 5.7: outages in the main period
        assert pd.Timestamp(d).date() in outage
    hit = f[f.local_date.isin(outage)]  # a local day touches the UTC day of the same date
    assert len(hit) and hit.fire_missing.all()


def test_calendar_matches_features_hourly(f):
    h = pd.read_parquet(P / "features_hourly.parquet", columns=[*KEYS, *CALENDAR]).drop_duplicates(KEYS)
    m = f.merge(h, on=KEYS, suffixes=("", "_h"), validate="one_to_one")
    assert len(m) == len(f)
    for c in CALENDAR:  # pandas 3 keeps NaN through astype(str), and NaN != NaN
        assert (m[c].astype(str).fillna("<NA>") == m[f"{c}_h"].astype(str).fillna("<NA>")).all(), c
