"""Are the missing days of a single station tied to the pollution level of those days?

Method fixed in docs/problem.md 2.1 ("station gaps") before this module was first run. Q1 (rule E3) covers
the days on which the whole network is missing; this module covers the gaps of one station at a time.

Reads   <data>/processed/daily.parquet, hourly_qc.parquet (core tier)
Writes  reports/missingness/{precision, tests, coverage, by_station, by_gap_length}.csv
        reports/missingness.md   readable report (generated, do not edit)

Rules
  G1 present    a station day is present when it has a valid daily value (qc != invalid). span: from the first
                to the last present day of the station inside the main period.
  G2 others     for station A, without A: ln(daily value) = station effect + day effect (least squares).
                r(day) = day effect; no r on a day with fewer than MIN_OTHERS other stations.
  G3 statistic  a station-month cell counts with >= MIN_CELL missing and >= MIN_CELL present days that have r.
                delta = mean r(missing) - mean r(present); DELTA = mean of delta weighted by missing days.
                Reported as exp(DELTA) - 1 in percent: positive = the others are dirtier on the missing days.
  G4 interval   circular block bootstrap of calendar days, the same days for every station; r is not refitted.
  G5 precision  the present/missing pattern (and its span) shifted around the calendar by every k in SHIFTS:
                how much DELTA varies when the gaps are not tied to their own days.
  G6 reading    see reading().

CLI: aqp profile missingness
"""
from pathlib import Path

import numpy as np
import pandas as pd

from aqp.analysis.q1_cycles import CALENDAR
from aqp.analysis.stats import BLOCK_DAYS, REPS, SEED, bootstrap_ci
from aqp.config import MAIN_END, MAIN_START, REPORTS_DIR
from aqp.profiling.capture import table as capture_table

MIN_OTHERS = 3
MIN_CELL = 3
MARGIN = 10.0  # percent; judgement, not a standard
SHIFTS = range(30, 337)
SHORT_RUN, LONG_RUN = 2, 7
VARIANTS = ("main", "embassy_reference", "whole_period", "core_targets", "qc_ok")


def wide_values(daily: pd.DataFrame, source: str = "hanoi_network", column: str = "value") -> pd.DataFrame:
    """Calendar day x station table of valid daily PM2.5 of the main period."""
    d = daily[(daily.parameter.astype(str) == "pm25") & (daily.source.astype(str) == source)
              & daily.date.isin(CALENDAR)].dropna(subset=[column])
    return d.pivot(index="date", columns="location_id", values=column).reindex(CALENDAR)


def day_effects(log_values: np.ndarray, min_stations: int = MIN_OTHERS) -> np.ndarray:
    """G2 on a days x stations matrix (NaN = missing) -> day effect per day, NaN with too few stations."""
    enough = (~np.isnan(log_values)).sum(axis=1) >= min_stations
    used = log_values[enough]
    used = used[:, (~np.isnan(used)).any(axis=0)]
    day, station = np.nonzero(~np.isnan(used))
    n_days, n_stations = used.shape
    x = np.zeros((len(day), n_days + n_stations - 1))
    x[np.arange(len(day)), day] = 1.0
    other = station > 0  # the first station is the reference level
    x[np.flatnonzero(other), n_days + station[other] - 1] = 1.0
    coef, _, rank, _ = np.linalg.lstsq(x, used[day, station], rcond=None)
    if rank < x.shape[1]:
        raise SystemExit("station and day effects are not identified: the stations do not overlap")
    out = np.full(len(log_values), np.nan)
    out[enough] = coef[:n_days]
    return out


def references(wide: pd.DataFrame, targets: list, embassy: pd.Series | None = None) -> np.ndarray:
    """days x targets matrix of r. With `embassy` given, r is ln(embassy value) for every target."""
    if embassy is not None:
        return np.repeat(np.log(embassy.to_numpy(dtype=float))[:, None], len(targets), axis=1)
    logs = np.log(wide.where(wide > 0))
    return np.column_stack([day_effects(logs.drop(columns=a).to_numpy(dtype=float)) for a in targets])


