"""Deweathering (lean): how well do weather, season and fires predict daily PM2.5 at the US embassy, and do
accumulation (weather of the previous days) and night-time inversion proxies add anything?

Method fixed in docs/problem.md 2.1 ("DW") before any model was fitted. The machine-learning part of the project.

Reads   <data>/extension/processed/{weather_hourly, daily, features_daily}.parquet   embassy, 2016 .. 2022-10
        <data>/processed/{weather_hourly, daily, features_daily}.parquet             embassy, study window
        <data>/external/events.csv
Writes  reports/deweathering/{scores, blocks, by_season, importance, tet_residuals}.csv, reports/deweathering.md
        data/processed/deweathered.parquet          out-of-sample predictions and residuals, model_version
        models/deweathering/<date>/{model.joblib, params.json, scores.csv}   the M2 model fitted on every year

Rules
  W1 days       embassy days with a valid daily value (qc != invalid, >= 18 hours), FIRST .. LAST. Special days
                (lunar new year -4 .. +4, the 7 days before, 1 January, every events.csv period, make-up days)
                are neither learned from nor scored.
  W2 features   daily weather of the station's ERA5 cell, local days of 24 hours (else NaN): M1 = FEATURES_M1;
                M2 = M1 + LAG_FEATURES + INVERSION_FEATURES. No event, weekday or past PM2.5 feature.
  W3 models     M0 = mean ln PM2.5 per calendar month of the training years. M1, M2 = gradient boosting with
                the fixed GBM parameters (not tuned). Ridge on the M2 features (median-imputed, standardised).
  W4 CV         leave one calendar year out: a year is predicted by a model fitted on the other years.
  W5 scores     R2_cv = 1 - SSE(model) / SSE(M0) over the scored days; CI by a 7-day circular block bootstrap of
                calendar days on the squared errors (no refitting).
  W6 verdicts   verdicts.py: D1 on the CI of R2_cv(M1), D2 on the CI of R2_cv(M2) - R2_cv(M1); supported if
                above 0 (the registered rule), contradicted if below 0, else not supported.
  W7 explore    residual = ln observed - ln predicted (M2, the model that did not see the year) on the Tet days
                of TET_YEARS (lunar new year day left out), against every 9-day run of scored days from
                1 October to 30 April of the same season. No verdict.

CLI: aqp analysis deweathering
"""
import json
import subprocess
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from aqp.analysis import q4_holidays, q4m_tet_years
from aqp.analysis import verdicts as V
from aqp.analysis.stats import REPS, SEED, bootstrap_ci
from aqp.config import PROJECT_ROOT, REPORTS_DIR, TZ
from aqp.ingest.history import EMBASSY_IDS, extension_root
from aqp.integrate.features_daily import season_of

STATION = EMBASSY_IDS[0]
FIRST, LAST = pd.Timestamp("2016-01-01"), pd.Timestamp("2025-04-09")
FEATURES_M1 = ("wind_speed", "wind_u", "wind_v", "rain", "blh_day", "temperature", "humidity", "pressure",
               "log_fires", "doy_sin", "doy_cos", "year_frac")
LAG_BASE = ("wind_speed", "rain", "blh_day")
LAG_FEATURES = tuple(f"{v}_lag{k}" for k in (1, 2, 3) for v in LAG_BASE) + ("days_since_rain",)
INVERSION_FEATURES = ("blh_night", "temperature_range")
FEATURES_M2 = FEATURES_M1 + LAG_FEATURES + INVERSION_FEATURES
GBM = {"max_iter": 300, "learning_rate": 0.05, "max_leaf_nodes": 15, "min_samples_leaf": 20, "l2_regularization": 1.0,
       "random_state": SEED}
