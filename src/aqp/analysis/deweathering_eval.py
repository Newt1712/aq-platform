"""Deweathering, extra evaluation (DW-E): errors in µg/m³, a model comparison with a paired CI, tuning by nested
cross-validation and an error analysis of M2.

Method fixed in docs/problem.md 2.1 ("DW-E") after the DW results had been seen and before any number below was
computed. The registered verdicts D1 and D2 stay on the fixed-parameter models of deweathering.py; nothing here is
a registered test, and nothing goes into all_tests.

Reads   what deweathering.load reads, and data/processed/deweathered.parquet (the DW out-of-sample predictions)
Writes  reports/deweathering_eval/{scores, metrics, comparisons, tuning_choices, errors_by_level, errors_by_season,
        errors_by_year, largest_errors, calibration_by_prediction, calibration_slope}.csv,
        reports/deweathering_eval.md, reports/figures/deweathering_eval.png

Rules
  E1 metrics     out-of-sample predictions of M0, M1, M2, ridge and the two tuned models: RMSE of ln PM2.5, MAE and
                 median absolute error in µg/m³ with exp(ln prediction), mean residual (ln observed - ln predicted);
                 CI of the MAE by the DW block bootstrap.
  E2 comparison  delta R2 = R2_cv(a) - R2_cv(b), the same resampled days for both models (paired). Reading: CI above
                 0 -> boosting better, below 0 -> linear better, else not distinguishable.
  E3 tuning      nested leave-one-year-out: for each outer year, each training year is predicted by a model fitted on
                 the other training years; the grid point with the smallest pooled inner SSE is chosen (the first on
                 a tie), refitted on every training year and used for the outer year. GBM_GRID on the M2 features
                 (the DW point is in it), RIDGE_GRID for ridge.
  E4 errors      residuals of M2 (out of sample) by quintile of observed PM2.5, season and year; the LARGEST days with
                 their weather and fires; lag-1 autocorrelation over pairs of consecutive scored days.
  E5 figure      R2_cv with CIs; observed PM2.5 against M2 and M0 in the winter (Dec-Feb) with the most scored days,
                 chosen from the counts only.
  E6 calibration added 2026-12-05, after every result above (docs/problem.md 2.1, "DW-E", E6). For M2 and ridge
                 (fixed parameters): mean residual and MAE by quintile of the PREDICTION, and the slope of ln observed
                 on ln predicted with the DW block bootstrap CI. Reading: slope 1 = calibrated; below 1 = predictions
                 spread too far; above 1 = predictions pulled towards the middle. E4 groups by the OBSERVED value,
                 which shows the same pattern for any model with R2 < 1 (regression to the mean), so it says nothing
                 about calibration.

Boosting runs in JOBS processes of one thread each: on a table this small, more threads per fit are slower.

CLI: aqp analysis deweathering-eval
"""
from pathlib import Path

import numpy as np
import pandas as pd

from aqp.analysis import deweathering as dw
from aqp.analysis.stats import REPS, bootstrap_ci
from aqp.config import REPORTS_DIR
from aqp.integrate.features_daily import season_of

GBM_GRID = tuple({"learning_rate": lr, "max_leaf_nodes": leaves}
                 for lr in (0.025, 0.05, 0.1) for leaves in (7, 15, 31))
RIDGE_GRID = (0.01, 0.1, 1.0, 10.0, 100.0, 1000.0)
JOBS = 6
LARGEST = 10
LEVELS = 5
SEASONS = ("winter", "spring", "summer", "autumn")
FIXED = ("M0", "M1", "M2", "ridge")
COMPARISONS = (("M2", "ridge", "E2"), ("M2_tuned", "ridge_tuned", "E2"),
               ("M2_tuned", "M2", "E3"), ("ridge_tuned", "ridge", "E3"))
OUT = "deweathering_eval"


def pct(x: float) -> float:
    return float(100 * np.expm1(x))