def masks(wide: pd.DataFrame, targets: list, whole_period: bool = False) -> tuple:
    """G1 -> (present, active) boolean days x targets matrices."""
    present = wide[targets].notna().to_numpy()
    if whole_period:
        return present, np.ones_like(present)
    after_first = np.maximum.accumulate(present, axis=0)
    before_last = np.maximum.accumulate(present[::-1], axis=0)[::-1]
    return present, after_first & before_last


def month_codes() -> np.ndarray:
    return CALENDAR.strftime("%Y%m").astype(int).to_numpy()


def cells(r: np.ndarray, missing: np.ndarray, have: np.ndarray, month: np.ndarray, eligible=None,
          minimum: int = MIN_CELL) -> tuple:
    """-> (delta, weight, keys) over station-month cells. `eligible` limits to given keys with >= 1 day each."""
    delta, weight, keys = [], [], []
    for m in np.unique(month):
        inside = (month == m)[:, None] & ~np.isnan(r)
        miss, here = missing & inside, have & inside
        n_miss, n_here = miss.sum(axis=0), here.sum(axis=0)
        for j in np.flatnonzero((n_miss >= minimum) & (n_here >= minimum)):
            if eligible is not None and (int(m), int(j)) not in eligible:
                continue
            delta.append(r[miss[:, j], j].mean() - r[here[:, j], j].mean())
            weight.append(n_miss[j])
            keys.append((int(m), int(j)))
    return np.array(delta), np.array(weight, dtype=float), keys


def pooled(delta: np.ndarray, weight: np.ndarray) -> float:
    return float(np.sum(delta * weight) / np.sum(weight)) if len(delta) else np.nan


def to_percent(x):
    return 100 * (np.exp(x) - 1)


def reading(low: float, high: float, margin: float = MARGIN) -> str:
    """G6, fixed in docs/problem.md before the first run."""
    if low > 0 or high < 0:
        return "sign of non-random gaps"
    if low >= -margin and high <= margin:
        return "no sign found, beyond the margin is hard to reconcile"
    return "inconclusive"


def estimate(r: np.ndarray, present: np.ndarray, active: np.ndarray, month: np.ndarray, reps: int = REPS) -> dict:
    """G3 + G4."""
    missing, have = active & ~present, active & present
    delta, weight, keys = cells(r, missing, have, month)
    eligible = set(keys)

    def stat(r_, missing_, have_, month_):
        d, w, _ = cells(r_, missing_, have_, month_, eligible=eligible, minimum=1)
        return pooled(d, w)

    low, high = bootstrap_ci(stat, [(r, missing, have, month)], reps=reps) if reps else (np.nan, np.nan)
    low, high = to_percent(low), to_percent(high)
    return {"percent": to_percent(pooled(delta, weight)), "ci_low": low, "ci_high": high,
            "stations": len({j for _, j in keys}), "cells": len(keys), "missing_days": int(weight.sum()),
            "reading": reading(low, high) if reps else ""}


def precision(r: np.ndarray, present: np.ndarray, active: np.ndarray, month: np.ndarray, shifts=SHIFTS) -> dict:
    """G5. Does not use the real alignment of gaps and days."""
    out = []
    for k in shifts:
        p, a = np.roll(present, k, axis=0), np.roll(active, k, axis=0)
        delta, weight, _ = cells(r, a & ~p, a & p, month)
        out.append(to_percent(pooled(delta, weight)))
    out = np.array(out)
    out = out[~np.isnan(out)]
    q_low, q_mid, q_high = np.quantile(out, [0.025, 0.5, 0.975])
    return {"shifts": len(out), "q2_5": q_low, "median": q_mid, "q97_5": q_high}