RIDGE_ALPHA = 1.0
RAIN_MM, MAX_DRY = 1.0, 14
NIGHT_HOURS, DAY_HOURS = range(0, 7), range(9, 18)
TET_YEARS = q4m_tet_years.REGISTERED_PRIMARY
MODEL_SETS = {"M1": FEATURES_M1, "M2": FEATURES_M2,
              "M2_without_accumulation": tuple(f for f in FEATURES_M2 if f not in LAG_FEATURES),
              "M2_without_inversion_proxies": tuple(f for f in FEATURES_M2 if f not in INVERSION_FEATURES)}


# ---- features ------------------------------------------------------------------------------------------
def daily_weather(hourly: pd.DataFrame) -> pd.DataFrame:
    """W2: one row per local date of the calendar FIRST-ish .. end; NaN for a day without 24 hours."""
    local = hourly.utc.dt.tz_convert(TZ).dt.tz_localize(None)
    rad = np.deg2rad(hourly.wind_direction_10m)
    h = pd.DataFrame({"date": local.dt.normalize(), "hour": local.dt.hour, "ws": hourly.wind_speed_10m,
                      "u": -hourly.wind_speed_10m * np.sin(rad), "v": -hourly.wind_speed_10m * np.cos(rad),
                      "rain": hourly.precipitation, "blh": hourly.boundary_layer_height,
                      "t": hourly.temperature_2m, "rh": hourly.relative_humidity_2m, "p": hourly.surface_pressure})
    h["blh_d"] = h.blh.where(h.hour.isin(DAY_HOURS))
    h["blh_n"] = h.blh.where(h.hour.isin(NIGHT_HOURS))
    g = h.groupby("date")
    d = pd.DataFrame({"hours": g.size(), "wind_speed": g.ws.mean(), "wind_u": g.u.mean(), "wind_v": g.v.mean(),
                      "rain": g.rain.sum(min_count=24).round(1), "blh_day": g.blh_d.mean(),
                      "blh_night": g.blh_n.mean(), "temperature": g.t.mean(),
                      "temperature_range": g.t.max() - g.t.min(), "humidity": g.rh.mean(), "pressure": g.p.mean()})
    d.loc[d.hours != 24, d.columns != "hours"] = np.nan
    calendar = pd.date_range(d.index.min(), d.index.max())
    return d.drop(columns="hours").reindex(calendar)


def days_since_rain(rain: pd.Series, threshold: float = RAIN_MM, cap: int = MAX_DRY) -> pd.Series:
    """Days since the last day with rain >= threshold (0 on such a day), capped; NaN rain counts as dry."""
    out, n = [], cap
    for r in rain.to_numpy():
        n = 0 if (not np.isnan(r) and r >= threshold) else min(n + 1, cap)
        out.append(n)
    return pd.Series(out, index=rain.index, dtype=float)


def add_features(w: pd.DataFrame) -> pd.DataFrame:
    """W2: lags on the calendar (a missing day gives NaN, never the day before it), dry spell, calendar terms."""
    d = w.copy()
    for k in (1, 2, 3):
        for v in LAG_BASE:
            d[f"{v}_lag{k}"] = w[v].shift(k)
    d["days_since_rain"] = days_since_rain(w.rain)
    doy = d.index.day_of_year.to_numpy()
    d["doy_sin"], d["doy_cos"] = np.sin(2 * np.pi * doy / 365.25), np.cos(2 * np.pi * doy / 365.25)
    d["year_frac"] = d.index.year + (doy - 1) / 365.25
    return d


# ---- data ----------------------------------------------------------------------------------------------
def special_days(events: pd.DataFrame) -> set:
    """W1: Tet periods of every year, the week before, 1 January, every events.csv period and make-up day."""
    return q4m_tet_years.special_days() | q4_holidays.special_days(events)


