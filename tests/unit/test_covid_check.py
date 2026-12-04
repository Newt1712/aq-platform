"""analysis/covid_check.py on made-up days with known answers; needs no project data."""
import numpy as np
import pandas as pd

from aqp.analysis import covid_check as C

PERIODS = pd.DataFrame({
    "period": ["school_closure_2020", "lockdown_2020", "lockdown_2021"],
    "kind": ["school_closure", "lockdown", "lockdown"],
    "date_start": pd.to_datetime(["2020-02-03", "2020-04-01", "2021-07-24"]),
    "date_end": pd.to_datetime(["2020-05-03", "2020-04-22", "2021-09-20"])})


def _days(lockdown_residual: float, seed: int = 0):
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2020-01-01", "2021-12-31")
    d = pd.DataFrame({"y": 3.5 + rng.normal(0, 0.05, len(idx)), "special": False}, index=idx)
    d = C.with_covid(d, C.covid_days(PERIODS))
    pred = pd.DataFrame({"M2": d.y - rng.normal(0, 0.05, len(idx))}, index=idx)
    for name in ("lockdown_2020", "lockdown_2021"):
        p = PERIODS.set_index("period").loc[name]
        pred.loc[p.date_start:p.date_end, "M2"] = d.y[p.date_start:p.date_end] - lockdown_residual
    return d, pred


def test_covid_days_and_event_lengths():
    days = C.covid_days(PERIODS)
    assert pd.Timestamp("2020-02-03") in days and pd.Timestamp("2021-09-20") in days
    assert pd.Timestamp("2021-09-21") not in days
    sets = C.event_sets(PERIODS)
    assert {k: v[1] for k, v in sets.items()} == {"lockdown_2020": 22, "lockdown_2021": 59,
                                                    "school_closure_2020_rest": 69}


def test_with_covid_marks_special_without_dropping_old_ones():
    d = pd.DataFrame({"y": 1.0, "special": False}, index=pd.date_range("2020-01-01", "2020-12-31"))
    d.loc["2020-01-01", "special"] = True
    out = C.with_covid(d, C.covid_days(PERIODS))
    assert out.special["2020-01-01"] and out.special["2020-04-10"] and not out.special["2020-06-01"]
    assert not d.special["2020-04-10"]


def test_a_lockdown_sized_drop_is_seen():
    d, pred = _days(lockdown_residual=-0.5)
    pc = C.positive_control(d, pred, PERIODS).set_index("period")
    for name in ("lockdown_2020", "lockdown_2021"):
        assert pc.loc[name, "share_of_runs_lower"] == 0.0
        assert pc.loc[name, "reading"] == C.SEEN
        assert pc.loc[name, "reference_runs"] > 50
    assert pc.loc["lockdown_2020", "residual_pct"] < -35


def test_no_drop_is_not_distinguishable():
    d, pred = _days(lockdown_residual=0.0)
    pc = C.positive_control(d, pred, PERIODS).set_index("period")
    assert (pc.loc[["lockdown_2020", "lockdown_2021"], "reading"] == C.NOT_SEEN).all()


def test_reading_thresholds():
    assert C.reading(0.01) == C.SEEN and C.reading(0.5) == C.NOT_SEEN and C.reading(0.99) == C.ABOVE
    assert C.reading(np.nan) == "no reference runs"
