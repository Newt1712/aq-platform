"""Contract for data/external/events.csv (hand-built holiday calendar, local dates, Q4 and calendar features).

role = analysis: a holiday period Q4 estimates (Tết, 5-day holidays).
role = exclude: a holiday kept only so it is never used as a control day or a working-day baseline
(one-day holidays: too noisy to estimate on their own, docs/problem.md Q4).
makeup_workdays: ';'-separated weekend dates worked in exchange for a holiday day.
The file is tracked in git, so these tests also run without local data.
"""
from pathlib import Path

import pandas as pd
import pytest

EVENTS = Path(__file__).resolve().parents[2] / "data" / "external" / "events.csv"


@pytest.fixture(scope="module")
def ev():
    e = pd.read_csv(EVENTS, dtype=str, keep_default_na=False)
    for c in ("date_start", "date_end"):
        e[c] = pd.to_datetime(e[c], format="%Y-%m-%d")
    return e


def test_columns(ev):
    assert list(ev.columns) == ["event", "role", "date_start", "date_end", "lunar_new_year_day",
                                "makeup_workdays", "source", "verified", "note"]


def test_keys_and_roles(ev):
    assert ev.event.is_unique
    assert set(ev.role) <= {"analysis", "exclude"}
    assert set(ev.verified) <= {"primary", "secondary"}
    assert ev.source.str.startswith("https://").all()


def test_periods_are_ordered_and_disjoint(ev):
    assert (ev.date_end >= ev.date_start).all()
    s = ev.sort_values("date_start")
    assert (s.date_start.iloc[1:].values > s.date_end.iloc[:-1].values).all()


def test_lunar_new_year_inside_tet(ev):
    tet = ev[ev.event.str.startswith("tet_20")]
    day = pd.to_datetime(tet.lunar_new_year_day, format="%Y-%m-%d")
    assert ((day >= tet.date_start) & (day <= tet.date_end)).all()
    assert (ev.loc[~ev.event.str.startswith("tet_20"), "lunar_new_year_day"] == "").all()


def test_makeup_days_are_weekends_outside_events(ev):
    days = [pd.Timestamp(d) for cell in ev.makeup_workdays for d in cell.split(";") if d.strip()]
    assert days, "le_30_4_2024 has a make-up Saturday"
    for d in days:
        assert d.day_of_week >= 5, d
        assert not ((ev.date_start <= d) & (d <= ev.date_end)).any(), d
