"""profiling/missingness.py on made-up data with known answers; needs no project data."""
import numpy as np
import pytest

from aqp.profiling.missingness import (cells, day_effects, estimate, gap_runs, masks, pooled, precision, reading,
                                       to_percent)


def test_day_effects_are_not_moved_by_which_stations_report():
    """Station levels differ a lot; dropping the dirty station on some days must not lower those days."""
    day = np.log(np.array([10.0, 20.0, 10.0, 20.0, 10.0, 20.0]))
    station = np.log(np.array([1.0, 1.0, 1.0, 3.0]))
    logs = day[:, None] + station[None, :]
    logs[[0, 1], 3] = np.nan
    out = day_effects(logs)
    assert out - out[2] == pytest.approx(day - day[2])


def test_day_effects_need_enough_stations():
    logs = np.zeros((3, 3))
    logs[1, 2] = np.nan
    out = day_effects(logs, min_stations=3)
    assert np.isnan(out[1]) and not np.isnan(out[[0, 2]]).any()


def test_span_excludes_days_before_the_first_and_after_the_last_record():
    import pandas as pd

    wide = pd.DataFrame({1: [np.nan, 5.0, np.nan, 5.0, np.nan]})
    present, active = masks(wide, [1])
    assert active[:, 0].tolist() == [False, True, True, True, False]
    assert masks(wide, [1], whole_period=True)[1].all()


def _data(shift: float, n: int = 120):
    """One station, four months; on its missing days the others are exp(shift) times dirtier."""
    rng = np.random.default_rng(1)
    present = np.ones((n, 1), dtype=bool)
    present[np.arange(n) % 30 < 6, 0] = False
    month = np.arange(n) // 30
    r = (month * 0.5 + rng.normal(0, 0.01, n) + np.where(present[:, 0], 0.0, shift))[:, None]
    return r, present, np.ones_like(present), month


def test_the_statistic_recovers_a_known_difference_within_months():
    r, present, active, month = _data(np.log(1.3))
    delta, weight, keys = cells(r, active & ~present, active & present, month)
    assert len(keys) == 4 and weight.sum() == 24
    assert to_percent(pooled(delta, weight)) == pytest.approx(30, abs=1.5)


def test_estimate_reads_no_difference_as_within_the_margin():
    r, present, active, month = _data(0.0)
    out = estimate(r, present, active, month, reps=200)
    assert out["reading"] == "no sign found, beyond the margin is hard to reconcile"
    assert out["ci_low"] <= out["percent"] <= out["ci_high"]


def test_precision_does_not_see_the_real_alignment():
    r, present, active, month = _data(np.log(1.3))
    out = precision(r, present, active, month, shifts=range(7, 24))
    assert out["shifts"] == 17 and out["median"] < 5


def test_reading_follows_the_three_registered_cases():
    assert reading(1.0, 20.0) == "sign of non-random gaps"
    assert reading(-20.0, -1.0) == "sign of non-random gaps"
    assert reading(-8.0, 9.0) == "no sign found, beyond the margin is hard to reconcile"
    assert reading(-8.0, 12.0) == "inconclusive"


def test_gap_runs_gives_each_missing_day_the_length_of_its_run():
    missing = np.array([1, 1, 0, 1, 0, 0, 1, 1, 1], dtype=bool)[:, None]
    assert gap_runs(missing)[:, 0].tolist() == [2, 2, 0, 1, 0, 0, 3, 3, 3]
