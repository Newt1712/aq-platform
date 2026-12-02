"""Q4M: over several lunar new years at the US embassy, is PM2.5 lower during Tet than on matched normal days?

A NEW analysis, made after Q4; it changes no verdict of Q4. Method fixed in docs/problem.md 2.1 ("Q4M")
before any PM2.5 value of 2016-2022 was looked at. Two steps, in this order:
  aqp analysis q4m-precision   placebo periods only (normal days): how large a drop the method can detect.
                               Writes reports/q4m/precision.csv, to be logged BEFORE the next step.
  aqp analysis q4m             the Tet periods; refuses to run without the precision file, or if the
                               placebo distribution no longer matches it.

Reads   <data>/extension/processed/features_daily.parquet   embassy days 2016 .. 2022-10 (with fire columns)
        <data>/processed/features_daily.parquet             embassy days of the study window
Writes  reports/q4m/{precision, coverage, years, tests, placebo}.csv, reports/q4m_tet_years.md

Rules
  T1 period    lunar new year day -HALF .. +HALF, the same for every year; the day itself is left out.
  T2 special   every Tet period, the TET_GAP_DAYS before it and 1 January of every year: never a control day,
               never inside a placebo period.
  T3 years     >= MIN_TET_DAYS valid Tet days and >= MIN_SIDE valid control days on EACH side (counts of
               valid days only). The result must equal REGISTERED_PRIMARY, else the run stops.
               Partial years (sensitivity d): MIN_SIDE_PARTIAL on each side.
  T4 effect    per year rule H2 of q4_holidays.py (same station, +-window, equal keys, >= 3 controls), log scale.
               Pooled = mean over years, each year weight 1. Raw and adjusted - raw as in Q4(b).
  T5 placebo   per year every 9-day run starting from 1 October of the year before up to 30 April (end by
               then), touching no special day, matching >= PLACEBO_SHARE of that year's matched Tet days.
               Pooled interval: DRAWS times one placebo per year, averaged; CI = [est - q97.5, est - q2.5].
               A main-variant year with fewer than MIN_YEAR_PLACEBOS placebos stops the run; in a
               sensitivity variant such a year makes the variant "too few placebos".
  T6 verdict   verdicts.py, hypothesis effect < 0: supported / not supported / contradicted by the CI.

CLI: aqp analysis q4m-precision ; aqp analysis q4m
"""
from pathlib import Path

import numpy as np
import pandas as pd

from aqp.analysis.q4_holidays import PLACEBO_SHARE, effects, pct, placebo_starts
from aqp.analysis import verdicts as V
from aqp.analysis.stats import SEED
from aqp.config import REPORTS_DIR
from aqp.ingest.history import EMBASSY_IDS, extension_root
from aqp.integrate.history_features import LUNAR_NEW_YEAR
from aqp.profiling.matchability import MIN_CONTROLS, SCHEMES, TET_GAP_DAYS, WINDOW_DAYS

STATION = EMBASSY_IDS[0]
HALF = 4
MIN_TET_DAYS, MIN_SIDE, MIN_SIDE_PARTIAL = 6, 14, 7
REGISTERED_PRIMARY = (2017, 2019, 2020, 2024, 2025)
REGISTERED_PARTIAL = (2018, 2023)
MIN_YEAR_PLACEBOS = 30
DRAWS = 10_000
STEADY = 0.5
MAIN_KEYS = SCHEMES["main"]
NO_FIRE_KEYS = SCHEMES["sens_no_fire"]
OUT = "q4m"


# ---- calendar ------------------------------------------------------------------------------------------
def tet_period(year: int, new_years: dict = LUNAR_NEW_YEAR) -> tuple:
    """T1 -> (start, end, lunar new year day)."""
    day = pd.Timestamp(new_years[year])
    return day - pd.Timedelta(days=HALF), day + pd.Timedelta(days=HALF), day


def special_days(new_years: dict = LUNAR_NEW_YEAR) -> set:
    """T2."""
    out = set()
    for year in new_years:
        start, end, _ = tet_period(year, new_years)
        out |= set(pd.date_range(start - pd.Timedelta(days=TET_GAP_DAYS), end))
    for year in range(min(new_years) - 1, max(new_years) + 2):
        out.add(pd.Timestamp(year, 1, 1))
    return out


