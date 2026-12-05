"""MV: weather variables together - correlations, a box-model slope on ventilation, a multiple regression with VIF.

Descriptive, made AFTER every result; no verdict, changes nothing in Q2, not in all_tests.
Method fixed in docs/problem.md 2.1 ("MV") before any number below was computed.

Reads   <data>/processed/{daily, weather_hourly, features_daily}.parquet, reports/weather_groups.csv
Writes  reports/multivariate/{spearman, ventilation, regression, vif, local_share}.csv, reports/multivariate.md

Rules
  V0 days      city days of the main period (Q1 rule Y1; network main, embassy replication), central ERA5 cell
               (Q2 weather_days); ventilation V = daily wind speed x boundary-layer height 9-17 h (m2/s);
               fires = fires_up_day (city-wide), fire outage days left out where fires enter.
  V1 spearman  ln PM2.5, wind, blh, V, rain, wind_steadiness, ln(1 + fires): whole year and per season.
  V2 box       per season OLS ln PM2.5 = a + b ln V; local share at the mean = -b (C = C_bg + Q / V).
               CI: 7-day circular block bootstrap inside each calendar stretch of the season, refitted.
               Reading against GAINS' 1/3 (corrected 2026-12-05, "NB"): CI holds 1/3 and not 0 "matches";
               holds both 0 and 1/3 "undetermined"; wholly above "higher"; below 1/3 and above 0 "lower";
               below 1/3 and holding 0 "lower, not distinguished from 0". The main local share is -b of the
               V3 ventilation model (local_share table); the per-season slopes are secondary.
  V3 regress   ln PM2.5 = season + ln wind + ln blh + rain >= 1 mm + ln(1 + fires) + wind quadrant (base NE);
               second model with ln V instead of ln wind + ln blh. Coefficients (log terms also as % per
               doubling), CI by a 7-day block bootstrap of the whole calendar (refitted), R2, VIF per column;
               VIF > VIF_HIGH is "notable collinearity".

CLI: aqp analysis multivariate
"""
from pathlib import Path

import numpy as np
import pandas as pd

from aqp.analysis import q1_cycles as Q1
from aqp.analysis.q2_weather import weather_days
from aqp.analysis.q1_extras import stretches
from aqp.analysis.stats import REPS, bootstrap_ci
from aqp.config import REPORTS_DIR

LOCAL_SHARE_GAINS = 1 / 3
VIF_HIGH = 5.0
SEASONS = ("winter", "spring", "summer", "autumn")
QUADRANTS = ("NE", "SE", "SW", "NW")
MATCHES, HIGHER, LOWER = "matches 1/3", "higher than 1/3", "lower than 1/3"
UNDETERMINED, LOWER_ZERO = "undetermined (CI holds 0 and 1/3)", "lower than 1/3, not distinguished from 0"
OUT = "multivariate"


def city_days(daily: pd.DataFrame, weather: pd.DataFrame, fires: pd.DataFrame, source: str) -> pd.DataFrame:
    """V0: calendar-indexed table with y = ln PM2.5 and the weather and fire columns."""
    c = Q1.city_daily(daily, source)
    if (c <= 0).any():
        raise SystemExit("city PM2.5 <= 0: the logarithm is undefined")
    d = weather.copy()
    d["y"] = np.log(c.reindex(d.index))
    d["ventilation"] = d.wind_speed * d.blh_day
    f = fires.assign(date=pd.to_datetime(fires.local_date)).drop_duplicates("date").set_index("date")
    up = f.fires_up_day.astype(float).mask(f.fire_missing.astype(bool))
    d["log_fires"] = np.log1p(up.reindex(d.index))
    return d


SPEARMAN_COLS = ["y", "wind_speed", "blh_day", "ventilation", "rain", "wind_steadiness", "log_fires"]


def spearman(d: pd.DataFrame) -> pd.DataFrame:
    """V1, long format: season, a, b, rho, n."""
    rows = []
    for season in ("all", *SEASONS):
        s = d if season == "all" else d[d.season == season]
        r = s[SPEARMAN_COLS].corr(method="spearman")
        n = s[SPEARMAN_COLS].notna()
        for i, a in enumerate(SPEARMAN_COLS):
            for b in SPEARMAN_COLS[i + 1:]:
                rows.append({"season": season, "a": a, "b": b, "rho": r.loc[a, b], "n": int((n[a] & n[b]).sum())})
    return pd.DataFrame(rows)


