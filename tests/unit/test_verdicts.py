"""analysis/verdicts.py and analysis/all_tests.py on made-up numbers; needs no project data."""
import numpy as np
import pandas as pd
import pytest

from aqp.analysis import all_tests as A
from aqp.analysis import verdicts as V


@pytest.mark.parametrize("estimate, low, high, direction, expected", [
    (5.0, 1.0, 9.0, 1, "supported"), (5.0, -1.0, 9.0, 1, "not supported"), (-5.0, -9.0, -1.0, 1, "contradicted"),
    (-5.0, -9.0, -1.0, -1, "supported"), (5.0, 1.0, 9.0, -1, "contradicted"), (2.0, 0.0, 4.0, 1, "not supported"),
    (np.nan, 1.0, 2.0, 1, "not supported"), (1.0, np.nan, np.nan, 1, "not supported")])
def test_interval_rule(estimate, low, high, direction, expected):
    assert V.from_interval(estimate, low, high, direction) == expected


def test_supported_is_exactly_the_old_not_rejected():
    # for an estimate inside its interval (every real case); the old rule called an estimate above 0 with a whole
    # interval below 0 "not rejected", the new one does not
    rng = np.random.default_rng(0)
    for a, b, u in rng.uniform(-1, 1, (500, 3)):
        lo, hi = min(a, b), max(a, b)
        e = lo + (u + 1) / 2 * (hi - lo)
        old_rejected = lo <= 0 <= hi or e <= 0
        assert (V.from_interval(e, lo, hi) == V.SUPPORTED) == (not old_rejected)


def test_point_rule_and_combine():
    assert V.from_point(1.0) == "consistent" and V.from_point(-1.0) == "inconsistent"
    assert V.from_point(-1.0, direction=-1) == "consistent"
    assert V.combine(["supported"] * 3) == "supported"
    assert V.combine(["supported", "not supported"]) == "not supported"
    assert V.combine(["supported", "contradicted", "not supported"]) == "contradicted"


def test_direction_check_finds_a_flip_and_counts_missing_and_zero_intervals():
    df = pd.DataFrame({"g": ["a"] * 4 + ["b"] * 2, "variant": ["main", "core", "qc_ok", "terciles", "main", "core"],
                       "est": [3.0, 2.0, -1.0, np.nan, -2.0, -4.0], "lo": [1.0, -1.0, -3.0, np.nan, -3.0, -5.0],
                       "hi": [5.0, 4.0, 1.0, np.nan, -1.0, -3.0]})
    c = V.direction_check(df, ["g"], "est", "lo", "hi").set_index("g")
    assert c.loc["a", "criterion_1_6_2"] == "not met" and c.loc["a", "flipped"] == "qc_ok"
    assert (c.loc["a", "variants"], c.loc["a", "same_sign"], c.loc["a", "without_estimate"],
            c.loc["a", "ci_contains_0"]) == (3, 1, 1, 2)
    assert c.loc["b", "criterion_1_6_2"] == "met"
    assert "không đạt" in V.direction_lines(c.reset_index(), ["g"])


def test_approximate_p_from_an_interval():
    assert A.approx_p(0.0, -1.0, 1.0) == pytest.approx(1.0)
    assert A.approx_p(1.96, 0.0, 3.92) == pytest.approx(0.05, abs=1e-4)  # interval touching 0 -> p = 0.05
    assert np.isnan(A.approx_p(1.0, np.nan, 2.0))
    # a ratio in % is measured on the log scale
    e, lo, hi = A.to_scale([20.0, 0.0, 44.0], "log_pct")
    assert lo == 0.0 and e == pytest.approx(np.log(1.2))


def test_benjamini_hochberg():
    p = pd.Series([0.01, 0.04, 0.03, np.nan, 0.5])
    q = A.bh(p)
    assert np.isnan(q[3])
    # ranks 0.01, 0.03, 0.04, 0.5 -> 0.04, 0.06, 0.0533, 0.5 -> made monotone: 0.04, 0.0533, 0.0533, 0.5
    assert q[0] == pytest.approx(0.04) and q[2] == pytest.approx(0.04 * 4 / 3) and q[1] == pytest.approx(0.04 * 4 / 3)
    assert q[4] == pytest.approx(0.5)