def gap_runs(missing: np.ndarray) -> np.ndarray:
    """Length of the run of missing days each day belongs to (0 on days that are not missing)."""
    out = np.zeros(missing.shape, dtype=int)
    for j in range(missing.shape[1]):
        start = None
        for i, flag in enumerate(np.append(missing[:, j], False)):
            if flag and start is None:
                start = i
            elif not flag and start is not None:
                out[start:i, j] = i - start
                start = None
    return out


def by_gap_length(r, present, active, month) -> list:
    """Descriptive: DELTA of the short and of the long gaps, each against the same present days."""
    missing, have = active & ~present, active & present
    runs = gap_runs(missing)
    rows = []
    for name, subset in (("short_gaps", missing & (runs <= SHORT_RUN)), ("long_gaps", missing & (runs >= LONG_RUN))):
        delta, weight, keys = cells(r, subset, have, month)
        rows.append({"group": name, "percent": to_percent(pooled(delta, weight)), "cells": len(keys),
                     "missing_days": int(weight.sum())})
    return rows


def by_station(r, present, active, month, targets) -> pd.DataFrame:
    """Descriptive: one delta per station."""
    delta, weight, keys = cells(r, active & ~present, active & present, month)
    rows = []
    for j, station in enumerate(targets):
        pick = np.array([k[1] == j for k in keys], dtype=bool)
        if pick.any():
            rows.append({"location_id": station, "percent": to_percent(pooled(delta[pick], weight[pick])),
                         "cells": int(pick.sum()), "missing_days": int(weight[pick].sum()),
                         "present_days": int(present[:, j].sum())})
    return pd.DataFrame(rows)


def coverage(r, present, active, month) -> pd.DataFrame:
    """Descriptive: how many of the missing station-days enter DELTA, and why the others do not."""
    missing = active & ~present
    used = int(cells(r, missing, active & present, month)[1].sum())
    no_r = int((missing & np.isnan(r)).sum())
    total = int(missing.sum())
    return pd.DataFrame([{"missing_station_days": total, "without_reference": no_r,
                          "in_cells_too_small": total - no_r - used, "used": used}])


def prepare(daily: pd.DataFrame, core: set, variant: str) -> tuple:
    """-> (r, present, active, targets) of one variant."""
    column = "value_ok" if variant == "qc_ok" else "value"
    wide = wide_values(daily, column=column)
    targets = [s for s in wide if wide[s].notna().any() and (variant != "core_targets" or s in core)]
    embassy = None
    if variant == "embassy_reference":
        e = wide_values(daily, source="us_embassy")
        if e.shape[1] != 1:
            raise SystemExit(f"expected one embassy station, found {e.shape[1]}")
        embassy = e.iloc[:, 0]
    r = references(wide, targets, embassy)
    present, active = masks(wide, targets, whole_period=variant == "whole_period")
    return r, present, active, targets


def analyse(daily: pd.DataFrame, core: set, reps: int = REPS) -> dict:
    month = month_codes()
    tests, accuracy, extra = [], [], {}
    for variant in VARIANTS:
        r, present, active, targets = prepare(daily, core, variant)
        accuracy.append({"variant": variant} | precision(r, present, active, month))
        tests.append({"variant": variant} | estimate(r, present, active, month, reps))
        if variant == "main":
            extra["coverage"] = coverage(r, present, active, month)
            extra["by_station"] = by_station(r, present, active, month, targets)
            extra["by_gap_length"] = pd.DataFrame(by_gap_length(r, present, active, month))
    return {"precision": pd.DataFrame(accuracy), "tests": pd.DataFrame(tests)} | extra


def _table(df: pd.DataFrame) -> str:
    def cell(v):
        return "—" if pd.isna(v) else f"{v:.1f}" if isinstance(v, float) else str(v)

    rows = [" | ".join(df.columns), " | ".join("---" for _ in df.columns)]
    rows += [" | ".join(cell(v) for v in row) for row in df.itertuples(index=False)]
    return "\n".join(f"| {x} |" for x in rows)