def _slope(y: np.ndarray, x: np.ndarray) -> float:
    ok = ~np.isnan(y) & ~np.isnan(x)
    if ok.sum() < 3:
        return np.nan
    return float(np.polyfit(x[ok], y[ok], 1)[0])


def box_reading(low: float, high: float, target: float = LOCAL_SHARE_GAINS) -> str:
    if np.isnan(low) or np.isnan(high):
        return "no interval"
    if low <= target <= high:
        return MATCHES if low > 0 else UNDETERMINED
    if low > target:
        return HIGHER
    return LOWER if low > 0 else LOWER_ZERO


def ventilation(d: pd.DataFrame, reps: int = REPS) -> pd.DataFrame:
    """V2."""
    rows = []
    x_all = np.log(d.ventilation)
    for season in SEASONS:
        idx = d.index[d.season == season]
        parts = [(d.y.loc[p].to_numpy(), x_all.loc[p].to_numpy()) for p in stretches(idx)]
        y, x = d.y.loc[idx].to_numpy(), x_all.loc[idx].to_numpy()
        n = len(parts)
        stat = lambda *arr: -_slope(np.concatenate(arr[0::2]), np.concatenate(arr[1::2]))  # noqa: E731
        est = -_slope(y, x)
        lo, hi = bootstrap_ci(stat, parts, reps=reps)
        ok = ~np.isnan(y) & ~np.isnan(x)
        r2 = float(np.corrcoef(x[ok], y[ok])[0, 1] ** 2) if ok.sum() > 2 else np.nan
        rows.append({"season": season, "days": int(ok.sum()), "stretches": n, "local_share": est, "ci_low": lo,
                     "ci_high": hi, "r2": r2, "reading": box_reading(lo, hi)})
    return pd.DataFrame(rows)


def design(d: pd.DataFrame, pooled_ventilation: bool = False, blh: tuple = ("blh_day",),
           vent: str = "ventilation") -> tuple:
    """V3 -> (X without intercept as a DataFrame, y), complete days only. blh, vent: columns (NB adds others)."""
    X = pd.DataFrame(index=d.index)
    for s in SEASONS[1:]:
        X[f"season_{s}"] = (d.season == s).astype(float)
    if pooled_ventilation:
        X["log_ventilation"] = np.log(d[vent])
    else:
        X["log_wind"] = np.log(d.wind_speed)
        for b in blh:
            X["log_blh" if b == "blh_day" else f"log_{b}"] = np.log(d[b])
    X["rain_1mm"] = d.rain_1mm.astype(float)
    X["log_fires"] = d.log_fires
    for q in QUADRANTS[1:]:
        X[f"wind_{q}"] = (d.wd_q4.astype(str) == q).astype(float)
    ok = X.notna().all(axis=1) & d.y.notna()
    return X[ok], d.y[ok]


def _fit(X: np.ndarray, y: np.ndarray) -> np.ndarray:
    A = np.column_stack([np.ones(len(X)), X])
    return np.linalg.lstsq(A, y, rcond=None)[0]


def vif(X: pd.DataFrame) -> pd.Series:
    out = {}
    for c in X.columns:
        others = X.drop(columns=c).to_numpy()
        beta = _fit(others, X[c].to_numpy())
        pred = np.column_stack([np.ones(len(X)), others]) @ beta
        ss_res = ((X[c] - pred) ** 2).sum()
        ss_tot = ((X[c] - X[c].mean()) ** 2).sum()
        out[c] = np.inf if ss_res == 0 else float(ss_tot / ss_res)
    return pd.Series(out)


