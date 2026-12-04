"""EX: how often PM2.5 exceeds 50 / 75 ug/m3 on each kind of weather day, as a basis for warnings.

Descriptive, made AFTER every result; no verdict, not in all_tests.
Method fixed in docs/problem.md 2.1 ("EX") before any share below was computed.

Reads   <data>/processed/{daily, weather_hourly}.parquet, reports/weather_groups.csv   main period
        the embassy days of q4m_tet_years.load (history + study window)                 other years
Writes  reports/exceedance_weather/{cells, cells_rain, other_years, stability}.csv, reports/exceedance_weather.md

Rules
  X1 days     city days of the main period (Q1 rule Y1), weather groups of Q2 (wind_m2, blh_m2, rain_1mm).
  X2 cells    season x wind (2) x blh (2); secondary table adds rain. Days, share > 50 and > 75, ratio to the
              season's share. CI of the share > 50: 7-day block bootstrap inside each calendar stretch of the
              season (replicates without a cell day left out, at most MAX_EMPTY of them, else no CI).
              Cells with fewer than MIN_DAYS days get no share.
  X3 years    embassy only: the same cells on days outside the main period, group cut points of the main period.
              Spearman rho of the share > 50 over cells with >= MIN_DAYS in both; rho >= RHO_STABLE -> "stable".

CLI: aqp analysis exceedance-weather
"""
from pathlib import Path

import numpy as np
import pandas as pd

from aqp.analysis import q1_cycles as Q1
from aqp.analysis import q4m_tet_years as Q4M
from aqp.analysis.q1_extras import stretches
from aqp.analysis.q2_weather import weather_days
from aqp.analysis.stats import REPS, bootstrap_ci
from aqp.config import MAIN_END, MAIN_START, REPORTS_DIR

LEVELS = (50.0, 75.0)
MIN_DAYS = 10
MAX_EMPTY = 0.01
RHO_STABLE = 0.7
SEASONS = ("winter", "spring", "summer", "autumn")
KEYS = ("wind_m2", "blh_m2")
STABLE, UNSTABLE = "cell order holds across years", "not stable across years"
OUT = "exceedance_weather"


def _label(v) -> str:
    """Same label for 1, 1.0 and "1" (group columns are int in one table, float or string in another)."""
    try:
        f = float(v)
        return str(int(f)) if f.is_integer() else str(v)
    except (TypeError, ValueError):
        return str(v)


def _share(e: np.ndarray, m: np.ndarray) -> float:
    sel = m.astype(bool) & ~np.isnan(e)
    return float(e[sel].mean()) if sel.any() else np.nan


def cell_table(d: pd.DataFrame, keys: tuple = KEYS, reps: int = REPS, with_ci: bool = True) -> pd.DataFrame:
    """X2. d: calendar-indexed, columns value, season and the keys."""
    rows = []
    for season in SEASONS:
        s = d[d.season == season]
        has = s.value.notna()
        season_share = {lv: float((s.value[has] > lv).mean()) if has.any() else np.nan for lv in LEVELS}
        for combo, part in s.groupby(list(keys), observed=True):
            combo = combo if isinstance(combo, tuple) else (combo,)
            n = int(part.value.notna().sum())
            row = {"season": season, **dict(zip(keys, map(_label, combo))), "days": n}
            for lv in LEVELS:
                share = float((part.value.dropna() > lv).mean()) if n >= MIN_DAYS else np.nan
                row[f"share_above_{lv:g}"] = 100 * share
                row[f"ratio_{lv:g}"] = share / season_share[lv] if season_share[lv] else np.nan
            row["ci_low_50"] = row["ci_high_50"] = np.nan
            if with_ci and n >= MIN_DAYS:
                e = np.where(s.value.isna(), np.nan, (s.value > LEVELS[0]).astype(float))
                mask = np.ones(len(s), bool)
                for k, v in zip(keys, combo):
                    mask &= (s[k].astype(str) == str(v)).to_numpy()
                e, mask = pd.Series(e, index=s.index), pd.Series(mask.astype(float), index=s.index)
                parts = [(e.loc[p].to_numpy(), mask.loc[p].to_numpy()) for p in stretches(s.index)]
                stat = lambda *a: _share(np.concatenate(a[0::2]), np.concatenate(a[1::2]))  # noqa: E731
                try:
                    lo, hi = bootstrap_ci(stat, parts, reps=reps, max_empty=MAX_EMPTY)
                    row["ci_low_50"], row["ci_high_50"] = 100 * lo, 100 * hi
                except SystemExit:
                    pass
            rows.append(row)
    return pd.DataFrame(rows)


def main_days(daily: pd.DataFrame, weather: pd.DataFrame, source: str) -> pd.DataFrame:
    """X1."""
    return weather.assign(value=Q1.city_daily(daily, source).reindex(weather.index))


def other_year_days(days: pd.DataFrame) -> pd.DataFrame:
    """X3: embassy days outside the main period."""
    d = days.assign(date=pd.to_datetime(days.local_date)).set_index("date").sort_index()
    first, end = pd.Timestamp(MAIN_START.date()), pd.Timestamp(MAIN_END.date())
    d = d[(d.index < first) | (d.index >= end)]
    return d.rename(columns={"pm25": "value"})[["value", "season", *KEYS, "rain_1mm"]]


