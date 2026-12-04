"""analysis/activity_check.py on made-up station-days with known answers; needs no project data."""
import numpy as np
import pandas as pd
import pytest

from aqp.analysis import activity_check as A
from aqp.profiling.matchability import SCHEMES

KEYS = sorted({k for keys in SCHEMES.values() for k in keys})

EVENTS = pd.DataFrame({
    "event": ["tet_2025", "le_30_4_2024"], "role": "analysis",
    "date_start": pd.to_datetime(["2025-01-25", "2024-04-27"]),
    "date_end": pd.to_datetime(["2025-02-02", "2024-05-01"]),
    "lunar_new_year_day": ["2025-01-29", None], "makeup_workdays": [None, "2024-05-04"]})


def _data(drop: float = 0.6, seed: int = 0):
    rng = np.random.default_rng(seed)
    dates = pd.date_range("2024-01-01", "2025-03-31")
    rows, gas = [], []
    special = pd.Series(False, index=dates)
    for r in EVENTS.itertuples():
        special[r.date_start:r.date_end] = True
    for loc in (1, 2, 3):
        noise = rng.normal(0, 0.1, len(dates))
        for i, day in enumerate(dates):
            rows.append({"location_id": loc, "source": "hanoi_network", "local_date": day.date(), "pm25": 40.0,
                         "pm25_ok": 40.0, "pm25_hours": 24, **{k: 1 for k in KEYS}})
            for tracer in A.TRACERS:
                v = 30 * np.exp(noise[i]) * (drop if special[day] else 1.0)
                gas.append({"location_id": loc, "source": "hanoi_network", "parameter": tracer, "date": day,
                            "value": v, "value_ok": v})
    return pd.DataFrame(rows), pd.DataFrame(gas)


def test_reading_follows_the_interval():
    assert A.reading(-30.0, -5.0) == A.DROP
    assert A.reading(-30.0, 5.0) == A.NONE
    assert A.reading(2.0, 9.0) == A.RISE
    assert A.reading(np.nan, 1.0) == "no interval"


def test_gas_table_replaces_y_and_drops_nonpositive_values():
    days, gas = _data()
    gas.loc[gas.index[0], "value"] = 0.0
    st, bad = A.gas_table(days, gas, gas.parameter.iloc[0])
    assert bad == 1
    assert st.y.isna().sum() == 1
    assert st.y.dropna().between(np.log(10), np.log(60)).all()


def test_event_drop_is_recovered_and_read_as_measured(monkeypatch):
    monkeypatch.setattr(A, "TRACERS", ("no2",))  # one tracer keeps the placebo loops short
    days, gas = _data(drop=0.6)
    res = A.analyse(days, gas, EVENTS, reps=200)
    m = res["matching"][(res["matching"].variant == "main") & (res["matching"].event == "tet_2025")]
    assert len(m) == 1
    assert m.effect.iloc[0] == pytest.approx(-40.0, abs=6)
    assert (m.reading == A.DROP).all()