def regression(d: pd.DataFrame, pooled_ventilation: bool = False, reps: int = REPS, blh: tuple = ("blh_day",),
               vent: str = "ventilation", model: str | None = None) -> tuple:
    """V3 -> (coefficient table, VIF table)."""
    X, y = design(d, pooled_ventilation, blh, vent)
    model = model or ("ventilation" if pooled_ventilation else "wind_and_blh")
    cols = list(X.columns)
    beta = _fit(X.to_numpy(), y.to_numpy())
    pred = np.column_stack([np.ones(len(X)), X.to_numpy()]) @ beta
    r2 = 1 - ((y - pred) ** 2).sum() / ((y - y.mean()) ** 2).sum()
    # bootstrap on the calendar: days without a complete row keep their place as NaN
    full = X.reindex(d.index)
    arrays = [full[c].to_numpy() for c in cols] + [y.reindex(d.index).to_numpy()]

    def one(k):
        def stat(*a):
            m = np.column_stack(a)
            m = m[~np.isnan(m).any(axis=1)]
            return _fit(m[:, :-1], m[:, -1])[k + 1]
        return stat

    rows = []
    for k, c in enumerate(cols):
        lo, hi = bootstrap_ci(one(k), [tuple(arrays)], reps=reps)
        log_term = c.startswith("log_")
        per = (lambda b: 100 * (2 ** b - 1)) if log_term else (lambda b: 100 * np.expm1(b))
        rows.append({"model": model, "term": c,
                     "coef": beta[k + 1], "ci_low": lo, "ci_high": hi,
                     "pct": per(beta[k + 1]), "pct_ci_low": per(lo), "pct_ci_high": per(hi),
                     "pct_meaning": "per doubling" if log_term else "vs base", "r2": r2, "days": len(y)})
    v = vif(X).rename("vif").rename_axis("term").reset_index()
    v["model"] = rows[0]["model"]
    v["notable"] = v.vif > VIF_HIGH
    return pd.DataFrame(rows), v


def local_share(reg: pd.DataFrame) -> pd.DataFrame:
    """Main local share: -b of log_ventilation in the V3 ventilation models, with the corrected reading."""
    r = reg[reg.term == "log_ventilation"]
    out = pd.DataFrame({"source": r.source, "model": r.model, "local_share": -r.coef, "ci_low": -r.ci_high,
                        "ci_high": -r.ci_low, "r2": r.r2, "days": r.days})
    out["reading"] = [box_reading(lo, hi) for lo, hi in zip(out.ci_low, out.ci_high)]
    return out.reset_index(drop=True)


def analyse(daily: pd.DataFrame, weather: pd.DataFrame, fires: pd.DataFrame, reps: int = REPS) -> dict:
    out = {"spearman": [], "ventilation": [], "regression": [], "vif": []}
    for source in Q1.MIN_STATIONS:
        d = city_days(daily, weather, fires, source)
        out["spearman"].append(spearman(d).assign(source=source))
        out["ventilation"].append(ventilation(d, reps).assign(source=source))
        for pooled in (False, True):
            r, v = regression(d, pooled, reps)
            out["regression"].append(r.assign(source=source))
            out["vif"].append(v.assign(source=source))
    res = {k: pd.concat(v, ignore_index=True) for k, v in out.items()}
    res["local_share"] = local_share(res["regression"])
    return res


# ---- report --------------------------------------------------------------------------------------------
def _table(df: pd.DataFrame) -> str:
    def cell(v):
        return "—" if pd.isna(v) else f"{v:.2f}" if isinstance(v, float) else str(v)
    rows = [" | ".join(map(str, df.columns)), " | ".join("---" for _ in df.columns)]
    rows += [" | ".join(cell(v) for v in r) for r in df.itertuples(index=False)]
    return "\n".join(f"| {r} |" for r in rows)


