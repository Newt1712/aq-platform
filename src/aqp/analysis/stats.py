"""Uncertainty shared by the analyses (docs/problem.md 2.2): circular block bootstrap over calendar days.

A series is one value per CALENDAR day; a day without data stays in the array as NaN, so that a block of
7 positions is always 7 real days. Hourly values are autocorrelated over days, so resampling single hours
or days would give intervals that are far too narrow.
"""
from collections.abc import Callable

import numpy as np

BLOCK_DAYS, REPS, SEED = 7, 2000, 20261127


def block_indices(n: int, rng: np.random.Generator, block: int = BLOCK_DAYS) -> np.ndarray:
    """n positions made of whole blocks of consecutive days; a block may wrap around the end."""
    starts = rng.integers(0, n, size=int(np.ceil(n / block)))
    return ((starts[:, None] + np.arange(block)) % n).ravel()[:n]


def bootstrap_ci(stat: Callable, segments: list, reps: int = REPS, seed: int = SEED, block: int = BLOCK_DAYS,
                 level: float = 0.95, max_empty: float = 0.0, info: dict | None = None) -> tuple:
    """Percentile interval of stat(*segments_resampled).

    segments: list of tuples of equally long arrays; each tuple is one stretch of calendar days whose arrays
    (value, label, ...) are resampled together. Several tuples = stratified: each is resampled on its own.
    A replicate without a value (a resample can miss a small group entirely) stops the run, unless the share of
    such replicates is at most max_empty: then they are left out and info["empty"] says how many.
    """
    rng = np.random.default_rng(seed)
    out = np.empty(reps)
    for r in range(reps):
        args = []
        for arrays in segments:
            idx = block_indices(len(arrays[0]), rng, block)
            args.extend(a[idx] for a in arrays)
        out[r] = stat(*args)
    empty = int(np.isnan(out).sum())
    if empty > max_empty * reps:
        raise SystemExit(f"{empty} bootstrap replicates have no value: too little data")
    if info is not None:
        info["empty"] = empty
    out = out[~np.isnan(out)]
    tail = (1 - level) / 2
    return tuple(np.quantile(out, [tail, 1 - tail]))