def load(root: Path) -> pd.DataFrame:
    """Calendar-indexed table FIRST .. LAST: features, y = ln PM2.5 (NaN if not valid), special, month."""
    ext = extension_root(root) / "processed"
    main = root / "processed"
    w = pd.concat([pd.read_parquet(ext / "weather_hourly.parquet"),
                   pd.read_parquet(main / "weather_hourly.parquet", filters=[("location_id", "==", STATION)])],
                  ignore_index=True)
    w = w[w.location_id == STATION].drop_duplicates("utc").sort_values("utc")
    feats = add_features(daily_weather(w)).reindex(pd.date_range(FIRST, LAST))

    def pm(path, source=None):
        d = pd.read_parquet(path)
        d = d[(d.parameter.astype(str) == "pm25") & (d.location_id == STATION)]
        return d.set_index("date").value

    value = pd.concat([pm(ext / "daily.parquet"), pm(main / "daily.parquet")])
    if value.index.duplicated().any():
        raise SystemExit("a day has two PM2.5 values (history and study window overlap)")
    fires = pd.concat([pd.read_parquet(p, columns=["location_id", "local_date", "fires_up_day", "fire_missing"])
                       for p in (ext / "features_daily.parquet", main / "features_daily.parquet")])
    fires = fires[fires.location_id == STATION].set_index(pd.to_datetime(fires.local_date[fires.location_id == STATION]))
    up = fires.fires_up_day.astype(float).mask(fires.fire_missing.astype(bool))
    feats["log_fires"] = np.log1p(up.reindex(feats.index))
    value = value.reindex(feats.index)
    if (value <= 0).any():
        raise SystemExit("PM2.5 <= 0: the logarithm is undefined")
    feats["y"] = np.log(value)
    events = pd.read_csv(root / "external" / "events.csv", parse_dates=["date_start", "date_end"])
    feats["special"] = feats.index.isin(special_days(events))
    feats["month"] = feats.index.month
    return feats


# ---- models ------------------------------------------------------------------------------------------
def gbm():
    from sklearn.ensemble import HistGradientBoostingRegressor
    return HistGradientBoostingRegressor(**GBM)


def ridge():
    from sklearn.impute import SimpleImputer
    from sklearn.linear_model import Ridge
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    return make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), Ridge(alpha=RIDGE_ALPHA))


def scored(d: pd.DataFrame) -> pd.Series:
    """W1: days that are learned from and scored."""
    return d.y.notna() & ~d.special


def cross_validate(d: pd.DataFrame, sets: dict = MODEL_SETS) -> tuple:
    """W3 + W4 -> (calendar-indexed out-of-sample predictions per model, the fitted models per year)."""
    pred = pd.DataFrame(index=d.index, columns=["M0", *sets, "ridge"], dtype=float)
    fitted = {}
    use = scored(d)
    for year in sorted(d.index.year.unique()):
        test = d.index.year == year
        train = use & ~test
        if train.sum() == 0 or not test.any():
            continue
        month_mean = d.y[train].groupby(d.month[train]).mean()
        pred.loc[test, "M0"] = d.month[test].map(month_mean).to_numpy()
        for name, cols in sets.items():
            model = gbm().fit(d.loc[train, list(cols)], d.y[train])
            pred.loc[test, name] = model.predict(d.loc[test, list(cols)])
            fitted[(year, name)] = model
        r = ridge().fit(d.loc[train, list(FEATURES_M2)], d.y[train])
        pred.loc[test, "ridge"] = r.predict(d.loc[test, list(FEATURES_M2)])
    return pred, fitted


def squared_errors(d: pd.DataFrame, pred: pd.DataFrame) -> pd.DataFrame:
    """Calendar-indexed squared errors on the scored days; NaN elsewhere."""
    se = pred.sub(d.y, axis=0) ** 2
    return se.where(scored(d), np.nan)


def r2(se_model: np.ndarray, se_base: np.ndarray) -> float:
    both = ~np.isnan(se_model) & ~np.isnan(se_base)
    return 1 - se_model[both].sum() / se_base[both].sum()