# ---- E3: nested cross-validation ------------------------------------------------------------------------------
def _fit_predict(kind: str, point, X_train: np.ndarray, y_train: np.ndarray, X_test: np.ndarray,
                 base: dict) -> np.ndarray:
    """One fit with one grid point (boosting parameters, or a ridge alpha), on one thread."""
    from threadpoolctl import threadpool_limits
    with threadpool_limits(limits=1):
        if kind == "gbm":
            from sklearn.ensemble import HistGradientBoostingRegressor
            model = HistGradientBoostingRegressor(**{**base, **point})
        else:
            from sklearn.impute import SimpleImputer
            from sklearn.linear_model import Ridge
            from sklearn.pipeline import make_pipeline
            from sklearn.preprocessing import StandardScaler
            model = make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), Ridge(alpha=point))
        return model.fit(X_train, y_train).predict(X_test)


def _inner_sse(kind: str, grid: tuple, X: np.ndarray, y: np.ndarray, train: np.ndarray, test: np.ndarray,
               base: dict) -> list:
    """Pooled squared error on `test` of every grid point fitted on `train` (boolean masks)."""
    return [float(((_fit_predict(kind, p, X[train], y[train], X[test], base) - y[test]) ** 2).sum()) for p in grid]


def dw_point(kind: str, grid: tuple):
    """Position of the DW configuration in the grid, or None."""
    point = ({"learning_rate": dw.GBM["learning_rate"], "max_leaf_nodes": dw.GBM["max_leaf_nodes"]}
             if kind == "gbm" else dw.RIDGE_ALPHA)
    return grid.index(point) if point in grid else None


def nested(d: pd.DataFrame, kind: str, grid: tuple, jobs: int = JOBS, base: dict | None = None) -> tuple:
    """E3 -> (calendar-indexed out-of-sample predictions, one row per outer year with the chosen grid point)."""
    from joblib import Parallel, delayed
    base = dict(dw.GBM if base is None else base)
    X = d[list(dw.FEATURES_M2)].to_numpy(float)
    y = d.y.to_numpy(float)
    use = dw.scored(d).to_numpy()
    years = d.index.year.to_numpy()
    with_days = sorted({int(v) for v in years[use]})
    outer = [o for o in sorted({int(v) for v in years}) if any(i != o for i in with_days)]
    pairs = [(o, i) for o in outer for i in with_days if i != o]
    run = Parallel(n_jobs=jobs if kind == "gbm" else 1)
    sse = run(delayed(_inner_sse)(kind, grid, X, y, use & (years != o) & (years != i), use & (years == i), base)
              for o, i in pairs)
    inner = pd.DataFrame(sse, index=pd.MultiIndex.from_tuples(pairs, names=["outer", "inner"]))
    inner = inner.groupby(level="outer").sum()
    chosen = {o: int(np.argmin(inner.loc[o].to_numpy())) for o in outer}
    fits = run(delayed(_fit_predict)(kind, grid[chosen[o]], X[use & (years != o)], y[use & (years != o)],
                                     X[years == o], base) for o in outer)
    pred = pd.Series(np.nan, index=d.index, dtype=float)
    ref = dw_point(kind, grid)
    rows = []
    for o, p in zip(outer, fits):
        pred[years == o] = p
        point = grid[chosen[o]]
        rows.append({"model": "M2_tuned" if kind == "gbm" else "ridge_tuned", "outer_year": o,
                     **(point if kind == "gbm" else {"alpha": point}),
                     "inner_sse": float(inner.loc[o].iloc[chosen[o]]),
                     "inner_sse_dw_point": float(inner.loc[o].iloc[ref]) if ref is not None else np.nan,
                     "dw_point_chosen": ref is not None and chosen[o] == ref})
    return pred, pd.DataFrame(rows)


# ---- E1, E2 -------------------------------------------------------------------------------------------------
def scores(se: pd.DataFrame, reps: int = REPS) -> pd.DataFrame:
    """R2_cv against M0 with the DW bootstrap, for every column but M0."""
    base = se.M0.to_numpy()
    rows = []
    for name in [c for c in se.columns if c != "M0"]:
        m = se[name].to_numpy()
        lo, hi = bootstrap_ci(dw.r2, [(m, base)], reps=reps)
        rows.append({"model": name, "r2_cv": dw.r2(m, base), "ci_low": lo, "ci_high": hi,
                     "days": int((~np.isnan(m) & ~np.isnan(base)).sum())})
    return pd.DataFrame(rows)


