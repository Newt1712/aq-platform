"""MB: Q6 exceedance shares when the missing days are taken into account.

A sensitivity made AFTER every result; it changes no verdict of Q6 and adds no row to all_tests.
Method fixed in docs/problem.md 2.1 ("MB") before any share below was computed.

Reads   <data>/processed/{daily, weather_hourly}.parquet, reports/weather_groups.csv, <data>/external/thresholds.csv
Writes  reports/missing_bounds/{shares, months}.csv, reports/missing_bounds.md

Rules
  B0 days     city days of the main period (Q1 rule Y1), per source; the AQG and 50 ug/m3 levels of Q6.
  B1 calendar share per month over its valid days; a year or season = mean of its months weighted by calendar days.
              A month with fewer than MIN_MONTH_DAYS valid days takes its season's share.
  B2 weather  per season, cells wind_m2 x blh_m2 (every calendar day has weather); share = sum of cell shares
              weighted by the cell's calendar days. A cell with fewer than MIN_CELL_DAYS valid days takes the
              season's share. Year = seasons weighted by calendar days. Assumes MAR given season and weather cell.
  B3 bounds   lower = days above / calendar days; upper = (days above + missing days) / calendar days.
  CI          B1, B2: 7-day block bootstrap inside every calendar stretch of each season; weights stay fixed.
  reading     lower bound of the year share at AQG >= 50 % -> "majority above AQG does not depend on the missing
              days"; else the bounds are reported.

CLI: aqp analysis missing-bounds
"""
from pathlib import Path

import numpy as np
import pandas as pd

from aqp.analysis import q1_cycles as Q1
from aqp.analysis import q6_exceedance as Q6
from aqp.analysis.q1_extras import stretches
from aqp.analysis.q2_weather import weather_days
from aqp.analysis.stats import REPS, bootstrap_ci
from aqp.config import REPORTS_DIR

MIN_MONTH_DAYS, MIN_CELL_DAYS = 5, 3
MAX_EMPTY = 0.01
SEASONS = ("winter", "spring", "summer", "autumn")
ROBUST, OPEN = "majority above AQG does not depend on the missing days", "depends on the missing days"
OUT = "missing_bounds"


def codes(weather: pd.DataFrame) -> pd.DataFrame:
    """Integer codes per calendar day: season, month (yyyymm) and weather cell (season x wind x blh)."""
    w = weather.copy()
    w["season_code"] = w.season.map({s: i for i, s in enumerate(SEASONS)}).astype(int)
    w["month_code"] = (w.index.year * 100 + w.index.month).astype(int)
    w["cell_code"] = (w.season_code * 10 + (w.wind_m2.astype(int) - 1) * 2 + (w.blh_m2.astype(int) - 1)).astype(int)
    return w


def _share(e: np.ndarray) -> float:
    e = e[~np.isnan(e)]
    return float(e.mean()) if len(e) else np.nan


def weighted(e: np.ndarray, group: np.ndarray, season: np.ndarray, weights: dict, minimum: int) -> float:
    """B1 / B2: groups weighted by fixed calendar-day weights; a thin group takes its season's share."""
    season_share = {s: _share(e[season == s]) for s in np.unique(season)}
    total, wsum = 0.0, 0.0
    for g, (w, s) in weights.items():
        sel = e[group == g]
        n = int((~np.isnan(sel)).sum())
        share = _share(sel) if n >= minimum else season_share.get(s, np.nan)
        if np.isnan(share):
            return np.nan
        total += w * share
        wsum += w
    return total / wsum


def _weights(w: pd.DataFrame, column: str, seasons: tuple) -> dict:
    sub = w[w.season.isin(seasons)]
    g = sub.groupby(column).season_code.agg(["size", "first"])
    return {int(k): (int(r["size"]), int(r["first"])) for k, r in g.iterrows()}