def scores(se: pd.DataFrame, reps: int = REPS) -> pd.DataFrame:
    """W5 + W6."""
    base = se.M0.to_numpy()
    rows = []
    for name in [c for c in se.columns if c != "M0"]:
        m = se[name].to_numpy()
        lo, hi = bootstrap_ci(r2, [(m, base)], reps=reps)
        rows.append({"model": name, "r2_cv": r2(m, base), "ci_low": lo, "ci_high": hi,
                     "days": int((~np.isnan(m) & ~np.isnan(base)).sum())})
    out = pd.DataFrame(rows)
    one, two = se.M1.to_numpy(), se.M2.to_numpy()
    delta = lambda a, b, c: r2(b, c) - r2(a, c)  # noqa: E731
    lo, hi = bootstrap_ci(delta, [(one, two, base)], reps=reps)
    d1 = out.set_index("model").loc["M1"]
    tests = pd.DataFrame([
        {"test": "D1_weather_beats_month_means", "estimate": d1.r2_cv, "ci_low": d1.ci_low, "ci_high": d1.ci_high,
         "verdict": V.from_interval(d1.r2_cv, d1.ci_low, d1.ci_high)},
        {"test": "D2_accumulation_and_inversion_help", "estimate": delta(one, two, base), "ci_low": lo, "ci_high": hi,
         "verdict": V.from_interval(delta(one, two, base), lo, hi)}])
    return out, tests


def blocks(se: pd.DataFrame) -> pd.DataFrame:
    """Descriptive: R2_cv lost when one block is taken out of M2."""
    base, full = se.M0.to_numpy(), r2(se.M2.to_numpy(), se.M0.to_numpy())
    return pd.DataFrame([{"without": name.replace("M2_without_", ""), "r2_cv": r2(se[name].to_numpy(), base),
                          "lost": full - r2(se[name].to_numpy(), base)}
                         for name in ("M2_without_accumulation", "M2_without_inversion_proxies")])


def by_season(se: pd.DataFrame) -> pd.DataFrame:
    season = season_of(pd.Series(se.index)).to_numpy()
    rows = []
    for s in ("winter", "spring", "summer", "autumn"):
        part = se[season == s]
        rows.append({"season": s, "days": int(part.M0.notna().sum()),
                     **{f"r2_{m}": r2(part[m].to_numpy(), part.M0.to_numpy()) for m in ("M1", "M2", "ridge")}})
    return pd.DataFrame(rows)


def importance(d: pd.DataFrame, fitted: dict, repeats: int = 5) -> pd.DataFrame:
    """Descriptive: permutation importance of M2 on each held-out year, summed over years (MSE increase)."""
    from sklearn.inspection import permutation_importance
    use = scored(d)
    total = pd.Series(0.0, index=list(FEATURES_M2))
    for (year, name), model in fitted.items():
        if name != "M2":
            continue
        test = use & (d.index.year == year)
        if test.sum() < 30:
            continue
        r = permutation_importance(model, d.loc[test, list(FEATURES_M2)], d.y[test], n_repeats=repeats,
                                   random_state=SEED, scoring="neg_mean_squared_error")
        total += pd.Series(r.importances_mean, index=list(FEATURES_M2)) * test.sum()
    out = (total / use.sum()).sort_values(ascending=False)
    return out.rename_axis("feature").reset_index(name="mse_increase")