def metrics(d: pd.DataFrame, pred: pd.DataFrame, reps: int = REPS) -> pd.DataFrame:
    """E1."""
    use = dw.scored(d).to_numpy()
    y = d.y.to_numpy(float)
    rows = []
    for name in pred.columns:
        p = pred[name].to_numpy(float)
        ok = use & ~np.isnan(p)
        ae = np.where(ok, np.abs(np.exp(y) - np.exp(p)), np.nan)
        lo, hi = bootstrap_ci(np.nanmean, [(ae,)], reps=reps)
        res = (y - p)[ok]
        rows.append({"model": name, "days": int(ok.sum()), "rmse_ln": float(np.sqrt(np.mean(res ** 2))),
                     "mae_ug": float(np.nanmean(ae)), "mae_ci_low": lo, "mae_ci_high": hi,
                     "median_ae_ug": float(np.nanmedian(ae)), "bias_ln": float(np.mean(res))})
    return pd.DataFrame(rows)


def _delta(a: np.ndarray, b: np.ndarray, base: np.ndarray) -> float:
    return dw.r2(a, base) - dw.r2(b, base)


def compare(se: pd.DataFrame, pairs: tuple = COMPARISONS, reps: int = REPS) -> pd.DataFrame:
    """E2 with its reading; the tuned-minus-fixed rows of E3 are descriptive."""
    base = se.M0.to_numpy()
    rows = []
    for a, b, rule in pairs:
        if a not in se or b not in se:
            continue
        A, B = se[a].to_numpy(), se[b].to_numpy()
        lo, hi = bootstrap_ci(_delta, [(A, B, base)], reps=reps)
        if rule == "E2":
            reading = "boosting better" if lo > 0 else "linear better" if hi < 0 else "not distinguishable"
        else:
            reading = "descriptive"
        rows.append({"a": a, "b": b, "rule": rule, "delta_r2": _delta(A, B, base), "ci_low": lo, "ci_high": hi,
                     "reading": reading})
    return pd.DataFrame(rows)


# ---- E4, E5 -------------------------------------------------------------------------------------------------
def errors(d: pd.DataFrame, pred: pd.DataFrame, se: pd.DataFrame) -> dict:
    """E4 for M2 (needs the columns M0 and M2 in pred and se)."""
    use = dw.scored(d)
    res = (d.y - pred.M2)[use]
    obs, fit = np.exp(d.y[use]), np.exp(pred.M2[use])
    ae = (obs - fit).abs()
    level = pd.qcut(obs, LEVELS, labels=False)
    by_level = pd.DataFrame([{"level": q + 1, "pm25_from": float(obs[level == q].min()),
                              "pm25_to": float(obs[level == q].max()), "days": int((level == q).sum()),
                              "mean_residual_pct": pct(res[level == q].mean()),
                              "mae_ug": float(ae[level == q].mean())} for q in range(LEVELS)])
    season = pd.Series(season_of(pd.Series(res.index)).to_numpy(), index=res.index)
    se2, se0 = se.M2[use], se.M0[use]

    def group(mask) -> dict:
        return {"days": int(mask.sum()), "r2_M2": dw.r2(se2[mask].to_numpy(), se0[mask].to_numpy()),
                "mean_residual_pct": pct(res[mask].mean()), "mae_ug": float(ae[mask].mean())}

    by_season = pd.DataFrame([{"season": s, **group(season == s)} for s in SEASONS])
    years = res.index.year
    by_year = pd.DataFrame([{"year": int(yr), **group(years == yr)} for yr in sorted(set(years))])
    top = res.abs().sort_values(ascending=False).index[:LARGEST]
    largest = pd.DataFrame({"date": top.strftime("%Y-%m-%d"), "observed_ug": obs[top].to_numpy(),
                            "predicted_ug": fit[top].to_numpy(), "residual_pct": [pct(v) for v in res[top]],
                            "season": season[top].to_numpy(), "rain_mm": d.rain[top].to_numpy(),
                            "wind_speed": d.wind_speed[top].to_numpy(), "blh_night": d.blh_night[top].to_numpy(),
                            "fires_upwind": np.expm1(d.log_fires[top].to_numpy())})
    r = (d.y - pred.M2).where(use)
    lagged = r.shift(1)
    ok = r.notna() & lagged.notna()
    return {"by_level": by_level, "by_season": by_season, "by_year": by_year, "largest": largest,
            "autocorrelation": float(np.corrcoef(r[ok], lagged[ok])[0, 1]), "autocorrelation_pairs": int(ok.sum())}