def stability(main: pd.DataFrame, other: pd.DataFrame) -> dict:
    cols = ["season", *KEYS]
    m = main.merge(other, on=cols, suffixes=("_main", "_other"))
    m = m[(m.days_main >= MIN_DAYS) & (m.days_other >= MIN_DAYS)]
    rho = float(m.share_above_50_main.corr(m.share_above_50_other, method="spearman")) if len(m) > 2 else np.nan
    return {"cells": len(m), "rho": rho,
            "mean_difference_pct_points": float((m.share_above_50_other - m.share_above_50_main).mean()),
            "reading": "too few cells" if np.isnan(rho) else STABLE if rho >= RHO_STABLE else UNSTABLE}


def analyse(daily: pd.DataFrame, weather: pd.DataFrame, history: pd.DataFrame, reps: int = REPS) -> dict:
    cells, rain = [], []
    for source in Q1.MIN_STATIONS:
        d = main_days(daily, weather, source)
        cells.append(cell_table(d, reps=reps).assign(source=source))
        rain.append(cell_table(d, (*KEYS, "rain_1mm"), reps=reps).assign(source=source))
    cells = pd.concat(cells, ignore_index=True)
    other = cell_table(other_year_days(history), with_ci=False).assign(source="us_embassy_other_years")
    emb = cells[cells.source == "us_embassy"]
    stab = pd.DataFrame([{"source": "us_embassy", **stability(emb, other)}])
    return {"cells": cells, "cells_rain": pd.concat(rain, ignore_index=True), "other_years": other,
            "stability": stab}


# ---- report --------------------------------------------------------------------------------------------
def _table(df: pd.DataFrame) -> str:
    def cell(v):
        return "—" if pd.isna(v) else f"{v:.1f}" if isinstance(v, float) else str(v)
    rows = [" | ".join(map(str, df.columns)), " | ".join("---" for _ in df.columns)]
    rows += [" | ".join(cell(v) for v in r) for r in df.itertuples(index=False)]
    return "\n".join(f"| {r} |" for r in rows)


def report(res: dict) -> str:
    c = res["cells"]
    show = ["season", *KEYS, "days", "share_above_50", "ci_low_50", "ci_high_50", "ratio_50", "share_above_75"]
    net, emb = c[c.source == "hanoi_network"][show], c[c.source == "us_embassy"][show]
    oth = res["other_years"][["season", *KEYS, "days", "share_above_50", "share_above_75"]]
    return f"""# EX: xác suất vượt ngưỡng theo kiểu thời tiết

> File **sinh tự động** bởi `src/aqp/analysis/exceedance_weather.py`; đừng sửa tay. Cách tính chốt trong `docs/problem.md` mục 2.1 ("EX") trước khi tính. **Mô tả**, làm sau mọi kết quả; không có phán quyết, không vào `all_tests`.

Ngày của thành phố, giai đoạn chính. `wind_m2`, `blh_m2`: 1 = ≤ trung vị của mùa (gió yếu, lớp biên thấp), 2 = trên trung vị (mục 2.3). `share_above_50`: % ngày > 50 µg/m³ (QCVN 05:2023 trong giai đoạn chính, WHO IT-2); CI 95 % bằng block bootstrap 7 ngày trong mùa. `ratio_50`: tỷ lệ của ô so với cả mùa. Ô dưới {MIN_DAYS} ngày không ghi tỷ lệ.

## 1. Mạng Hà Nội

{_table(net)}

## 2. Đại sứ quán, giai đoạn chính

{_table(emb)}

## 3. Đại sứ quán, các năm khác (2016 – 1/2024, 2/2025 – 4/2025)

Ngưỡng nhóm thời tiết giữ số của giai đoạn chính.

{_table(oth)}

Thứ tự các ô (tỷ lệ > 50) giữa giai đoạn chính và các năm khác; cách đọc (chốt trước): ρ ≥ {RHO_STABLE} → "{STABLE}"; nhỏ hơn → "{UNSTABLE}".

{_table(res["stability"])}

## 4. Thêm mưa (bảng phụ)

`reports/exceedance_weather/cells_rain.csv`.

## 5. Giới hạn khi đọc

- Nhóm thời tiết ở đây là thời tiết **đã đo** của ngày đó. Cảnh báo trước phải dùng **dự báo** thời tiết, và sai số của dự báo không có trong bảng.
- Thời tiết lấy từ **một ô ERA5**; nhóm chỉ có 2 mức.
- Mạng Hà Nội chỉ có **một năm**; phần kiểm trên năm khác chỉ làm được ở trạm Đại sứ quán.
- Các ngày liền nhau không độc lập; CI bằng block bootstrap đã tính phần này một phần.
"""


def run(root: Path) -> None:
    p = root / "processed"
    daily = pd.read_parquet(p / "daily.parquet")
    weather = weather_days(pd.read_parquet(p / "weather_hourly.parquet"), pd.read_csv(REPORTS_DIR / "weather_groups.csv"))
    res = analyse(daily, weather, Q4M.load(root))
    out = REPORTS_DIR / OUT
    out.mkdir(parents=True, exist_ok=True)
    for name, df in res.items():
        df = df.round({c: 4 for c in df.select_dtypes("number").columns})
        df.to_csv(out / f"{name}.csv", index=False, lineterminator="\n")
    (REPORTS_DIR / f"{OUT}.md").write_text(report(res), encoding="utf-8", newline="\n")
    c = res["cells"]
    print(c[["source", "season", *KEYS, "days", "share_above_50", "ci_low_50", "ci_high_50", "ratio_50",
             "share_above_75"]].round(1).to_string(index=False))
    print(res["stability"].round(3).to_string(index=False))