def placebo_range(year: int) -> tuple:
    return pd.Timestamp(year - 1, 10, 1), pd.Timestamp(year, 4, 30)


# ---- data ----------------------------------------------------------------------------------------------
def load(root: Path) -> pd.DataFrame:
    """Embassy days of the history table and of the study window, one row per day."""
    old = pd.read_parquet(extension_root(root) / "processed" / "features_daily.parquet")
    new = pd.read_parquet(root / "processed" / "features_daily.parquet")
    new = new[new.source.astype(str) == "us_embassy"]
    days = pd.concat([old, new], ignore_index=True)
    if set(days.location_id) != {STATION}:
        raise SystemExit(f"expected the embassy station {STATION} only, got {sorted(set(days.location_id))}")
    if pd.to_datetime(days.local_date).duplicated().any():
        raise SystemExit("a day is in both the history table and the study-window table")
    return days


def prepare(days: pd.DataFrame, column: str = "pm25", keys: tuple = MAIN_KEYS, steady: bool = False) -> pd.DataFrame:
    """Days with date, y = ln(value) (NaN if not valid) and string matching keys."""
    missing = [k for k in keys if k not in days.columns]
    if missing:
        raise SystemExit(f"matching keys {missing} are not in the table. Fire columns come from the history "
                         "fire build; docs/problem.md Q4M says to wait for them, not to drop the key")
    d = days.copy()
    d["date"] = pd.to_datetime(d.local_date)
    value = d[column].where(d.pm25.notna())
    if (value <= 0).any():
        raise SystemExit(f"{int((value <= 0).sum())} days have PM2.5 <= 0: the logarithm is undefined")
    d["y"] = np.log(value)
    if steady:
        d.loc[d.wind_steadiness < STEADY, "y"] = np.nan  # sensitivity (h): such days are neither side
    for k in keys:
        d[k] = d[k].astype("string")
    return d.sort_values("date").reset_index(drop=True)


# ---- counts (no PM2.5 value is read) ------------------------------------------------------------------
def coverage(st: pd.DataFrame, year: int, special: set, window: int = WINDOW_DAYS,
             new_years: dict = LUNAR_NEW_YEAR) -> dict:
    """Valid Tet days and valid control days on each side of the lunar new year day."""
    start, end, day = tet_period(year, new_years)
    pad = pd.Timedelta(days=window)
    valid = st[st.y.notna()]
    tet = valid[valid.date.between(start, end) & (valid.date != day)]
    ctrl = valid[valid.date.between(start - pad, end + pad) & ~valid.date.isin(special)]
    return {"year": year, "tet_days": len(tet), "before": int((ctrl.date < day).sum()),
            "after": int((ctrl.date > day).sum())}


def choose_years(st: pd.DataFrame, special: set, min_side: int, new_years: dict = LUNAR_NEW_YEAR) -> list:
    """T3."""
    rows = [coverage(st, y, special, new_years=new_years) for y in new_years]
    return [r["year"] for r in rows if r["tet_days"] >= MIN_TET_DAYS and min(r["before"], r["after"]) >= min_side]


def matched_count(st: pd.DataFrame, start: pd.Timestamp, end: pd.Timestamp, drop: tuple, keys: tuple,
                  special: set, window: int = WINDOW_DAYS) -> int:
    """Number of event days rule H2 would match, from the valid flags and keys only."""
    pad = pd.Timedelta(days=window)
    w = st[st.date.between(start - pad, end + pad) & st.y.notna()]
    period = w.date.between(start, end)
    target = w[period & ~w.date.isin([start + pd.Timedelta(days=o) for o in drop])].dropna(subset=list(keys))
    pool = w[~period & ~w.date.isin(special)].dropna(subset=list(keys))
    cols = ["location_id", *keys]
    sizes = pool[cols].value_counts().rename("n").reset_index()
    n = target[cols].merge(sizes, on=cols, how="left")["n"].fillna(0)
    return int((n >= MIN_CONTROLS).sum())