def _slope(y: np.ndarray, p: np.ndarray) -> float:
    """OLS slope of y on p over the positions where both exist."""
    ok = ~np.isnan(y) & ~np.isnan(p)
    if ok.sum() < 3 or np.var(p[ok]) == 0:
        return np.nan
    return float(np.polyfit(p[ok], y[ok], 1)[0])


def calibration(d: pd.DataFrame, pred: pd.DataFrame, models: tuple = ("M2", "ridge"),
                reps: int = REPS) -> tuple:
    """E6 -> (errors by quintile of the prediction, slope of ln observed on ln predicted with its CI)."""
    use = dw.scored(d)
    y = d.y.where(use).to_numpy(float)
    bins, slopes = [], []
    for name in models:
        p = pred[name].where(use)
        ok = p.notna()
        res = (d.y - p)[ok]
        level = pd.qcut(p[ok], LEVELS, labels=False)
        ae = (np.exp(d.y[ok]) - np.exp(p[ok])).abs()
        for q in range(LEVELS):
            m = level == q
            bins.append({"model": name, "level": q + 1, "predicted_from": float(np.exp(p[ok][m].min())),
                         "predicted_to": float(np.exp(p[ok][m].max())), "days": int(m.sum()),
                         "mean_residual_pct": pct(res[m].mean()), "mae_ug": float(ae[m].mean())})
        pa = p.to_numpy(float)
        lo, hi = bootstrap_ci(_slope, [(y, pa)], reps=reps)
        slopes.append({"model": name, "days": int(ok.sum()), "slope": _slope(y, pa), "ci_low": lo, "ci_high": hi,
                       "reading": ("calibrated" if lo <= 1 <= hi else
                                   "pulled towards the middle" if lo > 1 else "spread too far")})
    return pd.DataFrame(bins), pd.DataFrame(slopes)


def busiest_winter(d: pd.DataFrame) -> tuple:
    """E5: (year of its January, first day, last day, scored days) of the Dec-Feb winter with most scored days."""
    use = dw.scored(d).to_numpy()
    month, year = d.index.month.to_numpy(), d.index.year.to_numpy()
    winter = np.isin(month, (12, 1, 2))
    label = np.where(month == 12, year + 1, year)
    counts = pd.Series(use[winter]).groupby(label[winter]).sum()
    best = int(counts.idxmax())
    return best, pd.Timestamp(best - 1, 12, 1), pd.Timestamp(best, 3, 1) - pd.Timedelta(days=1), int(counts.max())


# ---- run ------------------------------------------------------------------------------------------------------
def analyse(d: pd.DataFrame, fixed: pd.DataFrame, jobs: int = JOBS, reps: int = REPS, base: dict | None = None,
            gbm_grid: tuple = GBM_GRID, ridge_grid: tuple = RIDGE_GRID) -> dict:
    """fixed: calendar-indexed out-of-sample predictions of DW, columns FIXED."""
    pred = fixed[list(FIXED)].copy()
    pred["M2_tuned"], gbm_choice = nested(d, "gbm", gbm_grid, jobs, base)
    pred["ridge_tuned"], ridge_choice = nested(d, "ridge", ridge_grid, jobs, base)
    choices = pd.concat([gbm_choice, ridge_choice], ignore_index=True)
    # implementation check: an outer year that chose the DW point must reproduce the DW prediction of that year
    years = d.index.year
    diff = []
    for r in choices.itertuples(index=False):
        tuned, fixed_name = ("M2_tuned", "M2") if r.model == "M2_tuned" else ("ridge_tuned", "ridge")
        sel = years == r.outer_year
        diff.append(float((pred[tuned][sel] - pred[fixed_name][sel]).abs().max()) if r.dw_point_chosen else np.nan)
    choices["max_abs_diff_vs_dw"] = diff
    se = dw.squared_errors(d, pred)
    cal_bins, cal_slope = calibration(d, pred, reps=reps)
    return {"pred": pred, "scores": scores(se, reps), "metrics": metrics(d, pred, reps),
            "comparisons": compare(se, reps=reps), "choices": choices, **errors(d, pred, se),
            "calibration_bins": cal_bins, "calibration_slope": cal_slope, "winter": busiest_winter(d)}