def report(res: dict) -> str:
    sp = res["spearman"]
    net = sp[sp.source == "hanoi_network"]
    wide = net.assign(pair=net.a + " ~ " + net.b).pivot(index="pair", columns="season", values="rho")
    wide = wide[["all", *SEASONS]].reset_index()
    reg = res["regression"][["source", "model", "term", "pct", "pct_ci_low", "pct_ci_high", "pct_meaning", "r2",
                             "days"]]
    return f"""# MV: các biến thời tiết cùng lúc

> File **sinh tự động** bởi `src/aqp/analysis/multivariate.py`; đừng sửa tay. Cách tính chốt trong `docs/problem.md` mục 2.1 ("MV") trước khi tính. **Mô tả**, làm sau mọi kết quả; không có phán quyết, không đổi Q2, không vào `all_tests`.

Một ngày của thành phố, giai đoạn chính; thời tiết của ô ERA5 trung tâm. `y` = ln PM2.5; `ventilation` = gió × lớp biên 9–17 giờ (m²/s); `log_fires` = ln(1 + điểm cháy đầu gió). PM2.5 theo hướng gió: xem pollution rose của Q2 (`reports/q2_weather.md` mục 5).

## 1. Tương quan Spearman (mạng Hà Nội)

{_table(wide)}

Đủ mọi cặp và Đại sứ quán: `reports/multivariate/spearman.csv`.

## 2. Phần tại chỗ theo mô hình hộp

Theo mô hình hộp C = C_nền + Q/V, −β trong ln PM2.5 = α + β·ln(thông gió) là phần do nguồn tại chỗ trong nồng độ, tại mức trung bình. So với "khoảng 1/3 là nguồn tại chỗ" (GAINS, dẫn trong báo cáo). Quy tắc đọc (sửa 2026-12-05, sửa một lỗi logic sau khi đã thấy kết quả; `docs/problem.md` "NB"): CI chứa 1/3 và không chứa 0 → "{MATCHES}"; chứa cả 0 và 1/3 → "{UNDETERMINED}"; hẳn trên 1/3 → "{HIGHER}"; dưới 1/3 và trên 0 → "{LOWER}"; dưới 1/3 và chứa 0 → "{LOWER_ZERO}".

**Số chính:** −β của hồi quy nhiều biến có thông gió (mục 3, giữ mùa, mưa, cháy và hướng gió cố định).

{_table(res["local_share"])}

**Phụ:** độ dốc một biến trong từng mùa. Mưa đi cùng lớp biên thấp và làm sạch không khí, nên độ dốc một biến bị kéo về 0.

{_table(res["ventilation"])}

**Cách đọc thận trọng:** khi thông gió kém trên cả vùng, phần lan truyền từ nơi khác và phần hạt thứ cấp cũng tăng. Vì vậy −β gộp cả những phần đó, có thể lớn hơn phần tại chỗ thật. Đây là một gần đúng thô, không phải phép phân bổ nguồn.

## 3. Hồi quy nhiều biến

`pct`: với biến log, % thay đổi của PM2.5 khi biến đó tăng gấp đôi, giữ các biến khác cố định; với biến giả, % so với nhóm gốc (mùa đông, gió hướng NE, ngày không mưa). CI 95 % bằng block bootstrap 7 ngày, khớp lại mỗi lần. Đây là quan hệ **gắn với**, không phải nhân quả.

{_table(reg)}

## 4. VIF

VIF > {VIF_HIGH:g} được ghi là đa cộng tuyến đáng kể.

{_table(res["vif"])}

## 5. Giới hạn khi đọc

- Thời tiết lấy từ **một ô ERA5** cho cả thành phố; lớp biên là số của mô hình tái phân tích.
- **Các ngày liền nhau không độc lập**; CI bằng block bootstrap đã tính phần này một phần.
- **Mô hình hộp** giả định mức nền và nguồn thải không đổi trong mùa.
- Một năm dữ liệu; hệ số theo mùa dựa trên 46–102 ngày.
"""


def run(root: Path) -> None:
    p = root / "processed"
    daily = pd.read_parquet(p / "daily.parquet")
    weather = weather_days(pd.read_parquet(p / "weather_hourly.parquet"), pd.read_csv(REPORTS_DIR / "weather_groups.csv"))
    fires = pd.read_parquet(p / "features_daily.parquet", columns=["local_date", "fires_up_day", "fire_missing"])
    res = analyse(daily, weather, fires)
    out = REPORTS_DIR / OUT
    out.mkdir(parents=True, exist_ok=True)
    for name, df in res.items():
        df = df.round({c: 4 for c in df.select_dtypes("number").columns})
        df.to_csv(out / f"{name}.csv", index=False, lineterminator="\n")
    (REPORTS_DIR / f"{OUT}.md").write_text(report(res), encoding="utf-8", newline="\n")
    print(res["ventilation"].round(3).to_string(index=False))
    print(res["regression"][["source", "model", "term", "pct", "pct_ci_low", "pct_ci_high", "r2"]].round(2)
          .to_string(index=False))
    print(res["vif"].round(2).to_string(index=False))
