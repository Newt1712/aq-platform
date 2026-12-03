"""Q11 (runs of near-zero days at one station) on made-up hourly series with known answers."""
import numpy as np
import pandas as pd

from aqp.transform import qc


def _series(days=30, low=(), value=30.0, hours=24):
    utc = pd.date_range("2019-03-31 17:00", periods=days * 24, freq="h", tz="UTC")  # local day 1 = 2019-04-01
    v = np.full(len(utc), value)
    for d in low:
        v[(d - 1) * 24:(d - 1) * 24 + hours] = 3.0
        if hours < 24:
            v[(d - 1) * 24 + hours:d * 24] = np.nan
    return pd.DataFrame({"utc": utc, "value": v})


def _flagged_days(h):
    usable = h.value.notna()
    hit = qc.low_plateau_hours(h, usable)
    return sorted(set(h.utc[hit].dt.tz_convert("Asia/Ho_Chi_Minh").dt.day))


def test_a_run_of_two_or_more_low_days_is_flagged_in_full():
    assert _flagged_days(_series(low=(12, 13, 14))) == [12, 13, 14]


def test_a_single_clean_day_is_not_flagged():
    assert _flagged_days(_series(low=(12,))) == []


def test_two_separate_single_days_are_not_a_run():
    assert _flagged_days(_series(low=(10, 14))) == []


def test_a_day_with_too_few_hours_does_not_count():
    h = _series(low=(12, 13), hours=qc.LOW_MIN_HOURS - 1)
    assert _flagged_days(h) == []


def test_a_clean_period_with_no_dirty_context_is_not_flagged():
    h = _series(value=3.0)  # every day is low, so the context is low too
    assert _flagged_days(h) == []


def test_ordinary_variation_is_not_flagged():
    h = _series()
    h["value"] = 30.0 + 10 * np.sin(np.arange(len(h)) / 7.0)
    assert _flagged_days(h) == []


def test_the_rule_is_invalid_and_registered():
    row = qc.RULES.set_index("rule").loc["Q11_low_plateau"]
    assert row.level == "invalid" and row.applies_to == "pm25"
