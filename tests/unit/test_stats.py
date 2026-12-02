"""analysis/stats.py: the block bootstrap keeps calendar blocks and gives wider intervals on autocorrelated data."""
import numpy as np
import pytest

from aqp.analysis.stats import block_indices, bootstrap_ci


def test_blocks_are_consecutive_days_and_wrap():
    idx = block_indices(30, np.random.default_rng(0), block=7)
    assert len(idx) == 30 and idx.min() >= 0 and idx.max() < 30
    for chunk in np.split(idx[:28], 4):
        assert ((np.diff(chunk) % 30) == 1).all()


def test_arrays_of_a_segment_are_resampled_together():
    v = np.arange(50.0)
    lo, hi = bootstrap_ci(lambda a, b: np.abs(a - b).max(), [(v, v.copy())], reps=100)
    assert lo == hi == 0


def test_interval_is_reproducible_and_wider_with_blocks():
    rng = np.random.default_rng(1)
    x = np.zeros(364)
    for i in range(1, len(x)):  # strongly autocorrelated daily series
        x[i] = 0.9 * x[i - 1] + rng.normal()
    wide = bootstrap_ci(np.mean, [(x,)], reps=500, block=14)
    assert wide == bootstrap_ci(np.mean, [(x,)], reps=500, block=14)
    narrow = bootstrap_ci(np.mean, [(x,)], reps=500, block=1)
    assert wide[1] - wide[0] > 2 * (narrow[1] - narrow[0])


def test_replicates_without_data_stop_the_run():
    with pytest.raises(SystemExit):
        bootstrap_ci(lambda a: np.nan, [(np.arange(10.0),)], reps=10)
