"""analysis/night_blh.py on made-up data with known answers; needs no project data."""
import numpy as np
import pandas as pd
import pytest

from aqp.analysis import night_blh as N
from aqp.analysis import q1_cycles as Q1
from aqp.config import HANOI_CENTER
from aqp.integrate.features_daily import season_of


def _hourly() -> pd.DataFrame:
    """Two cells; the central one has BLH 100 m at local hours 0-6 and 1000 m otherwise; one night hour missing."""
    utc = pd.date_range("2024-01-31 17:00", "2024-02-04 16:00", freq="h", tz="UTC")
    local_hour = (utc + pd.Timedelta(hours=7)).hour
    rows = []
    for loc, (lat, lon), base in ((1, HANOI_CENTER, 1.0), (2, (22.0, 106.5), 5.0)):
        blh = np.where(local_hour <= 6, 100.0, 1000.0) * base
        rows.append(pd.DataFrame({"location_id": loc, "grid_lat": lat, "grid_lon": lon, "utc": utc,
                                  "boundary_layer_height": blh}))
    h = pd.concat(rows, ignore_index=True)
    drop = (h.location_id == 1) & (h.utc == pd.Timestamp("2024-02-02 20:00", tz="UTC"))  # 03:00 local on 3 Feb
    return h[~drop]


def test_night_and_24h_use_the_central_cell_and_need_full_hours():
    e = N.night_and_24h(_hourly())
    assert e.loc["2024-02-01", "blh_night"] == pytest.approx(100.0)
    assert e.loc["2024-02-01", "blh_24h"] == pytest.approx((7 * 100 + 17 * 1000) / 24)
    assert np.isnan(e.loc["2024-02-03", "blh_night"]) and np.isnan(e.loc["2024-02-03", "blh_24h"])


def test_groups_split_at_the_season_median():
    idx = Q1.CALENDAR
    w = pd.DataFrame({"season": season_of(idx).to_numpy()}, index=idx)
    extra = pd.DataFrame({"blh_night": np.arange(len(idx), dtype=float), "blh_24h": 1.0}, index=idx)
    out, med = N.with_night(w, extra)
    for s, g in out.groupby("season"):
        assert (g.blhn_m2 == 1).sum() == pytest.approx((g.blhn_m2 == 2).sum(), abs=1)
        assert (g.blh_night[g.blhn_m2 == 1] <= med[s]).all()


def test_recommend_picks_extreme_cells_and_carries_other_years():
    cells = pd.DataFrame({"source": "hanoi_network", "season": "winter", "wind_m2": ["1", "1", "2", "2"],
                          "blhn_m2": ["1", "2", "1", "2"], "days": [20, 20, 20, 5],
                          "share_above_50": [80.0, 40.0, 10.0, 0.0], "ci_low_50": 1.0, "ci_high_50": 2.0})
    other = pd.DataFrame({"season": "winter", "wind_m2": ["1", "2"], "blhn_m2": ["1", "1"], "days": [200, 150],
                          "share_above_50": [75.0, 15.0]})
    r = N.recommend(cells, other).set_index("cell")
    assert r.loc["highest", "share_above_50"] == 80 and r.loc["highest", "other_years_share_above_50"] == 75
    assert r.loc["lowest", "share_above_50"] == 10   # the 5-day cell is too small to count
    assert r.loc["highest", "wind"] == "yếu" and r.loc["lowest", "night_blh"] == "thấp"


def _rain_confounded(seed: int = 0) -> tuple:
    """Main-period days where PM2.5 depends ONLY on rain, and the bad group is mostly dry, the good group often wet."""
    rng = np.random.default_rng(seed)
    idx = Q1.CALENDAR
    n = len(idx)
    wind = rng.integers(1, 3, n)
    blhn = np.where(rng.random(n) < 0.8, wind, 3 - wind)     # the two groupings mostly agree
    bad = (wind == 1) & (blhn == 1)
    rain = np.where(bad, rng.random(n) < 0.05, rng.random(n) < 0.5)
    w = pd.DataFrame({"season": season_of(idx).to_numpy(), "wind_m2": wind, "blhn_m2": blhn,
                      "rain_1mm": rain}, index=idx)
    city = pd.Series(np.where(rain, 20.0, 40.0) * np.exp(rng.normal(0, 0.1, n)), index=idx)
    return w, city


def test_dry_day_comparison_removes_a_difference_that_comes_only_from_rain():
    w, city = _rain_confounded()
    total, _ = N.q2_side(w, city, reps=100)
    dry, by_season = N.q2_dry(w, city, reps=100)
    assert total["percent"] > 15                       # all days: the bad group looks worse, only because it is dry
    assert dry["contrast"] == N.DRY and abs(dry["percent"]) < 8 and dry["ci_low"] < 0 < dry["ci_high"]
    assert (by_season.rain_share_bad.fillna(0) == 0).all() and (by_season.rain_share_good.fillna(0) == 0).all()


def test_the_night_groups_never_stay_in_q2_definitions():
    from aqp.analysis import q2_weather as Q2
    before = set(Q2.DEFINITIONS)
    w, city = _rain_confounded()
    N.q2_side(w, city, reps=20)
    N.q2_dry(w, city, reps=20)
    w["rain_1mm"] = True
    N.q2_dry(w, city, reps=20)                         # the error path removes it too
    assert set(Q2.DEFINITIONS) == before and N.DEFINITION not in Q2.DEFINITIONS


def test_dry_day_comparison_without_enough_days_gives_an_empty_row():
    w, city = _rain_confounded()
    w["rain_1mm"] = True                               # no dry day at all
    dry, by_season = N.q2_dry(w, city, reps=50)
    assert np.isnan(dry["percent"]) and dry["seasons"] == "" and dry["verdict"] == "no season reaches the minimum"


def test_rain_table_puts_the_registered_comparison_first():
    nb = pd.DataFrame({"source": "hanoi_network", "contrast": [N.DEFINITION, N.DRY], "season": "winter",
                       "bad_days": [20, 15], "good_days": [20, 12], "rain_share_bad": [0.0, 0.0],
                       "rain_share_good": [0.34, 0.0], "enough": True, "percent": [142.0, 60.0], "extra": 1})
    reg = nb.iloc[:1].assign(contrast="wind_blh_2groups", rain_share_bad=0.17, rain_share_good=0.0)
    t = N.rain_table(nb, reg)
    assert t.contrast.tolist() == ["wind_blh_2groups", N.DEFINITION, N.DRY] and "extra" not in t.columns
    assert N.rain_table(nb, None).contrast.tolist() == [N.DEFINITION, N.DRY]


def test_recommend_reports_one_row_when_every_cell_is_equal():
    cells = pd.DataFrame({"source": "hanoi_network", "season": "summer", "wind_m2": ["1", "2"], "blhn_m2": ["1", "1"],
                          "days": [30, 30], "share_above_50": [0.0, 0.0], "ci_low_50": 0.0, "ci_high_50": 0.0})
    other = pd.DataFrame(columns=["season", "wind_m2", "blhn_m2", "days", "share_above_50"])
    r = N.recommend(cells, other)
    assert len(r) == 1 and r.cell.iloc[0] == "all cells equal"
