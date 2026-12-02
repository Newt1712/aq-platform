"""analysis/synthesis.py on small made-up tables; needs no project data."""
import numpy as np
import pandas as pd
import pytest

from aqp.analysis import synthesis as S


def _tables() -> dict:
    q1 = pd.DataFrame({"source": ["hanoi_network"] * 2 + ["us_embassy"] * 2, "variant": ["main", "core"] * 2,
                       "test": "weekday_minus_weekend", "difference": [-2.0, -1.0, 2.0, 3.0],
                       "ci_low": [-5.0, -8.0, -4.0, -2.0], "ci_high": [4.0, 5.0, 6.0, 7.0],
                       "b_median": [20.0, 20.0, 40.0, 40.0], "verdict": "not supported"})
    m4 = pd.DataFrame({"event": "tet_2025", "source": "hanoi_network", "variant": ["main", "scheme_sens_terciles"],
                       "effect": [5.0, -10.0], "ci_low": [-20.0, -50.0], "ci_high": [40.0, 20.0],
                       "raw_effect": [-30.0, -30.0], "diff": [0.4, -0.1], "diff_ci_low": [0.1, -0.4],
                       "diff_ci_high": [0.7, 0.2]})
    q4 = pd.DataFrame({"source": "hanoi_network", "event": "tet_2025", "hypothesis": ["a_decrease", "b_adjusted_smaller"],
                       "verdict": ["not supported", "supported"]})
    placebo = pd.DataFrame({"event": "tet_2025", "source": "hanoi_network", "adj": np.linspace(-0.5, 0.5, 1001)})
    q4m = pd.DataFrame({"variant": ["main", "b"], "effect": [4.0, -2.0], "ci_low": [-18.0, -28.0],
                        "ci_high": [29.0, 30.0], "raw_effect": [-6.0, -5.0], "diff": [0.1, 0.0],
                        "diff_ci_low": [-0.04, -0.2], "diff_ci_high": [0.28, 0.2], "verdict": "not supported"})
    return {"q1": q1, "q4_matching": m4, "q4": q4, "q4_placebo": placebo, "q4m": q4m,
            "q4m_precision": pd.DataFrame({"smallest_detectable_drop_pct": [19.0]})}


def test_bounds_read_the_interval_and_the_worst_variant():
    b = S.bounds(_tables()).set_index(["origin", "source"])
    tet = b.loc[("Q4", "hanoi_network")]
    assert tet.largest_drop == 20.0 and tet.largest_rise == 40.0 and tet.largest_drop_any_variant == 50.0
    assert tet.variants_kept_sign == "not met"
    # q2.5 of an even spread over -0.5..0.5 is -0.475 on the log scale
    assert tet.smallest_detectable_drop == pytest.approx(-100 * np.expm1(-0.475), abs=0.1)
    wk = b.xs("hanoi_network", level="source")
    wk = wk[wk.index.str.startswith("Q1")].iloc[0]
    assert (wk.estimate, wk.ci_low, wk.ci_high, wk.largest_drop_any_variant) == (-10.0, -25.0, 20.0, 40.0)
    q4m = b.loc[("Q4M", "us_embassy")]
    assert (q4m.largest_drop, q4m.largest_drop_any_variant, q4m.smallest_detectable_drop) == (18.0, 28.0, 19.0)


def test_raw_against_adjusted_keeps_the_registered_verdict_and_checks_the_sign():
    rv = S.raw_vs_adjusted(_tables()).set_index("origin")
    q4 = rv.loc["Q4 (b)"]
    assert q4.verdict == "supported" and q4.diff_kept_sign == "not met"
    assert rv.loc["Q4M (kết quả phụ)"].verdict == "not supported"


def test_detectable_without_placebos_is_empty():
    assert np.isnan(S.detectable(pd.DataFrame({"event": [], "source": [], "adj": []}), "tet_2025", "x"))
