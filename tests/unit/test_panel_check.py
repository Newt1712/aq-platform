"""analysis/panel_check.py on made-up station-days with known answers; needs no project data."""
import numpy as np
import pandas as pd
import pytest

from aqp.analysis import panel_check as P
from aqp.analysis import q1_cycles as Q1


def _daily(seed: int = 0) -> pd.DataFrame:
    """Same city level every day; two 'dirty' stations (x2) report only in winter, two clean ones (x0.5) only in summer."""
    rng = np.random.default_rng(seed)
    rows = []
    level = 30 * np.exp(rng.normal(0, 0.05, len(Q1.CALENDAR)))
    month = Q1.CALENDAR.month
    stations = {1: 1.0, 2: 1.0, 4: 2.0, 6: 2.0, 5: 0.5, 7: 0.5}
    for loc, factor in stations.items():
        for i, day in enumerate(Q1.CALENDAR):
            if loc in (4, 6) and month[i] not in (12, 1, 2):
                continue
            if loc in (5, 7) and month[i] not in (6, 7, 8):
                continue
            rows.append({"location_id": loc, "source": "hanoi_network", "parameter": "pm25", "date": day,
                         "value": level[i] * factor * np.exp(rng.normal(0, 0.02))})
    return pd.DataFrame(rows)


def test_station_effects_recover_the_factors():
    a = P.station_effects(P.network_days(_daily()))
    rel = np.exp(a - a.loc[1])
    assert rel.loc[4] == pytest.approx(2.0, rel=0.03)
    assert rel.loc[5] == pytest.approx(0.5, rel=0.03)
    assert a.mean() == pytest.approx(0.0, abs=1e-9)


def test_adjustment_removes_a_season_gap_made_by_the_stations():
    d = P.network_days(_daily())
    raw = P.city(d, min_stations=3)
    adj = P.city(d, min_stations=3, effects=P.station_effects(d))
    winter = lambda c: c[c.index.month.isin([12, 1])].median()  # noqa: E731
    summer = lambda c: c[c.index.month.isin([6, 7, 8])].median()  # noqa: E731
    assert winter(raw) / summer(raw) > 1.05          # composition alone makes winter look dirtier
    assert winter(adj) / summer(adj) == pytest.approx(1.0, abs=0.04)


def test_panel_needs_enough_panel_stations():
    d = P.network_days(_daily())
    c = P.city(d, {1, 2, 4}, 3)
    assert c[c.index.month == 6].isna().all() and c[c.index.month == 1].notna().all()


def test_reading_rules():
    t = pd.DataFrame({"variant": ["main", "A", "B", "C"], "test": "x", "estimate": [5.0, 4.0, 3.0, -1.0],
                      "verdict": ["supported", "supported", "not supported", "not supported"]})
    r = P.reading(t).reading.tolist()
    assert r == ["", P.SAME, P.CERTAINTY, P.DEPENDS]