def report(res: dict) -> str:
    return f"""# Chỗ trống theo từng trạm có gắn với mức ô nhiễm không

> File **sinh tự động** bởi `src/aqp/profiling/missingness.py` (`aqp profile missingness`); đừng sửa tay. Cách tính và cách đọc được chốt trong `docs/problem.md` mục 2.1 trước khi chạy.

Giai đoạn chính, mạng Hà Nội, trạm-ngày. `percent` = mức PM2.5 chung của các trạm **khác** vào những ngày một trạm thiếu dữ liệu cao hơn bao nhiêu % so với những ngày trạm đó có dữ liệu, trong cùng tháng. CI 95 % bằng block bootstrap: khối {BLOCK_DAYS} ngày, {REPS:,} lần, seed {SEED}.

## 1. Độ chính xác (không dùng cách căn thật giữa chỗ trống và ngày)

Dịch vòng mẫu thiếu/có đi từ {SHIFTS.start} đến {SHIFTS.stop - 1} ngày rồi tính lại. `q2_5`–`q97_5` là khoảng dao động (%) của thống kê khi chỗ trống không gắn với đúng ngày của nó. Các lần dịch trùng nhau phần lớn dữ liệu, nên đây không phải từng ấy mẫu độc lập.

{_table(res["precision"])}

## 2. Kết quả

Biên đáng kể ±{MARGIN:.0f} % (phán đoán). Phán quyết đã đăng ký là dòng `main`; các dòng khác là sensitivity.

{_table(res["tests"])}

## 3. Mô tả kèm theo (không kiểm định)

Độ phủ của phương án chính (bảng này thêm **sau** khi đã thấy kết quả; không đổi phép tính nào). `without_reference`: ngày có dưới {MIN_OTHERS} trạm khác; `in_cells_too_small`: trạm-tháng không đủ {MIN_CELL} ngày mỗi loại.

{_table(res["coverage"])}

Theo độ dài chỗ trống (ngắn: chuỗi thiếu ≤ {SHORT_RUN} ngày liền; dài: ≥ {LONG_RUN} ngày):

{_table(res["by_gap_length"])}

Theo trạm (không có CI; ít ngày nên dao động mạnh):

{_table(res["by_station"])}

## 4. Giới hạn khi đọc

- **Không kiểm được** chỗ trống gắn với ô nhiễm **riêng tại trạm** bị thiếu mà các trạm khác không thấy.
- **Không gồm** ngày cả mạng mất dữ liệu: xem mục "kiểm MNAR" của `reports/q1_cycles.md`.
- **Không gồm** giờ thiếu bên trong một ngày hợp lệ.
- "Không thấy dấu hiệu" không chứng minh dữ liệu thiếu hoàn toàn ngẫu nhiên (MCAR).
- CI không gồm độ bất định của việc khớp hiệu ứng trạm và ngày.
- Chỉ trạm-tháng có cả ngày thiếu lẫn ngày có (mỗi loại ≥ {MIN_CELL}) đóng góp; trạm thiếu trọn tháng không được xét.
"""


def load_inputs(root: Path) -> tuple:
    daily = pd.read_parquet(root / "processed" / "daily.parquet")
    qc = pd.read_parquet(root / "processed" / "hourly_qc.parquet")
    tiers = capture_table(qc, MAIN_START, MAIN_END)
    core = set(tiers[(tiers.parameter.astype(str) == "pm25") & (tiers.tier == "core")
                     & (tiers.source.astype(str) == "hanoi_network")].location_id)
    return daily, core


def run(root: Path) -> None:
    daily, core = load_inputs(root)
    res = analyse(daily, core)
    out = REPORTS_DIR / "missingness"
    out.mkdir(parents=True, exist_ok=True)
    for name, df in res.items():
        df.round(3).to_csv(out / f"{name}.csv", index=False, lineterminator="\n")
    (REPORTS_DIR / "missingness.md").write_text(report(res), encoding="utf-8", newline="\n")
    print(res["precision"].round(2).to_string(index=False))
    print(res["tests"].round(2).to_string(index=False))
    print(res["by_gap_length"].round(2).to_string(index=False))
