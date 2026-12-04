"""CK: are the six single clean days at the embassy real, judged against CAMS EAC4? And the numbers before/after Q11.

A data check made AFTER every result. It changes no QC rule whatever it finds. Method fixed in docs/problem.md 2.1
("CK") before any CAMS value of these windows was downloaded.

Reads   <data>/raw/cams_eac4/*.nc                       EAC4 surface PM2.5, 3-hourly (aqp ingest cams-eac4)
        the embassy days of q4m_tet_years.load            valid daily values after QC (Q11 days are not valid)
        reports/clean_days_check/q11_before/              frozen copies of the tables before Q11 (commit 7c511a8)
        reports/{all_tests.csv, deweathering/scores.csv, q4m/tests.csv}   the same tables now
Writes  reports/clean_days_check/{days, before_after_q11}.csv, reports/clean_days_check.md

Rules
  K1 EAC4 day   mean of the 3-hourly values whose Vietnam local date is that day; only with all 8 values.
  K2 window     each day +- WINDOW days; r = station daily / EAC4 daily; reference = r of the other valid station
                days of the window (the six days left out).
  K3 stats      R = r / median reference r; rank = share of reference days with a lower r; E = EAC4 of the day /
                median EAC4 of the reference days.
  K4 reading    R <= 0.2 and lowest of the window -> "like the Q11 errors"; 0.2 < R <= 0.5 -> "unusually low,
                unclear"; R > 0.5 -> "agrees with CAMS, most likely a real clean day".

CLI: aqp analysis clean-days-check
"""
from pathlib import Path

import numpy as np
import pandas as pd

from aqp.analysis import q4m_tet_years as Q4M
from aqp.config import REPORTS_DIR

DAYS = ("2017-07-06", "2017-07-14", "2017-08-24", "2017-10-17", "2017-10-18", "2019-01-09")
WINDOW = 21
LOCAL_OFFSET = pd.Timedelta(hours=7)
LIKE_Q11, UNCLEAR, REAL = "like the Q11 errors", "unusually low, unclear", "agrees with CAMS, most likely real"
OUT = "clean_days_check"
BEFORE = REPORTS_DIR / OUT / "q11_before"


def eac4_daily(folder: Path) -> pd.Series:
    """K1, ug/m3 per local date."""
    import xarray as xr

    parts = []
    for f in sorted(folder.glob("*.nc")):
        with xr.open_dataset(f) as ds:
            t = "valid_time" if "valid_time" in ds.coords else "time"
            v = ds["pm2p5"].squeeze(drop=True).to_series()
            parts.append(pd.Series(v.to_numpy() * 1e9, index=pd.DatetimeIndex(ds[t].values)))
    s = pd.concat(parts)
    s = s[~s.index.duplicated()].sort_index()
    local = (s.index + LOCAL_OFFSET).normalize()
    g = s.groupby(local).agg(["mean", "size"])
    return g.loc[g["size"] == 8, "mean"]


def reading(R: float, lowest: bool) -> str:
    """K4."""
    if np.isnan(R):
        return "not comparable"
    if R <= 0.2 and lowest:
        return LIKE_Q11
    return UNCLEAR if R <= 0.5 else REAL


def check(station: pd.Series, rain: pd.Series, eac4: pd.Series, days=DAYS, window: int = WINDOW) -> pd.DataFrame:
    """K2-K4. station, rain: daily, indexed by date."""
    targets = pd.DatetimeIndex(days)
    rows = []
    for day in targets:
        span = pd.date_range(day - pd.Timedelta(days=window), day + pd.Timedelta(days=window))
        st, ca = station.reindex(span), eac4.reindex(span)
        r = st / ca
        ref = r[~r.index.isin(targets) & r.notna()]
        ref_ca = ca[ref.index]
        r_day, c_day = r.get(day, np.nan), ca.get(day, np.nan)
        R = r_day / ref.median() if len(ref) else np.nan
        lowest = bool(len(ref) and r_day < ref.min())
        rows.append({"date": day.date().isoformat(), "station_ug": station.get(day, np.nan), "eac4_ug": c_day,
                     "rain_mm": rain.get(day, np.nan), "ratio": r_day, "reference_days": len(ref),
                     "reference_ratio_median": ref.median() if len(ref) else np.nan, "R": R,
                     "share_of_window_lower": float((ref < r_day).mean()) if len(ref) else np.nan,
                     "lowest_in_window": lowest, "E": c_day / ref_ca.median() if len(ref) else np.nan,
                     "reading": reading(R, lowest)})
    return pd.DataFrame(rows)