# ---- exploratory Tet residuals ----------------------------------------------------------------------------
def tet_residuals(d: pd.DataFrame, pred: pd.DataFrame, years=TET_YEARS, draws: int = 10_000) -> pd.DataFrame:
    """W7. Residuals of M2 (out of sample). Reference: mean residual of every 9-day run of scored days."""
    res = d.y - pred.M2
    use = scored(d)
    rows, refs, estimates = [], [], []
    for year in years:
        start, end, day = q4m_tet_years.tet_period(year)
        tet = res[(res.index >= start) & (res.index <= end) & (res.index != day) & d.y.notna()]
        first, last = q4m_tet_years.placebo_range(year)
        windows = []
        for s in pd.date_range(first, last - pd.Timedelta(days=8)):
            sel = res[s:s + pd.Timedelta(days=8)]
            ok = use[s:s + pd.Timedelta(days=8)]
            if ok.all() and sel.notna().sum() >= max(len(tet), 1):
                windows.append(sel.mean())
        windows = np.array(windows)
        est = tet.mean()
        rows.append({"year": str(year), "tet_days": len(tet), "residual_pct": q4_holidays.pct(est),
                     "reference_windows": len(windows),
                     "share_of_windows_lower": float((windows < est).mean()) if len(windows) else np.nan})
        refs.append(windows)
        estimates.append(est)
    rng = np.random.default_rng(SEED)
    pooled = np.mean([rng.choice(w, draws) for w in refs], axis=0)
    est = float(np.mean(estimates))
    rows.append({"year": "mean", "tet_days": sum(r["tet_days"] for r in rows), "residual_pct": q4_holidays.pct(est),
                 "reference_windows": draws, "share_of_windows_lower": float((pooled < est).mean())})
    return pd.DataFrame(rows)


# ---- report and run ------------------------------------------------------------------------------------
def _table(df: pd.DataFrame) -> str:
    def cell(v):
        return "—" if pd.isna(v) else f"{v:.3f}" if isinstance(v, float) else str(v)
    rows = [" | ".join(df.columns), " | ".join("---" for _ in df.columns)]
    rows += [" | ".join(cell(v) for v in r) for r in df.itertuples(index=False)]
    return "\n".join(f"| {r} |" for r in rows)


def report(res: dict) -> str:
    return f"""# Deweathering bản gọn: thời tiết dự đoán PM2.5 ở trạm Đại sứ quán tốt đến đâu

> File **sinh tự động** bởi `src/aqp/analysis/deweathering.py` (`aqp analysis deweathering`); đừng sửa tay. Cách tính chốt trong `docs/problem.md` mục 2.1 ("DW") trước khi khớp mô hình nào.

Một trạm (Đại sứ quán), ngày hợp lệ {FIRST:%Y-%m-%d} – {LAST:%Y-%m-%d}, bỏ ngày đặc biệt. Biến cần đoán: ln PM2.5 ngày. Mỗi năm được dự đoán bởi mô hình **không học năm đó**. `r2_cv` so với mốc M0 = trung bình theo tháng trong năm. CI 95 %: block bootstrap 7 ngày, {REPS:,} lần, trên sai số đã có (không học lại).

## 1. Kiểm định đã đăng ký

{V.LEGEND}
{_table(res["tests"])}

## 2. Các mô hình

M1: thời tiết cùng ngày, mùa, xu hướng năm, điểm cháy. M2: M1 + thời tiết 1–3 ngày trước, số ngày từ trận mưa gần nhất, lớp biên 0–6 giờ, biên độ nhiệt. Ridge: tuyến tính trên biến M2.

{_table(res["scores"])}

## 3. Bỏ từng nhóm khỏi M2 (mô tả)

{_table(res["blocks"])}

## 4. Theo mùa (mô tả)

{_table(res["by_season"])}

## 5. Permutation importance của M2 (mô tả)

Mức tăng sai số bình phương trung bình khi xáo trộn một biến trên năm để riêng. **Không** phải nhân quả; các biến tương quan với nhau chia nhau phần quan trọng.

{_table(res["importance"])}

## 6. Thăm dò, làm sau Q4 và Q4M: phần dư ngày Tết (không có phán quyết)

`residual_pct` = PM2.5 thực đo so với dự đoán của M2 (%), trung bình các ngày Tết (bỏ mùng 1). `share_of_windows_lower` = tỷ lệ đợt 9 ngày thường (1/10 – 30/4 cùng mùa) có phần dư thấp hơn. Dòng `mean` so trung bình 5 năm với trung bình của một đợt thường rút ngẫu nhiên mỗi năm.

{_table(res["tet_residuals"])}

## 7. Giới hạn khi đọc

- **Một trạm**, QC các năm cũ yếu hơn (data card 5.26).
- **Phần dư không phải "phần do con người".** Nó gồm nguồn thải, vận chuyển từ xa, biến thời tiết chưa có, sai số đo và lỗi mô hình.
- **Biến nghịch nhiệt chỉ là gần đúng** (lớp biên ban đêm, biên độ nhiệt); không có nhiệt độ theo độ cao.
- **Permutation importance** phụ thuộc mô hình và các biến tương quan; không đọc như tác động.
- **CI không gồm độ bất định của việc học mô hình.** Tham số không tinh chỉnh, nên mô hình có thể chưa tốt nhất có thể.
"""