# ---- placebo and pooling ------------------------------------------------------------------------------
def year_placebos(st: pd.DataFrame, year: int, keys: tuple, special: set, needed: int,
                  window: int = WINDOW_DAYS) -> pd.DataFrame:
    """T5 for one year: adjusted, raw and adjusted - raw of every kept placebo period."""
    first, last = placebo_range(year)
    rows = []
    for s in placebo_starts(2 * HALF + 1, special, first, last):
        p = effects(st, s, s + pd.Timedelta(days=2 * HALF), (HALF,), keys, special, window)
        if p is not None and p["matched"] >= max(PLACEBO_SHARE * needed, 1):
            rows.append({"year": year, "start": s, "adj": p["adj"], "raw": p["raw"], "diff": p["adj"] - p["raw"]})
    return pd.DataFrame(rows, columns=["year", "start", "adj", "raw", "diff"])


def pooled_draws(per_year: list, draws: int = DRAWS, seed: int = SEED) -> np.ndarray:
    """Mean over years of one placebo drawn per year, `draws` times."""
    rng = np.random.default_rng(seed)
    return np.mean([rng.choice(np.asarray(a, float), size=draws) for a in per_year], axis=0)


def pooled_interval(estimate: float, per_year: list, draws: int = DRAWS, seed: int = SEED) -> tuple:
    """T5 interval on the log scale."""
    q_low, q_high = np.quantile(pooled_draws(per_year, draws, seed), [0.025, 0.975])
    return estimate - q_high, estimate - q_low


def detectable(per_year: list, draws: int = DRAWS, seed: int = SEED) -> dict:
    """The pooled effect must be below q2.5 for the upper end of its CI to be below 0."""
    sims = pooled_draws(per_year, draws, seed)
    q_low, q_mid, q_high = np.quantile(sims, [0.025, 0.5, 0.975])
    return {"q2_5_pct": pct(q_low), "median_pct": pct(q_mid), "q97_5_pct": pct(q_high),
            "smallest_detectable_drop_pct": -pct(q_low)}


def verdict(low: float, high: float, effect: float) -> str:
    """T6."""
    return V.from_interval(effect, low, high, direction=-1)


# ---- variants ------------------------------------------------------------------------------------------
def variants(primary: list, partial: list) -> list:
    """(name, years, keys, window, column, steady) in the order of docs/problem.md Q4M."""
    main = (MAIN_KEYS, WINDOW_DAYS, "pm25", False)
    return [("main", primary, *main),
            ("a_unseen_years", [y for y in primary if y in (2017, 2019, 2020)], *main),
            ("b_without_2020", [y for y in primary if y != 2020], *main),
            ("c_without_2025", [y for y in primary if y != 2025], *main),
            ("d_with_partial_years", sorted(primary + partial), *main),
            ("e_window_21", primary, MAIN_KEYS, 21, "pm25", False),
            ("f_no_fire_key", primary, NO_FIRE_KEYS, WINDOW_DAYS, "pm25", False),
            ("g_qc_ok", primary, MAIN_KEYS, WINDOW_DAYS, "pm25_ok", False),
            ("h_steady_wind", primary, MAIN_KEYS, WINDOW_DAYS, "pm25", True)]


def selected_years(days: pd.DataFrame, special: set, new_years: dict = LUNAR_NEW_YEAR,
                   primary_expected=REGISTERED_PRIMARY, partial_expected=REGISTERED_PARTIAL) -> tuple:
    st = prepare(days, keys=())
    primary = choose_years(st, special, MIN_SIDE, new_years)
    partial = [y for y in choose_years(st, special, MIN_SIDE_PARTIAL, new_years) if y not in primary]
    if tuple(primary) != tuple(primary_expected) or tuple(partial) != tuple(partial_expected):
        raise SystemExit(f"years {primary} / {partial} differ from the registered {primary_expected} / "
                         f"{partial_expected}: the data changed since docs/problem.md Q4M was written")
    return primary, partial, pd.DataFrame([coverage(st, y, special, new_years=new_years) for y in new_years])


def placebo_sets(st: pd.DataFrame, years: list, keys: tuple, window: int, special: set,
                 new_years: dict = LUNAR_NEW_YEAR) -> dict:
    """year -> (number of matched Tet days from counts only, placebo frame)."""
    out = {}
    for year in years:
        start, end, _ = tet_period(year, new_years)
        needed = matched_count(st, start, end, (HALF,), keys, special, window)
        out[year] = (needed, year_placebos(st, year, keys, special, needed, window) if needed else None)
    return out