def fixed_predictions(root: Path, d: pd.DataFrame) -> tuple:
    """The stored DW predictions; stops if they were made on other data than the current table."""
    p = pd.read_parquet(root / "processed" / "deweathered.parquet")
    p = p.set_index(pd.to_datetime(p.date)).reindex(d.index)
    same_y = np.allclose(p.y.to_numpy(float), d.y.to_numpy(float), equal_nan=True)
    same_special = bool((p.special.astype(bool).to_numpy() == d.special.to_numpy()).all())
    if not (same_y and same_special):
        raise SystemExit("data/processed/deweathered.parquet does not match the current data: "
                         "run `aqp analysis deweathering` first")
    return (pd.DataFrame({c: p[f"pred_{c}"].to_numpy(float) for c in FIXED}, index=d.index),
            str(p.model_version.dropna().iloc[0]))


def saved_results(root: Path) -> tuple:
    """(what figure() needs, the DW table) from the saved outputs: no refitting."""
    d = dw.load(root)
    fixed, _ = fixed_predictions(root, d)
    return {"scores": pd.read_csv(REPORTS_DIR / OUT / "scores.csv"), "pred": fixed, "winter": busiest_winter(d)}, d


def figure(res: dict, d: pd.DataFrame, folder: Path) -> None:
    try:
        import matplotlib
    except ImportError:
        raise SystemExit('figures need matplotlib: pip install -e ".[analysis]"') from None
    matplotlib.use("Agg")
    import matplotlib.dates as mdates
    import matplotlib.pyplot as plt

    surface, ink, ink2, blue, grey = "#fcfcfb", "#0b0b0b", "#52514e", "#1c5cab", "#898781"
    plt.rcParams.update({"figure.facecolor": surface, "axes.facecolor": surface, "savefig.facecolor": surface,
                         "font.family": ["Segoe UI", "DejaVu Sans"], "text.color": ink, "axes.labelcolor": ink2,
                         "xtick.color": ink2, "ytick.color": ink2, "axes.edgecolor": "#c3c2b7",
                         "axes.spines.top": False, "axes.spines.right": False, "grid.color": "#e1e0d9"})
    folder.mkdir(parents=True, exist_ok=True)
    fig, (left, right) = plt.subplots(1, 2, figsize=(13.5, 5.2), gridspec_kw={"width_ratios": [1, 1.3]})
    s = res["scores"].set_index("model")
    rows = [("M1: thời tiết cùng ngày (boosting)", "M1", blue, "o"),
            ("Ridge (tuyến tính), biến của M2", "ridge", grey, "o"),
            ("M2: thêm tích tụ, nghịch nhiệt (boosting)", "M2", blue, "o"),
            ("Ridge, tinh chỉnh bằng nested CV", "ridge_tuned", grey, "D"),
            ("M2, tinh chỉnh bằng nested CV", "M2_tuned", blue, "D")]
    for i, (label, name, color, marker) in enumerate(rows):
        r = s.loc[name]
        left.hlines(i, r.ci_low, r.ci_high, color=color, linewidth=2)
        left.plot(r.r2_cv, i, marker, color=color, markersize=8)
        left.annotate(f"{r.r2_cv:.2f}", (r.ci_high, i), xytext=(6, 0), textcoords="offset points", va="center",
                      fontsize=9, color=ink2)
    left.set_yticks(range(len(rows)), [r[0] for r in rows], fontsize=9)
    left.invert_yaxis()
    left.set_xlim(0, max(0.7, float(s.ci_high.max()) + 0.08))
    left.grid(axis="x")
    left.set_xlabel("R²_cv so với trung bình theo tháng (M0), CI 95 %")
    left.set_title("Mỗi năm được dự đoán bởi mô hình không học năm đó", loc="left", fontsize=10)

    year, first, last, days = res["winter"]
    win = d.loc[first:last]
    pred = res["pred"].loc[first:last]
    ok = dw.scored(d).loc[first:last]
    right.plot(win.index, np.exp(win.y.where(ok)), color=ink, linewidth=1.1, marker="o", markersize=2.5,
               label="Thực đo (ngày được chấm)")
    right.plot(win.index, np.exp(pred.M2), color=blue, linewidth=1.7, label="M2, dự đoán ngoài mẫu")
    right.plot(win.index, np.exp(pred.M0), color=grey, linewidth=1.2, linestyle="--",
               label="M0: trung bình theo tháng")
    special = win.special.to_numpy()
    labelled = False
    for k in np.flatnonzero(special & ~np.r_[False, special[:-1]]):
        end = k
        while end + 1 < len(special) and special[end + 1]:
            end += 1
        right.axvspan(win.index[k], win.index[end] + pd.Timedelta(days=1), color="#d6d4c8", linewidth=0,
                      label=None if labelled else "Ngày đặc biệt (không chấm)")
        labelled = True
    right.xaxis.set_major_formatter(mdates.DateFormatter("%d/%m"))
    right.set_ylabel("PM2.5 ngày (µg/m³)")
    right.grid(axis="y")
    right.legend(frameon=False, fontsize=9, loc="upper center", bbox_to_anchor=(0.5, -0.08), ncol=2)
    right.set_title(f"Mùa đông {year - 1}–{year % 100:02d} ({days} ngày được chấm): thực đo và dự đoán",
                    loc="left", fontsize=10)
    fig.suptitle("Deweathering: thời tiết dự đoán PM2.5 ở trạm Đại sứ quán tốt đến đâu", x=0.01, ha="left",
                 fontsize=13)
    fig.tight_layout(rect=(0, 0.09, 1, 1))
    fig.savefig(folder / "deweathering_eval.png", dpi=150)
    plt.close(fig)