def save_model(d: pd.DataFrame, score_table: pd.DataFrame) -> str:
    """Fit M2 on every scored day and store it with its parameters, scores and the commit (docs/problem.md 2.4)."""
    import joblib
    use = scored(d)
    model = gbm().fit(d.loc[use, list(FEATURES_M2)], d.y[use])
    version = f"deweathering-m2-{date.today():%Y-%m-%d}"
    folder = PROJECT_ROOT / "models" / "deweathering" / f"{date.today():%Y-%m-%d}"
    folder.mkdir(parents=True, exist_ok=True)
    joblib.dump(model, folder / "model.joblib")
    try:
        commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=PROJECT_ROOT, capture_output=True, text=True).stdout.strip()
        dirty = bool(subprocess.run(["git", "status", "--porcelain"], cwd=PROJECT_ROOT, capture_output=True,
                                    text=True).stdout.strip())
    except OSError:
        commit, dirty = "", True
    params = {"version": version, "features": list(FEATURES_M2), "gbm": GBM, "train_days": int(use.sum()),
              "first": f"{FIRST:%Y-%m-%d}", "last": f"{LAST:%Y-%m-%d}", "commit": commit,
              "uncommitted_changes": dirty}
    (folder / "params.json").write_text(json.dumps(params, indent=2), encoding="utf-8", newline="\n")
    score_table.to_csv(folder / "scores.csv", index=False, lineterminator="\n")
    return version


def analyse(d: pd.DataFrame, reps: int = REPS) -> dict:
    pred, fitted = cross_validate(d)
    se = squared_errors(d, pred)
    score_table, tests = scores(se, reps)
    return {"pred": pred, "fitted": fitted, "scores": score_table, "tests": tests, "blocks": blocks(se),
            "by_season": by_season(se), "importance": importance(d, fitted), "tet_residuals": tet_residuals(d, pred)}


def run(root: Path) -> None:
    d = load(root)
    res = analyse(d)
    out = REPORTS_DIR / "deweathering"
    out.mkdir(parents=True, exist_ok=True)
    for name in ("scores", "tests", "blocks", "by_season", "importance", "tet_residuals"):
        df = res[name]
        num = df.select_dtypes("number").columns
        df.assign(**{c: df[c].round(4) for c in num}).to_csv(out / f"{name}.csv", index=False, lineterminator="\n")
    version = save_model(d, res["scores"])
    pred = res["pred"]
    table = pd.DataFrame({"location_id": STATION, "date": d.index, "y": d.y, "special": d.special,
                          **{f"pred_{c}": pred[c] for c in pred.columns}, "residual_M2": d.y - pred.M2,
                          "model_version": version})
    table.to_parquet(root / "processed" / "deweathered.parquet", index=False)
    (REPORTS_DIR / "deweathering.md").write_text(report(res), encoding="utf-8", newline="\n")
    print(res["tests"].round(3).to_string(index=False))
    print(res["scores"].round(3).to_string(index=False))
    print(res["blocks"].round(3).to_string(index=False))
    print(res["by_season"].round(3).to_string(index=False))
    print(res["importance"].head(10).round(4).to_string(index=False))
    print(res["tet_residuals"].round(3).to_string(index=False))