def precision(days: pd.DataFrame, new_years: dict = LUNAR_NEW_YEAR, draws: int = DRAWS, **expected) -> dict:
    """Step 1: the main variant's placebos only. No Tet period is compared with its controls."""
    special = special_days(new_years)
    primary, partial, cover = selected_years(days, special, new_years, **expected)
    st = prepare(days)
    sets = placebo_sets(st, primary, MAIN_KEYS, WINDOW_DAYS, special, new_years)
    rows = []
    for year, (needed, plac) in sets.items():
        n = 0 if plac is None else len(plac)
        rows.append({"year": year, "matched_tet_days": needed, "placebos": n})
        if needed == 0 or n < MIN_YEAR_PLACEBOS:
            raise SystemExit(f"{year}: {needed} matched Tet days, {n} placebos (need >= {MIN_YEAR_PLACEBOS})")
    per_year = [sets[y][1].adj.to_numpy() for y in primary]
    summary = pd.DataFrame(rows).assign(**detectable(per_year, draws))
    placebo = pd.concat([sets[y][1] for y in primary], ignore_index=True)
    return {"precision": summary, "coverage": cover, "placebo": placebo}


def analyse(days: pd.DataFrame, saved_precision: pd.DataFrame, new_years: dict = LUNAR_NEW_YEAR,
            draws: int = DRAWS, **expected) -> dict:
    """Step 2. Stops if the main placebos differ from the precision step that was logged."""
    special = special_days(new_years)
    primary, partial, cover = selected_years(days, special, new_years, **expected)
    check = precision(days, new_years, draws, **expected)["precision"]
    cols = ["year", "matched_tet_days", "placebos", "smallest_detectable_drop_pct"]
    if not np.allclose(check[cols].to_numpy(float), saved_precision[cols].to_numpy(float)):
        raise SystemExit("the placebo distribution differs from reports/q4m/precision.csv: rerun "
                         "`aqp analysis q4m-precision` and log the new numbers first")
    year_rows, tests, main_placebo = [], [], None
    for name, years, keys, window, column, steady in variants(primary, partial):
        st = prepare(days, column, keys, steady)
        sets = placebo_sets(st, years, keys, window, special, new_years)
        adj, raw, per_adj, per_diff, note = [], [], [], [], ""
        for year in years:
            start, end, _ = tet_period(year, new_years)
            real = effects(st, start, end, (HALF,), keys, special, window)
            plac = sets[year][1]
            n = 0 if plac is None else len(plac)
            matched = 0 if real is None else real["matched"]
            year_rows.append({"variant": name, "year": year, "matched": matched, "placebos": n,
                              "effect": pct(real["adj"]) if matched else np.nan,
                              "raw_effect": pct(real["raw"]) if matched else np.nan})
            if matched == 0 or n < MIN_YEAR_PLACEBOS:
                if name == "main":
                    raise SystemExit(f"main variant, {year}: {matched} matched days, {n} placebos")
                note = f"too few matches or placebos in {year}"
                continue
            adj.append(real["adj"])
            raw.append(real["raw"])
            per_adj.append(plac.adj.to_numpy())
            per_diff.append(plac["diff"].to_numpy())
        if name == "main":
            main_placebo = pd.concat([sets[y][1] for y in years], ignore_index=True)
        if note or not adj:
            tests.append({"variant": name, "years": " ".join(map(str, years)), "note": note or "no year"})
            continue
        est, diff = float(np.mean(adj)), float(np.mean(adj) - np.mean(raw))
        lo, hi = pooled_interval(est, per_adj, draws)
        dlo, dhi = pooled_interval(diff, per_diff, draws)
        tests.append({"variant": name, "years": " ".join(map(str, years)), "effect": pct(est), "ci_low": pct(lo),
                      "ci_high": pct(hi), "raw_effect": pct(float(np.mean(raw))), "diff": diff, "diff_ci_low": dlo,
                      "diff_ci_high": dhi, "verdict": verdict(lo, hi, est), "note": ""})
    return {"tests": pd.DataFrame(tests), "years": pd.DataFrame(year_rows), "coverage": cover,
            "placebo": main_placebo}


