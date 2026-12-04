"""analysis/clean_days_check.py on made-up days with known answers; needs no project data."""
import numpy as np
import pandas as pd

from aqp.analysis import clean_days_check as K

IDX = pd.date_range("2017-06-01", "2017-08-31")


def _series(day: str, station_day: float, cams_day: float):
    rng = np.random.default_rng(0)
    cams = pd.Series(60 * np.exp(rng.normal(0, 0.2, len(IDX))), index=IDX)
    station = cams * 0.4 * np.exp(rng.normal(0, 0.1, len(IDX)))
    station[day], cams[day] = station_day, cams_day
    return station, pd.Series(0.0, index=IDX), cams


def test_station_low_while_cams_is_not_reads_like_q11():
    s, rain, c = _series("2017-07-06", 3.0, 60.0)
    r = K.check(s, rain, c, days=("2017-07-06",)).iloc[0]
    assert r.R < 0.2 and r.lowest_in_window and r.reading == K.LIKE_Q11
    assert 0.7 < r.E < 1.4


def test_both_low_reads_as_real():
    s, rain, c = _series("2017-07-06", 6.0, 15.0)
    r = K.check(s, rain, c, days=("2017-07-06",)).iloc[0]
    assert r.R > 0.5 and r.reading == K.REAL and r.E < 0.4


def test_reading_thresholds_and_missing():
    assert K.reading(0.3, False) == K.UNCLEAR
    assert K.reading(0.15, False) == K.UNCLEAR   # low but not the lowest of the window
    assert K.reading(np.nan, False) == "not comparable"


def test_six_days_are_left_out_of_each_other_reference():
    s, rain, c = _series("2017-07-06", 3.0, 60.0)
    s["2017-07-14"] = 3.0
    r = K.check(s, rain, c, days=("2017-07-06", "2017-07-14"))
    assert (r.reading == K.LIKE_Q11).all()


def test_before_after_counts_changes(tmp_path):
    for side, est in (("b", 1.0), ("a", 2.0)):
        root = tmp_path / side
        (root / "deweathering").mkdir(parents=True)
        (root / "q4m").mkdir()
        pd.DataFrame({"question": ["Q1", "Q2"], "test": ["x", "y"], "source": "s", "role": "primary",
                      "estimate": [5.0, est], "ci_low": [1.0, 0.5], "ci_high": [9.0, 3.0],
                      "verdict": ["supported", "supported"], "below_fdr_all": [True, True]}).to_csv(
            root / "all_tests.csv", index=False)
        pd.DataFrame({"model": ["M2"], "r2_cv": [0.5 if side == "b" else 0.55], "ci_low": [0.4], "ci_high": [0.6],
                      "days": [10]}).to_csv(root / "deweathering" / "scores.csv", index=False)
        pd.DataFrame({"variant": ["main"], "effect": [4.4], "ci_low": [-17.0], "ci_high": [28.0],
                      "verdict": ["not supported"]}).to_csv(root / "q4m" / "tests.csv", index=False)
    ba = K.before_after(tmp_path / "b", tmp_path / "a")
    assert len(ba) == 4 and ba.changed.sum() == 2 and not ba.verdict_changed.any() and not ba.fdr_changed.any()
