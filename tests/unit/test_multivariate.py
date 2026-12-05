"""analysis/multivariate.py on made-up days with known answers; needs no project data."""
import numpy as np
import pandas as pd
import pytest

from aqp.analysis import multivariate as M
from aqp.analysis import q1_cycles as Q1
from aqp.integrate.features_daily import season_of


def _days(local: float = 0.4, seed: int = 0) -> pd.DataFrame:
    """Box model: C = bg + Q / V with the local part = `local` of C at the mean of every season."""
    rng = np.random.default_rng(seed)
    idx = Q1.CALENDAR
    wind = np.exp(rng.normal(0.7, 0.3, len(idx)))
    blh = np.exp(rng.normal(6.3, 0.3, len(idx)))
    v = wind * blh
    vbar = np.exp(np.mean(np.log(v)))
    c = 40 * (1 - local) + 40 * local * vbar / v
    d = pd.DataFrame({"wind_speed": wind, "blh_day": blh, "rain": rng.gamma(0.5, 2, len(idx)),
                      "wind_steadiness": rng.uniform(0.2, 1, len(idx)),
                      "season": season_of(idx).to_numpy(), "wd_q4": rng.choice(M.QUADRANTS, len(idx))}, index=idx)
    d["rain_1mm"] = d.rain >= 1
    d["ventilation"] = v
    d["log_fires"] = np.log1p(rng.poisson(3, len(idx)))
    d["y"] = np.log(c * np.exp(rng.normal(0, 0.02, len(idx))))
    return d


def test_box_slope_recovers_the_local_share_and_reads_it():
    v = M.ventilation(_days(local=1 / 3), reps=200)
    assert v.local_share.to_numpy() == pytest.approx([1 / 3] * 4, abs=0.06)
    assert (v.reading == M.MATCHES).all()
    hi = M.ventilation(_days(local=0.8), reps=200)
    assert (hi.reading == M.HIGHER).all()


def test_regression_finds_the_ventilation_term_and_low_vif():
    d = _days(local=1.0)  # C = 40 * vbar / V: ln C falls by ln 2 per doubling of wind
    r, v = M.regression(d, reps=100)
    wind = r.set_index("term").loc["log_wind"]
    assert wind.coef == pytest.approx(-1.0, abs=0.05)
    assert wind.pct == pytest.approx(-50.0, abs=3)
    assert v.set_index("term").loc["log_wind", "vif"] < 2 and not v.notable.any()


def test_vif_flags_collinear_columns():
    rng = np.random.default_rng(1)
    a = rng.normal(size=300)
    X = pd.DataFrame({"a": a, "b": a + rng.normal(0, 0.1, 300), "c": rng.normal(size=300)})
    v = M.vif(X)
    assert v["a"] > M.VIF_HIGH and v["b"] > M.VIF_HIGH and v["c"] < 1.5


def test_spearman_is_symmetric_and_counts_days():
    s = M.spearman(_days())
    assert set(s.season) == {"all", *M.SEASONS}
    row = s[(s.season == "all") & (s.a == "y") & (s.b == "ventilation")].iloc[0]
    assert row.rho < -0.5 and row.n == len(Q1.CALENDAR)


def test_reading_separates_undetermined_from_matching():
    assert M.box_reading(0.2, 0.45) == M.MATCHES
    assert M.box_reading(-0.19, 0.46) == M.UNDETERMINED
    assert M.box_reading(0.4, 0.6) == M.HIGHER
    assert M.box_reading(0.05, 0.25) == M.LOWER
    assert M.box_reading(-0.1, 0.25) == M.LOWER_ZERO


def test_local_share_is_minus_the_ventilation_coefficient():
    d = _days(local=1 / 3)
    r, _ = M.regression(d, pooled_ventilation=True, reps=100)
    ls = M.local_share(r.assign(source="x")).iloc[0]
    assert ls.local_share == pytest.approx(1 / 3, abs=0.06)
    assert ls.ci_low < ls.local_share < ls.ci_high and ls.reading == M.MATCHES