# ---- report --------------------------------------------------------------------------------------------
def _table(df: pd.DataFrame) -> str:
    def cell(v):
        return "—" if pd.isna(v) else f"{v:.2f}" if isinstance(v, float) else str(v)
    rows = [" | ".join(df.columns), " | ".join("---" for _ in df.columns)]
    rows += [" | ".join(cell(v) for v in r) for r in df.itertuples(index=False)]
    return "\n".join(f"| {r} |" for r in rows)


def report(res: dict, prec: pd.DataFrame) -> str:
    return f"""# Q4M: Tết nhiều năm ở trạm Đại sứ quán

> File **sinh tự động** bởi `src/aqp/analysis/q4m_tet_years.py`; đừng sửa tay. Cách tính chốt trong `docs/problem.md` mục 2.1 ("Q4M") trước khi xem PM2.5 của 2016–2022. Đây là phân tích **làm sau Q4**, không thay phán quyết của Q4.

Một trạm (Đại sứ quán), nên kết quả nói về khu vực quanh trạm, không phải cả Hà Nội. Kỳ Tết = mùng 1 ± {HALF} ngày, bỏ mùng 1. `effect` = PM2.5 kỳ Tết so với ngày thường cùng nhóm thời tiết và mức cháy (%), trung bình các năm, mỗi năm trọng số bằng nhau. CI 95 % bằng placebo theo thời gian, {DRAWS:,} lần rút.

## 1. Độ chính xác (bước 1, tính trước khi xem kỳ Tết)

{_table(prec)}

## 2. Kết quả

Phán quyết đã đăng ký là dòng `main`. `diff` = (sau ghép − so thô) trên thang log, như Q4(b).

{V.LEGEND}
{_table(res["tests"])}

{V.direction_lines(V.direction_check(res["tests"].assign(test="effect"), ["test"], "effect", "ci_low", "ci_high"), ["test"])}
Cận dưới của CI phương án chính cho biết mức **giảm lớn nhất** còn phù hợp với dữ liệu.

## 3. Từng năm (chỉ mô tả)

{_table(res["years"])}

## 4. Giới hạn khi đọc

- **Một trạm.** QC dữ liệu cũ yếu hơn khung nghiên cứu (data card 5.26).
- **Năm 2024, 2025 đã từng được xem** (Q1 calendar, Q4); sensitivity (a) chỉ dùng các năm chưa xem.
- **Kỳ Tết cố định ± {HALF} ngày**, không theo lịch nghỉ chính thức từng năm; ngày nghỉ chính thức ngoài khoảng này có thể lọt vào ngày đối chứng.
- **CI giả định sai số giữa các năm độc lập.**
- **Ghép theo nhóm thô** (2 mức): các năm có thể vẫn lệch trong cùng nhóm, như Q4 đã thấy.
"""


def run_precision(root: Path) -> None:
    res = precision(load(root))
    out = REPORTS_DIR / OUT
    out.mkdir(parents=True, exist_ok=True)
    res["precision"].round(4).to_csv(out / "precision.csv", index=False, lineterminator="\n")
    res["coverage"].to_csv(out / "coverage.csv", index=False, lineterminator="\n")
    print(res["precision"].round(2).to_string(index=False))


def run(root: Path) -> None:
    path = REPORTS_DIR / OUT / "precision.csv"
    if not path.exists():
        raise SystemExit("run `aqp analysis q4m-precision` first and log its numbers in docs/problem.md")
    prec = pd.read_csv(path)
    res = analyse(load(root), prec)
    out = REPORTS_DIR / OUT
    for name in ("tests", "years", "coverage", "placebo"):
        df = res[name]
        num = df.select_dtypes("number").columns
        df.assign(**{c: df[c].round(4) for c in num}).to_csv(out / f"{name}.csv", index=False, lineterminator="\n")
    (REPORTS_DIR / "q4m_tet_years.md").write_text(report(res, prec), encoding="utf-8", newline="\n")
    print(res["tests"].round(2).to_string(index=False))