def _table(df: pd.DataFrame, digits: int = 3) -> str:
    def cell(v):
        if isinstance(v, (bool, np.bool_)):
            return "yes" if v else "no"
        if isinstance(v, (float, np.floating)):
            return "—" if np.isnan(v) else f"{v:.{digits}f}"
        return str(v)
    head = "| " + " | ".join(df.columns) + " |\n|" + "---|" * len(df.columns) + "\n"
    return head + "".join("| " + " | ".join(cell(v) for v in r) + " |\n" for r in df.itertuples(index=False))


def report(res: dict, version: str) -> str:
    year, first, last, days = res["winter"]
    return f"""# Deweathering, đánh giá bổ sung: sai số theo µg/m³, so sánh mô hình, tinh chỉnh, phân tích sai số

> File **sinh tự động** bởi `src/aqp/analysis/deweathering_eval.py` (`aqp analysis deweathering-eval`); đừng sửa tay. Cách tính chốt trong `docs/problem.md` mục 2.1 ("DW-E") **sau khi** đã thấy kết quả DW và **trước khi** tính các số dưới đây. Phán quyết D1, D2 vẫn ở `reports/deweathering.md`; ở đây không có kiểm định đã đăng ký.

Cùng ngày, biến và cách để riêng từng năm như DW (dự đoán cố định: `{version}`). CI 95 %: block bootstrap 7 ngày, {REPS:,} lần, trên sai số đã có (không học lại).

## 1. R²_cv so với M0 (trung bình theo tháng)

{_table(res["scores"])}
## 2. Sai số đọc được (E1)

`rmse_ln`: trên thang ln. `mae_ug`, `median_ae_ug`: µg/m³, với dự đoán exp(ln dự đoán), gần trung vị dự đoán. `bias_ln` = trung bình (ln thực đo − ln dự đoán); dương nghĩa là dự đoán thấp.

{_table(res["metrics"])}
## 3. So sánh mô hình (E2) và tinh chỉnh so với tham số cố định (E3)

`delta_r2` = R²_cv(a) − R²_cv(b); CI lấy lại cùng một bộ ngày cho cả hai mô hình. Dòng E2 đọc theo quy tắc đã ghi; dòng E3 chỉ mô tả.

{_table(res["comparisons"])}
## 4. Tham số được chọn ở từng năm (E3)

Vòng trong chọn tổ hợp có tổng bình phương sai số nhỏ nhất trên các năm học. `inner_sse_dw_point`: cùng đại lượng với tham số của DW. `max_abs_diff_vs_dw`: năm nào chọn đúng tham số của DW thì dự đoán phải trùng DW (kiểm tra cài đặt).

{_table(res["choices"], 4)}
## 5. Phân tích sai số của M2 (E4, mô tả)

### 5.1 Theo mức PM2.5 thực đo (ngũ phân vị)

**Cách đọc:** bảng này chia theo giá trị **thực đo**. Với mọi mô hình có R² < 1, ngày thực đo thấp nhất gần như chắc chắn bị dự đoán cao hơn, và ngày thực đo cao nhất bị dự đoán thấp hơn (regression to the mean). Vì vậy bảng có ích cho bài toán cảnh báo (những ngày tệ nhất thường bị dự đoán thấp), nhưng **không** cho biết mô hình có co dự đoán về giữa hay không; câu hỏi đó là của mục 5.2.

{_table(res["by_level"], 1)}
### 5.2 Calibration: theo mức dự đoán (E6, làm sau mọi kết quả trên)

Chia theo ngũ phân vị của giá trị **dự đoán**. Mô hình hiệu chuẩn tốt thì phần dư trung bình gần 0 ở mọi nhóm, và độ dốc của ln thực đo theo ln dự đoán gần 1 (dưới 1: dự đoán dàn quá rộng; trên 1: dự đoán bị co về giữa).

{_table(res["calibration_bins"], 1)}
{_table(res["calibration_slope"])}
### 5.3 Theo mùa

{_table(res["by_season"])}
### 5.4 Theo năm

{_table(res["by_year"])}
### 5.5 {LARGEST} ngày sai nhiều nhất

{_table(res["largest"], 1)}
Tự tương quan bậc 1 của phần dư: **{res["autocorrelation"]:.2f}** trên {res["autocorrelation_pairs"]:,} cặp ngày liền nhau được chấm.

![Đánh giá bổ sung](figures/deweathering_eval.png)

Hình, bên phải: mùa đông {year - 1}–{year % 100:02d} ({first:%d/%m/%Y} – {last:%d/%m/%Y}), mùa đông có nhiều ngày được chấm nhất ({days} ngày), chọn chỉ theo số ngày.

## 6. Giới hạn khi đọc

- **Làm sau khi đã thấy kết quả DW.** Lưới tham số nhỏ, chọn sau khi biết điểm của mô hình cố định; chỉ thử một vùng hẹp quanh cấu hình của DW.
- **Nested CV đo cả quy trình "tinh chỉnh rồi học"**, không đo một bộ tham số; tham số được chọn có thể khác giữa các năm.
- **MAE theo µg/m³** dùng exp(ln dự đoán), tức gần trung vị dự đoán; so với giá trị trung bình thì dự đoán này thiên thấp.
- **CI không gồm độ bất định của việc học mô hình** (như DW). Một trạm; QC các năm cũ yếu hơn (data card 5.26).
"""


