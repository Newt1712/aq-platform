"""analysis/deweathering_eval.py on made-up data with known answers; needs no project data."""
import numpy as np
import pandas as pd
import pytest

from aqp.analysis import deweathering as dw
from aqp.analysis import deweathering_eval as ev

FAST = {**dw.GBM, "max_iter": 15}
TWO_POINTS = ({"learning_rate": 0.1, "max_leaf_nodes": 2}, {"learning_rate": 0.1, "max_leaf_nodes": 15})


def _table(seed: int = 0) -> pd.DataFrame:
    """Three years. y depends on today's boundary layer and on an interaction of wind and rain."""
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2016-01-01", "2018-12-31")
    d = pd.DataFrame({c: rng.normal(0, 1, len(idx)) for c in dw.FEATURES_M2}, index=idx)
    d["y"] = 3.0 + 0.5 * d.blh_day + 0.8 * np.sign(d.wind_speed) * np.sign(d.rain) + rng.normal(0, 0.1, len(idx))
    d["special"] = False
    d.loc["2017-01-20":"2017-01-30", "special"] = True
    d["month"] = idx.month
    return d


def test_nested_cv_never_learns_the_year_it_predicts():
    d = _table()
    pred, choices = ev.nested(d, "gbm", TWO_POINTS, jobs=1, base=FAST)
    shifted = d.copy()
    shifted.loc[shifted.index.year == 2017, "y"] += 5.0  # only the outcomes of 2017 change
    pred2, _ = ev.nested(shifted, "gbm", TWO_POINTS, jobs=1, base=FAST)
    in_2017 = d.index.year == 2017
    assert np.allclose(pred[in_2017], pred2[in_2017])  # 2017 is predicted (and tuned) without its outcomes
    assert not np.allclose(pred[~in_2017], pred2[~in_2017])  # the other years did learn from 2017
    assert choices.outer_year.tolist() == [2016, 2017, 2018] and pred.notna().all()


def test_inner_loop_picks_the_grid_point_that_fits_the_interaction():
    _, choices = ev.nested(_table(), "gbm", TWO_POINTS, jobs=1, base={**dw.GBM, "max_iter": 40})
    assert (choices.max_leaf_nodes == 15).all()  # two leaves cannot represent wind x rain


def test_ridge_grid_prefers_little_shrinkage_on_a_strong_linear_signal():
    d = _table()
    d["y"] = 3.0 + d.blh_day + np.random.default_rng(1).normal(0, 0.05, len(d))
    _, choices = ev.nested(d, "ridge", (0.01, 1e6), jobs=1)
    assert (choices.alpha == 0.01).all() and not choices.dw_point_chosen.any()


def test_the_dw_point_is_in_the_registered_grids():
    assert ev.dw_point("gbm", ev.GBM_GRID) is not None and ev.dw_point("ridge", ev.RIDGE_GRID) is not None
    assert len(ev.GBM_GRID) == 9 and len(ev.RIDGE_GRID) == 6


def test_paired_comparison_reads_the_interval():
    rng = np.random.default_rng(0)
    se = pd.DataFrame({"M0": rng.exponential(1.0, 400), "M2": rng.exponential(0.5, 400)})
    se["ridge"] = se.M2
    same = ev.compare(se, (("M2", "ridge", "E2"),), reps=200).iloc[0]
    assert same.delta_r2 == 0 and same.ci_low == 0 and same.ci_high == 0 and same.reading == "not distinguishable"
    se["ridge"] = se.M0 * 0.9
    assert ev.compare(se, (("M2", "ridge", "E2"),), reps=200).iloc[0].reading == "boosting better"
    assert ev.compare(se, (("ridge", "M2", "E2"),), reps=200).iloc[0].reading == "linear better"


def test_errors_in_micrograms_use_the_exponential_of_the_prediction():
    idx = pd.date_range("2017-01-01", periods=10)
    d = pd.DataFrame({"y": np.log(20.0), "special": False}, index=idx)
    pred = pd.DataFrame({"M2": np.log(10.0)}, index=idx)
    m = ev.metrics(d, pred, reps=50).set_index("model").loc["M2"]
    assert m.mae_ug == pytest.approx(10.0) and m.median_ae_ug == pytest.approx(10.0)
    assert m.bias_ln == pytest.approx(np.log(2.0)) and m.rmse_ln == pytest.approx(np.log(2.0))


def test_error_tables_by_level_season_and_year():
    d = _table()
    pred = pd.DataFrame({"M0": d.y.mean(), "M2": d.y.mean()}, index=d.index)
    se = dw.squared_errors(d, pred)
    e = ev.errors(d, pred, se)
    assert len(e["by_level"]) == ev.LEVELS and e["by_level"].mean_residual_pct.is_monotonic_increasing
    assert e["by_season"].season.tolist() == list(ev.SEASONS)
    assert e["by_year"].year.tolist() == [2016, 2017, 2018] and len(e["largest"]) == ev.LARGEST
    assert e["autocorrelation_pairs"] == int(dw.scored(d).sum()) - 2  # the special run breaks the chain once


def _calibration_case(k: float, seed: int = 0) -> tuple:
    """A signal s the model knows, y = 3 + s + noise; the prediction is 3 + k * s."""
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2016-01-01", periods=900)
    s = rng.normal(0, 0.5, len(idx))
    d = pd.DataFrame({"y": 3.0 + s + rng.normal(0, 0.3, len(idx)), "special": False}, index=idx)
    pred = pd.DataFrame({"M2": 3.0 + k * s, "ridge": 3.0 + k * s}, index=idx)
    return d, pred


def test_calibration_slope_reads_calibrated_shrunk_and_spread_predictions():
    for k, reading in ((1.0, "calibrated"), (0.5, "pulled towards the middle"), (2.0, "spread too far")):
        d, pred = _calibration_case(k)
        _, slope = ev.calibration(d, pred, reps=200)
        row = slope.set_index("model").loc["M2"]
        assert row.reading == reading and row.slope == pytest.approx(1 / k, rel=0.1)


def test_calibration_groups_by_prediction_not_by_observation():
    d, pred = _calibration_case(1.0)
    bins, _ = ev.calibration(d, pred, reps=50)
    m2 = bins[bins.model == "M2"]
    assert len(m2) == ev.LEVELS and m2.days.sum() == len(d)
    assert m2.predicted_from.is_monotonic_increasing
    # a calibrated model: no level is biased, while grouping by the observation shows regression to the mean
    assert m2.mean_residual_pct.abs().max() < 8
    res = d.y - pred.M2
    by_obs = res.groupby(pd.qcut(d.y, ev.LEVELS, labels=False)).mean()
    assert ev.pct(by_obs.iloc[0]) < -15 and ev.pct(by_obs.iloc[-1]) > 15


def test_calibration_leaves_out_special_days():
    d, pred = _calibration_case(1.0)
    d.loc[d.index[:100], "special"] = True
    d.loc[d.index[:100], "y"] += 3.0  # wildly off, but not scored
    bins, slope = ev.calibration(d, pred, reps=50)
    assert slope.set_index("model").loc["M2"].days == len(d) - 100
    assert bins[bins.model == "M2"].mean_residual_pct.abs().max() < 8


def test_the_winter_shown_is_the_one_with_most_scored_days():
    d = _table()
    d.loc["2017-12-01":"2018-02-28", "y"] = np.nan
    year, first, last, days = ev.busiest_winter(d)
    assert (year, first, last) == (2017, pd.Timestamp("2016-12-01"), pd.Timestamp("2017-02-28"))
    assert days == 90 - 11