def before_after(before: Path, now: Path) -> pd.DataFrame:
    """Every all_tests row, the deweathering scores and the Q4M variants, before and after Q11."""
    out = []
    key = ["question", "test", "source", "role"]
    a, b = pd.read_csv(before / "all_tests.csv"), pd.read_csv(now / "all_tests.csv")
    m = a.merge(b, on=key, how="outer", suffixes=("_before", "_after"))
    for r in m.itertuples():
        out.append({"table": "all_tests", "item": f"{r.question} {r.test} {r.source} {r.role}",
                    "estimate_before": r.estimate_before, "estimate_after": r.estimate_after,
                    "ci_before": f"{r.ci_low_before:.3g} … {r.ci_high_before:.3g}",
                    "ci_after": f"{r.ci_low_after:.3g} … {r.ci_high_after:.3g}",
                    "verdict_before": r.verdict_before, "verdict_after": r.verdict_after,
                    "fdr_before": r.below_fdr_all_before, "fdr_after": r.below_fdr_all_after})
    a, b = pd.read_csv(before / "deweathering" / "scores.csv"), pd.read_csv(now / "deweathering" / "scores.csv")
    for r in a.merge(b, on="model", suffixes=("_before", "_after")).itertuples():
        out.append({"table": "deweathering", "item": f"R2_cv {r.model} ({r.days_before} -> {r.days_after} days)",
                    "estimate_before": r.r2_cv_before, "estimate_after": r.r2_cv_after,
                    "ci_before": f"{r.ci_low_before:.3g} … {r.ci_high_before:.3g}",
                    "ci_after": f"{r.ci_low_after:.3g} … {r.ci_high_after:.3g}"})
    a, b = pd.read_csv(before / "q4m" / "tests.csv"), pd.read_csv(now / "q4m" / "tests.csv")
    for r in a.merge(b, on="variant", suffixes=("_before", "_after")).itertuples():
        out.append({"table": "q4m", "item": f"Tết {r.variant}", "estimate_before": r.effect_before,
                    "estimate_after": r.effect_after, "ci_before": f"{r.ci_low_before:.3g} … {r.ci_high_before:.3g}",
                    "ci_after": f"{r.ci_low_after:.3g} … {r.ci_high_after:.3g}",
                    "verdict_before": r.verdict_before, "verdict_after": r.verdict_after})
    df = pd.DataFrame(out)
    est_b, est_a = df.estimate_before.round(3), df.estimate_after.round(3)
    df["changed"] = ((est_b != est_a) & ~(est_b.isna() & est_a.isna())) | (df.ci_before != df.ci_after)
    df["verdict_changed"] = df.verdict_before.fillna("") != df.verdict_after.fillna("")
    df["fdr_changed"] = df.fdr_before.fillna("").astype(str) != df.fdr_after.fillna("").astype(str)
    return df


def _table(df: pd.DataFrame) -> str:
    def cell(v):
        return "—" if pd.isna(v) else f"{v:.2f}" if isinstance(v, float) else str(v)
    rows = [" | ".join(map(str, df.columns)), " | ".join("---" for _ in df.columns)]
    rows += [" | ".join(cell(v) for v in r) for r in df.itertuples(index=False)]
    return "\n".join(f"| {r} |" for r in rows)


def report(days: pd.DataFrame, ba: pd.DataFrame) -> str:
    changed = ba[ba.changed]
    cols = ["table", "item", "estimate_before", "estimate_after", "ci_before", "ci_after", "verdict_before",
            "verdict_after"]
    return f"""# CK: sáu ngày sạch đơn lẻ ở Đại sứ quán so với CAMS EAC4; số trước và sau Q11

> File **sinh tự động** bởi `src/aqp/analysis/clean_days_check.py`; đừng sửa tay. Cách tính chốt trong `docs/problem.md` mục 2.1 ("CK") trước khi tải CAMS của các cửa sổ này. Kiểm tra dữ liệu làm sau mọi kết quả; **không đổi quy tắc QC nào**.

## 1. Sáu ngày sạch đơn lẻ

Mỗi ngày ± {WINDOW} ngày. `ratio` = trạm / EAC4 trong ngày; `R` = ratio / trung vị ratio của các ngày khác trong cửa sổ; `E` = EAC4 của ngày / trung vị EAC4 các ngày đó (E nhỏ nghĩa là chính CAMS cũng thấy ngày sạch). Cách đọc (chốt trước): R ≤ 0,2 và thấp nhất cửa sổ → "{LIKE_Q11}"; 0,2 < R ≤ 0,5 → "{UNCLEAR}"; R > 0,5 → "{REAL}". Ba chuỗi Q11 có R khoảng 0,05–0,2 (data card 5.29).

{_table(days)}

## 2. Số trước và sau Q11

Trước = commit `7c511a8` (bản sao ở `reports/clean_days_check/q11_before/`); sau = bảng hiện tại. {len(ba)} dòng so sánh, {int(ba.changed.sum())} dòng đổi số, {int(ba.verdict_changed.sum())} dòng đổi phán quyết, {int(ba.fdr_changed.sum())} dòng đổi trạng thái FDR. Chỉ in các dòng đổi số; đủ ở `reports/clean_days_check/before_after_q11.csv`.

{_table(changed[cols])}

## 3. Giới hạn khi đọc

- **CAMS EAC4 là mô hình**, không phải số đo; ở các cửa sổ đã kiểm, EAC4 thường cao hơn trạm (tỷ số trung vị khoảng 0,3–0,5), nên chỉ so với mức thường lệ của cùng cửa sổ.
- **Ô lưới khoảng 80 km**, không bắt được mưa rào cục bộ làm sạch không khí trong vài giờ ở trạm.
"""


def run(root: Path) -> None:
    days = Q4M.load(root)
    days = days.assign(date=pd.to_datetime(days.local_date)).set_index("date").sort_index()
    eac4 = eac4_daily(root / "raw" / "cams_eac4")
    res = check(days.pm25, days.rain, eac4)
    ba = before_after(BEFORE, REPORTS_DIR)
    out = REPORTS_DIR / OUT
    out.mkdir(parents=True, exist_ok=True)
    for name, df in (("days", res), ("before_after_q11", ba)):
        df = df.round({c: 4 for c in df.select_dtypes("number").columns})
        df.to_csv(out / f"{name}.csv", index=False, lineterminator="\n")
    (REPORTS_DIR / f"{OUT}.md").write_text(report(res, ba), encoding="utf-8", newline="\n")
    print(res.round(3).to_string(index=False))
    print(f"before/after Q11: {len(ba)} rows, {int(ba.changed.sum())} changed, "
          f"{int(ba.verdict_changed.sum())} verdicts changed, {int(ba.fdr_changed.sum())} FDR changed")
