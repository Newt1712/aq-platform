"""analysis/exceedance_weather.py on made-up days with known answers; needs no project data."""
import numpy as np
import pandas as pd
import pytest

from aqp.analysis import exceedance_weather as X
from aqp.analysis import q1_cycles as Q1
from aqp.integrate.features_daily import season_of


def _days(seed: int = 0) -> pd.DataFrame:
    """Bad weather (wind 1, blh 1) is always above 50; good weather (2, 2) never; mixed half the time."""
    rng = np.random.default_rng(seed)
    idx = Q1.CALENDAR
    wind, blh = rng.integers(1, 3, len(idx)), rng.integers(1, 3, len(idx))
    value = np.where((wind == 1) & (blh == 1), 80.0, np.where((wind == 2) & (blh == 2), 20.0,
                                                               np.where(rng.random(len(idx)) < 0.5, 60.0, 30.0)))
    value[::17] = np.nan
    return pd.DataFrame({"value": value, "season": season_of(idx).to_numpy(), "wind_m2": wind, "blh_m2": blh,
                         "rain_1mm": rng.random(len(idx)) < 0.3}, index=idx)


def test_cell_shares_and_ratios():
    t = X.cell_table(_days(), reps=200)
    bad = t[(t.wind_m2 == "1") & (t.blh_m2 == "1")]
    good = t[(t.wind_m2 == "2") & (t.blh_m2 == "2")]
    assert (bad.share_above_50 == 100).all() and (bad.share_above_75 == 100).all()
    assert (good.share_above_50 == 0).all()
    assert (bad.ratio_50 > 1.5).all()
    ok = bad.dropna(subset=["ci_low_50"])
    assert len(ok) and (ok.ci_low_50 == 100).all()


def test_small_cells_get_no_share():
    d = _days()
    d.loc[d.season == "spring", "wind_m2"] = 1
    d.loc[(d.season == "spring") & (d.index.day == 1), "wind_m2"] = 2  # only ~2 days in the wind-2 cells
    t = X.cell_table(d, reps=100)
    small = t[(t.season == "spring") & (t.wind_m2 == "2")]
    assert (small.days < X.MIN_DAYS).all() and small.share_above_50.isna().all()


def test_labels_match_across_int_and_float_tables():
    a = X.cell_table(_days(), with_ci=False)
    d = _days()
    d[["wind_m2", "blh_m2"]] = d[["wind_m2", "blh_m2"]].astype(float)
    b = X.cell_table(d, with_ci=False)
    s = X.stability(a, b)
    assert s["cells"] == 16 and s["rho"] == pytest.approx(1.0) and s["reading"] == X.STABLE