def estimate(city: pd.Series, w: pd.DataFrame, level: float, seasons: tuple, reps: int = REPS) -> dict:
    """B1, B2, B3 and the plain Q6 share for one level over the given seasons."""
    sub = w[w.season.isin(seasons)]
    v = city.reindex(sub.index)
    e = np.where(v.isna(), np.nan, (v > level).astype(float))
    above, valid, cal = int(np.nansum(e)), int((~np.isnan(e)).sum()), len(sub)
    row = {"level": level, "scope": seasons[0] if len(seasons) == 1 else "year", "calendar_days": cal,
           "valid_days": valid, "missing_days": cal - valid, "share_q6": 100 * above / valid if valid else np.nan,
           "lower_bound": 100 * above / cal, "upper_bound": 100 * (above + cal - valid) / cal}
    series = pd.DataFrame({"e": e, "month": sub.month_code.to_numpy(), "cell": sub.cell_code.to_numpy(),
                           "season": sub.season_code.to_numpy()}, index=sub.index)
    parts = [tuple(series.loc[p, c].to_numpy() for c in ("e", "month", "cell", "season"))
             for s in seasons for p in stretches(sub.index[sub.season == s])]
    for name, column, minimum in (("calendar_weighted", "month_code", MIN_MONTH_DAYS),
                                  ("weather_adjusted", "cell_code", MIN_CELL_DAYS)):
        weights = _weights(w, column, seasons)
        k = 1 if column == "month_code" else 2

        def stat(*a, weights=weights, k=k, minimum=minimum):
            e_, g_, s_ = np.concatenate(a[0::4]), np.concatenate(a[k::4]), np.concatenate(a[3::4])
            return weighted(e_, g_, s_, weights, minimum)

        est = weighted(e, series.iloc[:, k].to_numpy(), series.season.to_numpy(), weights, minimum)
        try:
            lo, hi = bootstrap_ci(stat, parts, reps=reps, max_empty=MAX_EMPTY)
        except SystemExit:
            lo = hi = np.nan
        row |= {name: 100 * est, f"{name}_ci_low": 100 * lo, f"{name}_ci_high": 100 * hi}
    return row


def month_table(city: pd.Series, w: pd.DataFrame, levels: tuple) -> pd.DataFrame:
    v = city.reindex(w.index)
    g = pd.DataFrame({"month": w.index.strftime("%Y-%m"), "season": w.season, "valid": v.notna(),
                      **{f"above_{lv:g}": v > lv for lv in levels}})
    out = g.groupby(["month", "season"], sort=False).agg(calendar_days=("valid", "size"),
                                                         valid_days=("valid", "sum"),
                                                         **{f"above_{lv:g}": (f"above_{lv:g}", "sum")
                                                            for lv in levels}).reset_index()
    out["thin"] = out.valid_days < MIN_MONTH_DAYS
    return out


def analyse(daily: pd.DataFrame, weather: pd.DataFrame, thresholds: pd.DataFrame, reps: int = REPS) -> dict:
    w = codes(weather)
    levels = (Q6.who_levels(thresholds)["AQG"], Q6.SECONDARY_LEVEL)
    rows, months = [], []
    for source in Q1.MIN_STATIONS:
        city = Q1.city_daily(daily, source)
        for lv in levels:
            for scope in (SEASONS, *[(s,) for s in SEASONS]):
                rows.append({"source": source, **estimate(city, w, lv, scope, reps)})
        months.append(month_table(city, w, levels).assign(source=source))
    shares = pd.DataFrame(rows)
    for c in ("calendar_weighted", "weather_adjusted"):
        shares[f"{c}_minus_q6"] = shares[c] - shares.share_q6
    year_aqg = shares[(shares.scope == "year") & (shares.level == levels[0])]
    readings = {r.source: ROBUST if r.lower_bound >= 50 else OPEN for r in year_aqg.itertuples()}
    shares["reading"] = [readings[r.source] if (r.scope == "year" and r.level == levels[0]) else ""
                         for r in shares.itertuples()]
    return {"shares": shares, "months": pd.concat(months, ignore_index=True)}