def run(root: Path) -> None:
    d = dw.load(root)
    fixed, version = fixed_predictions(root, d)
    res = analyse(d, fixed)
    bad = res["choices"].max_abs_diff_vs_dw.dropna()
    if (bad > 1e-6).any():
        raise SystemExit(f"a tuned model with the DW parameters does not reproduce DW: {bad.max():.2e}")
    out = REPORTS_DIR / OUT
    out.mkdir(parents=True, exist_ok=True)
    for name, key in (("scores", "scores"), ("metrics", "metrics"), ("comparisons", "comparisons"),
                      ("tuning_choices", "choices"), ("errors_by_level", "by_level"),
                      ("errors_by_season", "by_season"), ("errors_by_year", "by_year"),
                      ("largest_errors", "largest"), ("calibration_by_prediction", "calibration_bins"),
                      ("calibration_slope", "calibration_slope")):
        df = res[key]
        num = df.select_dtypes("number").columns
        df.assign(**{c: df[c].round(4) for c in num}).to_csv(out / f"{name}.csv", index=False, lineterminator="\n")
    figure(res, d, REPORTS_DIR / "figures")
    (REPORTS_DIR / f"{OUT}.md").write_text(report(res, version), encoding="utf-8", newline="\n")
    for key in ("scores", "metrics", "comparisons", "choices", "by_level", "calibration_bins", "calibration_slope",
                "by_season", "by_year", "largest"):
        print(res[key].round(3).to_string(index=False))
    print(f"lag-1 autocorrelation of M2 residuals: {res['autocorrelation']:.3f} ({res['autocorrelation_pairs']} pairs)")
