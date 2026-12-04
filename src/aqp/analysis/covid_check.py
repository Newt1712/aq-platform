"""CV: Covid-19 lockdown and school-closure days at the US embassy, for Q4M and deweathering.

A check made AFTER every result; it changes no verdict of Q4M or DW and adds no row to all_tests.
Method fixed in docs/problem.md 2.1 ("CV") before any number below was computed. The main period
(2024-02 .. 2025-01) holds no Covid day, so Q1-Q6 are not touched.

Reads   <data>/external/covid_periods.csv     dated periods with their sources
        the inputs of q4m_tet_years.py and deweathering.py
        reports/q4m/tests.csv, reports/deweathering/{scores, tet_residuals}.csv   registered results, for comparison
Writes  reports/covid_check/{q4m, q4m_years, dw_scores, dw_tests, tet_residuals, periods}.csv, reports/covid_check.md

Rules
  C0 days      Covid days = every day of every covid_periods.csv period.
  C1 Q4M       Covid days join the special days (T2). Years re-chosen by T3 (not forced to the registered list);
               main keys, +-42 days, placebo interval as the Q4M main variant. Compared with variant (b).
  C2 DW        Covid days join the special days of W1 (neither learned from nor scored). M0, M1, M2, Ridge refitted
               leave-one-year-out; R2_cv, D1, D2 (CI as DW) and the W7 Tet residuals. deweathered.parquet untouched.
  C3 positive  with the C2 M2 predictions (each year from a model that did not see it): mean residual over the
               valid days of lockdown_2020, lockdown_2021 and the rest of school_closure_2020. Reference: every run
               of consecutive days of the same calendar length inside the same calendar year, touching no special
               or Covid day, with >= as many valid days; its mean residual over its valid days. Share of runs
               lower: < 2.5 % "drop of lockdown size seen"; 2.5-97.5 % "not distinguishable"; > 97.5 % "unusually
               high". Descriptive.

CLI: aqp analysis covid-check
"""
from pathlib import Path

import numpy as np
import pandas as pd

from aqp.analysis import deweathering as DW
from aqp.analysis import q4m_tet_years as Q
from aqp.analysis.q4_holidays import effects, pct
from aqp.analysis.stats import REPS
from aqp.config import REPORTS_DIR
from aqp.profiling.matchability import WINDOW_DAYS

OUT = "covid_check"
LOW, HIGH = 0.025, 0.975
SEEN, NOT_SEEN, ABOVE = "drop of lockdown size seen", "not distinguishable from normal runs", "unusually high"
DW_SETS = {"M1": DW.FEATURES_M1, "M2": DW.FEATURES_M2}


def covid_days(periods: pd.DataFrame) -> set:
    """C0."""
    out = set()
    for r in periods.itertuples():
        out |= set(pd.date_range(r.date_start, r.date_end))
    return out


def load_periods(root: Path) -> pd.DataFrame:
    return pd.read_csv(root / "external" / "covid_periods.csv", parse_dates=["date_start", "date_end"])


# ---- C1: Q4M -------------------------------------------------------------------------------------------
def q4m(days: pd.DataFrame, covid: set, new_years: dict = Q.LUNAR_NEW_YEAR, draws: int = Q.DRAWS) -> dict:
    special = Q.special_days(new_years) | covid
    st0 = Q.prepare(days, keys=())
    years = Q.choose_years(st0, special, Q.MIN_SIDE, new_years)
    cover = pd.DataFrame([Q.coverage(st0, y, special, new_years=new_years) for y in new_years])
    cover["chosen"] = cover.year.isin(years)
    st = Q.prepare(days)
    sets = Q.placebo_sets(st, years, Q.MAIN_KEYS, WINDOW_DAYS, special, new_years)
    rows, adj, raw, per_adj = [], [], [], []
    for year in years:
        start, end, _ = Q.tet_period(year, new_years)
        real = effects(st, start, end, (Q.HALF,), Q.MAIN_KEYS, special, WINDOW_DAYS)
        plac = sets[year][1]
        n = 0 if plac is None else len(plac)
        matched = 0 if real is None else real["matched"]
        rows.append({"year": year, "matched": matched, "placebos": n,
                     "effect": pct(real["adj"]) if matched else np.nan,
                     "raw_effect": pct(real["raw"]) if matched else np.nan})
        if matched and n >= Q.MIN_YEAR_PLACEBOS:
            adj.append(real["adj"])
            raw.append(real["raw"])
            per_adj.append(plac.adj.to_numpy())
    if not adj:
        test = {"years": " ".join(map(str, years)), "note": "no usable year"}
    else:
        est = float(np.mean(adj))
        lo, hi = Q.pooled_interval(est, per_adj, draws)
        used = [r["year"] for r in rows if r["matched"] and r["placebos"] >= Q.MIN_YEAR_PLACEBOS]
        test = {"years": " ".join(map(str, used)), "effect": pct(est), "ci_low": pct(lo), "ci_high": pct(hi),
                "raw_effect": pct(float(np.mean(raw))), "verdict_rule": Q.verdict(lo, hi, est), "note": ""}
    return {"test": pd.DataFrame([{"variant": "covid_days_special", **test}]), "years": pd.DataFrame(rows),
            "coverage": cover}