# ---- report --------------------------------------------------------------------------------------------
def _table(df: pd.DataFrame) -> str:
    def cell(v):
        return "—" if pd.isna(v) else f"{v:.1f}" if isinstance(v, float) else str(v)
    rows = [" | ".join(map(str, df.columns)), " | ".join("---" for _ in df.columns)]
    rows += [" | ".join(cell(v) for v in r) for r in df.itertuples(index=False)]
    return "\n".join(f"| {r} |" for r in rows)


def report(res: dict) -> str:
    s = res["shares"]
    main = ["source", "level", "scope", "valid_days", "missing_days", "share_q6", "calendar_weighted",
            "weather_adjusted", "lower_bound", "upper_bound", "reading"]
    ci = ["source", "level", "scope", "calendar_weighted_ci_low", "calendar_weighted_ci_high",
          "weather_adjusted_ci_low", "weather_adjusted_ci_high", "calendar_weighted_minus_q6",
          "weather_adjusted_minus_q6"]
    thin = res["months"][res["months"].thin][["source", "month", "valid_days", "calendar_days"]]
    return f"""# MB: tỷ lệ vượt ngưỡng của Q6 khi tính đến ngày thiếu

> File **sinh tự động** bởi `src/aqp/analysis/missing_bounds.py`; đừng sửa tay. Cách tính chốt trong `docs/problem.md` mục 2.1 ("MB") trước khi tính. Sensitivity **làm sau** mọi kết quả: không đổi phán quyết của Q6, không vào `all_tests`.

Giai đoạn chính, 366 ngày lịch. Tỷ lệ tính bằng %.
- `share_q6`: cách của Q6, tính trên ngày có giá trị.
- `calendar_weighted`: mỗi tháng trọng số bằng số ngày lịch.
- `weather_adjusted`: trong mỗi mùa, mỗi ô gió × lớp biên trọng số bằng số ngày lịch của ô; giả định ngày thiếu giống ngày có cùng mùa, cùng ô.
- `lower_bound`, `upper_bound`: mọi ngày thiếu coi là không vượt, hoặc đều vượt.

Cách đọc (chốt trước): cận dưới cả năm ở AQG ≥ 50 % → "{ROBUST}".

## 1. Ước lượng và cận

{_table(s[main])}

## 2. CI 95 % và chênh lệch so với Q6 (điểm %)

{_table(s[ci])}

## 3. Tháng có dưới {MIN_MONTH_DAYS} ngày có giá trị (lấy tỷ lệ của mùa)

{_table(thin) if len(thin) else "Không có."}

## 4. Giới hạn khi đọc

- `weather_adjusted` giả định dữ liệu khuyết là **ngẫu nhiên khi đã biết mùa và ô thời tiết** (MAR). Nếu ngày thiếu bẩn hơn ngày có trong cùng ô thời tiết (MNAR), số này vẫn thấp hơn thực tế; chỉ cận ở mục 1 không cần giả định.
- Ô thời tiết chỉ có 2 mức gió × 2 mức lớp biên.
"""


def run(root: Path) -> None:
    p = root / "processed"
    daily = pd.read_parquet(p / "daily.parquet")
    weather = weather_days(pd.read_parquet(p / "weather_hourly.parquet"), pd.read_csv(REPORTS_DIR / "weather_groups.csv"))
    thresholds = pd.read_csv(root / "external" / "thresholds.csv")
    res = analyse(daily, weather, thresholds)
    out = REPORTS_DIR / OUT
    out.mkdir(parents=True, exist_ok=True)
    for name, df in res.items():
        df = df.round({c: 4 for c in df.select_dtypes("number").columns})
        df.to_csv(out / f"{name}.csv", index=False, lineterminator="\n")
    (REPORTS_DIR / f"{OUT}.md").write_text(report(res), encoding="utf-8", newline="\n")
    print(res["shares"][["source", "level", "scope", "valid_days", "share_q6", "calendar_weighted",
                         "weather_adjusted", "lower_bound", "upper_bound", "reading"]].round(1).to_string(index=False))
