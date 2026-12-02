"""analysis/q3_fires.py on made-up hourly series with known answers; needs no project data."""
import numpy as np
import pandas as pd
import pytest

from aqp.analysis import q3_fires as Q
from aqp.analysis import verdicts as V

START, END = "2024-02-01", "2024-05-01"
IDX = pd.date_range(START, END, freq="h", inclusive="left")


def _fires(seed: int = 0) -> pd.Series:
    """A step series that changes every 12 hours, like two satellite passes a day."""
    rng = np.random.default_rng(seed)
    steps = rng.poisson(3, len(IDX) // 12 + 1).astype(float)
    return pd.Series(np.log1p(np.repeat(steps, 12)[: len(IDX)]), index=IDX)


def _pm(x: pd.Series, lag: int, strength: float, seed: int = 1) -> pd.Series:
    rng = np.random.default_rng(seed)
    noise = pd.Series(rng.normal(0, 0.3, len(IDX)), index=IDX).rolling(6, min_periods=1).mean()
    month_hour = 0.4 * np.sin(2 * np.pi * IDX.hour / 24) + 0.3 * IDX.month
    return pd.Series(3 + month_hour, index=IDX) + strength * x.shift(lag).fillna(x.mean()) + noise


def test_a_lagged_signal_is_found_at_its_lag_and_supported():
    x = _fires()
    res = Q.evaluate([Q.segment(_pm(x, 30, 0.3), x, START, END)], reps=200)
    assert res["row"]["verdict"] == V.SUPPORTED
    assert abs(res["row"]["lag_max"] - 30) <= 6 and res["row"]["ci_low"] > 0


def test_independent_series_are_not_supported():
    res = Q.evaluate([Q.segment(_pm(_fires(5), 0, 0.0), _fires(9), START, END)], reps=200)
    assert res["row"]["verdict"] == V.NOT_SUPPORTED and res["row"]["p_perm"] > 0.05


def test_segment_removes_month_by_hour_means_and_keeps_gaps():
    y = _pm(_fires(), 0, 0.0)
    y.iloc[100:130] = np.nan
    x, a = Q.segment(y, _fires(), START, END)
    frame = pd.DataFrame({"a": a, "m": IDX.month, "h": IDX.hour})
    assert frame.groupby(["m", "h"]).a.mean().abs().max() < 1e-9
    assert np.isnan(a[100:130]).all() and len(x) == len(IDX)


def test_shuffle_moves_whole_blocks():
    x = np.arange(500, dtype=float)
    s = Q.shuffle_blocks(x, np.random.default_rng(0), block=168)
    assert sorted(s) == list(x)
    starts = [i for i in range(len(s)) if i == 0 or s[i] != s[i - 1] + 1]
    assert len(starts) <= 3 and all(np.diff(s[a:b]).tolist() == [1.0] * (b - a - 1)
                                    for a, b in zip(starts, starts[1:] + [len(s)]))


def test_ccf_matches_pandas_and_pools_segments():
    x, y = _fires(), _pm(_fires(), 5, 0.2)
    xa, ya = x.to_numpy(), y.to_numpy()
    r = Q.ccf([(xa, ya)])
    assert r[5] == pytest.approx(pd.Series(ya).corr(pd.Series(xa).shift(5)), abs=1e-9)
    half = len(xa) // 2
    pooled = Q.ccf([(xa[:half], ya[:half]), (xa[half:], ya[half:])])
    assert pooled[0] == pytest.approx(r[0], abs=1e-9) and pooled[5] != r[5]  # no pairs across the cut


def test_season_years_are_clipped_to_the_study_window():
    years = Q.season_years("rrd")
    assert years[0][0] == pd.Timestamp("2022-11-01") and years[-1][1] == pd.Timestamp("2026-11-01")
    assert all(a.month in (10, 11) for a, _ in years)