# ---- C2: deweathering ------------------------------------------------------------------------------------
def with_covid(d: pd.DataFrame, covid: set) -> pd.DataFrame:
    out = d.copy()
    out["special"] = out.special | out.index.isin(covid)
    return out


def dw(d: pd.DataFrame, reps: int = REPS) -> dict:
    pred, _ = DW.cross_validate(d, DW_SETS)
    se = DW.squared_errors(d, pred)
    scores, tests = DW.scores(se, reps)
    return {"pred": pred, "scores": scores, "tests": tests, "tet": DW.tet_residuals(d, pred)}


# ---- C3: lockdown as a positive control ---------------------------------------------------------------------
def reading(share: float) -> str:
    if np.isnan(share):
        return "no reference runs"
    return SEEN if share < LOW else ABOVE if share > HIGH else NOT_SEEN


def event_sets(periods: pd.DataFrame) -> dict:
    """name -> (event days, calendar length of the reference runs)."""
    p = periods.set_index("period")
    days = lambda name: set(pd.date_range(p.date_start[name], p.date_end[name]))  # noqa: E731
    rest = days("school_closure_2020") - days("lockdown_2020")
    return {"lockdown_2020": (days("lockdown_2020"), len(days("lockdown_2020"))),
            "lockdown_2021": (days("lockdown_2021"), len(days("lockdown_2021"))),
            "school_closure_2020_rest": (rest, len(rest))}


def positive_control(d: pd.DataFrame, pred: pd.DataFrame, periods: pd.DataFrame) -> pd.DataFrame:
    """C3. `d` already has the Covid days in `special`."""
    res = d.y - pred.M2
    valid = d.y.notna() & pred.M2.notna()
    rows = []
    for name, (dates, length) in event_sets(periods).items():
        idx = pd.DatetimeIndex(sorted(dates))
        sel = valid.reindex(idx, fill_value=False)
        n = int(sel.sum())
        est = float(res.reindex(idx)[sel.to_numpy()].mean()) if n else np.nan
        year = idx[0].year
        cal = pd.date_range(f"{year}-01-01", f"{year}-12-31")
        free = (~d.special.reindex(cal, fill_value=True)).to_numpy()
        ok = valid.reindex(cal, fill_value=False).to_numpy()
        r = res.reindex(cal).to_numpy()
        windows = []
        for s in range(len(cal) - length + 1):
            sl = slice(s, s + length)
            if free[sl].all() and ok[sl].sum() >= max(n, 1):
                windows.append(np.nanmean(np.where(ok[sl], r[sl], np.nan)))
        windows = np.array(windows)
        share = float((windows < est).mean()) if len(windows) else np.nan
        rows.append({"period": name, "calendar_days": length, "valid_days": n, "residual_pct": pct(est),
                     "reference_runs": len(windows), "share_of_runs_lower": share, "reading": reading(share)})
    return pd.DataFrame(rows)


# ---- report --------------------------------------------------------------------------------------------
def _table(df: pd.DataFrame) -> str:
    def cell(v):
        return "—" if pd.isna(v) else f"{v:.3f}" if isinstance(v, float) else str(v)
    rows = [" | ".join(map(str, df.columns)), " | ".join("---" for _ in df.columns)]
    rows += [" | ".join(cell(v) for v in r) for r in df.itertuples(index=False)]
    return "\n".join(f"| {r} |" for r in rows)


def report(res: dict, periods: pd.DataFrame) -> str:
    per = periods[["period", "kind", "date_start", "date_end", "verified"]].assign(
        date_start=lambda x: x.date_start.dt.date.astype(str), date_end=lambda x: x.date_end.dt.date.astype(str))
    return f"""# CV: ngày Covid-19 ở trạm Đại sứ quán (Q4M, deweathering)

> File **sinh tự động** bởi `src/aqp/analysis/covid_check.py`; đừng sửa tay. Cách tính chốt trong `docs/problem.md` mục 2.1 ("CV") trước khi tính. Kiểm tra **làm sau** mọi kết quả: không đổi phán quyết nào của Q4M hay DW, không vào `all_tests`. Giai đoạn chính (2/2024 – 1/2025) không có ngày Covid, nên Q1–Q6 không bị ảnh hưởng.

## 1. Lịch (`data/external/covid_periods.csv`, nguồn ở file)

{_table(per)}

## 2. CV1: Q4M khi ngày Covid là ngày đặc biệt

Chọn lại năm theo quy tắc T3. `chosen` = năm đạt (≥ 6/8 ngày Tết hợp lệ, ≥ 14 ngày đối chứng mỗi phía).

{_table(res["q4m_coverage"])}

{_table(res["q4m"])}

Đối chiếu (đã đăng ký, `reports/q4m/tests.csv`):

{_table(res["q4m_registered"])}

Từng năm:

{_table(res["q4m_years"])}

## 3. CV2: deweathering khi ngày Covid không được học và không được chấm

{_table(res["dw_scores"])}

{_table(res["dw_tests"])}

Đối chiếu (đã đăng ký, `reports/deweathering/scores.csv`):

{_table(res["dw_registered"])}

Phần dư Tết (thăm dò, W7), mô hình mới:

{_table(res["tet"])}

## 4. CV3: giãn cách làm đối chứng dương

`residual_pct` = PM2.5 thực đo so với dự đoán của M2 theo thời tiết (mô hình không học năm đó), trung bình các ngày hợp lệ của đợt. `share_of_runs_lower` = tỷ lệ đoạn ngày thường cùng độ dài, cùng năm, có phần dư thấp hơn. Cách đọc (chốt trước): < 2,5 % "{SEEN}"; 2,5–97,5 % "{NOT_SEEN}"; > 97,5 % "{ABOVE}".

{_table(res["periods"])}

## 5. Giới hạn khi đọc

- **Một trạm**; Đại sứ quán không đo NO₂, nên không đo được hoạt động giảm bao nhiêu trong từng đợt.
- **Các đoạn so sánh chồng lên nhau** và phần dư tự tương quan, nên tỷ lệ ở mục 4 là mô tả, không phải p-value.
- **Đoạn so sánh nằm ở mùa khác** với đợt (ví dụ đợt 4/2020 so với các đoạn 5–12/2020); mô hình đã khử mùa và thời tiết, nhưng mức nền của phần dư có thể khác giữa các mùa.
- **Ngày tháng** lấy từ báo chí dẫn văn bản, chưa đối chiếu văn bản gốc; các đợt nghỉ học khác năm 2021 không đưa vào.
- Kỳ Tết 2020 (21–29/1) rơi đúng lúc ca nhiễm đầu tiên ở Việt Nam (23/1).
"""


def _round(df: pd.DataFrame) -> pd.DataFrame:
    return df.round({c: 4 for c in df.select_dtypes("number").columns})


def run(root: Path) -> None:
    periods = load_periods(root)
    covid = covid_days(periods)
    a = q4m(Q.load(root), covid)
    d = with_covid(DW.load(root), covid)
    b = dw(d)
    reg_q4m = pd.read_csv(REPORTS_DIR / "q4m" / "tests.csv")
    reg_q4m = reg_q4m[reg_q4m.variant.isin(["main", "b_without_2020"])][
        ["variant", "years", "effect", "ci_low", "ci_high", "raw_effect", "verdict"]]
    reg_dw = pd.read_csv(REPORTS_DIR / "deweathering" / "scores.csv")
    res = {"q4m": a["test"], "q4m_years": a["years"], "q4m_coverage": a["coverage"], "q4m_registered": reg_q4m,
           "dw_scores": b["scores"], "dw_tests": b["tests"], "dw_registered": reg_dw, "tet": b["tet"],
           "periods": positive_control(d, b["pred"], periods)}
    out = REPORTS_DIR / OUT
    out.mkdir(parents=True, exist_ok=True)
    for name in ("q4m", "q4m_years", "dw_scores", "dw_tests", "tet_residuals", "periods"):
        key = "tet" if name == "tet_residuals" else name
        _round(res[key]).to_csv(out / f"{name}.csv", index=False, lineterminator="\n")
    (REPORTS_DIR / f"{OUT}.md").write_text(report(res, periods), encoding="utf-8", newline="\n")
    for k in ("q4m", "dw_tests", "periods"):
        print(res[k].round(3).to_string(index=False))
