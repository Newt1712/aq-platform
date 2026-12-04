"""AC: during the Q4 periods of lower human activity, do the combustion tracers NO2 and CO actually drop?

A check made AFTER every result; it changes no verdict of Q4 and is not Q5 (no relation between pollutants).
Method fixed in docs/problem.md 2.1 ("AC") before any daily NO2 or CO value was aggregated.

Reads   <data>/processed/features_daily.parquet   station-days: weather keys, fire level, PM2.5 validity (panels)
        <data>/processed/daily.parquet            daily NO2 and CO (value, value_ok)
        <data>/external/events.csv
        reports/q4/matching.csv, reports/q4/weekend.csv   the PM2.5 effects of Q4, shown on the same rows
Writes  reports/activity_check/{matching, weekend}.csv, reports/activity_check.md

Rules
  A1 data      hanoi_network only (the embassy measures no gas). A gas day is valid with >= 18 usable hours
               (daily.parquet D3), joined to the station-day of features_daily; days with a value <= 0 are dropped
               and counted.
  A2 method    the main variant of Q4 unchanged (q4_holidays H1-H4, H6): same special days, the same per-event
               PM2.5 panel (matchability M2), main matching keys, +-WINDOW_DAYS, >= 3 controls, lunar new year day
               left out; placebo interval for the events, weekly block bootstrap for weekends. Only ln PM2.5 is
               replaced by ln NO2 or ln CO.
  A3 reading   per tracer x period: interval below 0 -> "tracer drop measured"; contains 0 -> "no tracer drop
               seen"; above 0 -> "tracer rise". NO2 is the main tracer. Not a hypothesis: not in all_tests.
  A4 variants  main (qc != invalid) and qc_ok (value_ok).

CLI: aqp analysis activity-check
"""
from pathlib import Path

import numpy as np
import pandas as pd

from aqp.analysis import q4_holidays as Q4
from aqp.analysis.stats import REPS
from aqp.config import REPORTS_DIR
from aqp.integrate.features_daily import season_of
from aqp.profiling.matchability import EVENTS, SCHEMES, panel, window_of

SOURCE = "hanoi_network"
TRACERS = ("no2", "co")
MAIN = "no2"
KEYS = SCHEMES["main"]
OUT = "activity_check"
DROP, NONE, RISE = "tracer drop measured", "no tracer drop seen", "tracer rise"


def reading(low: float, high: float) -> str:
    """A3."""
    if np.isnan(low) or np.isnan(high):
        return "no interval"
    return DROP if high < 0 else RISE if low > 0 else NONE


def gas_table(days: pd.DataFrame, daily: pd.DataFrame, tracer: str, column: str = "value") -> tuple:
    """A1 -> (station-days of the network with y = ln tracer, number of valid days dropped for value <= 0)."""
    st = Q4.prepare(days[days.source.astype(str) == SOURCE])
    g = daily[(daily.parameter.astype(str) == tracer) & (daily.source.astype(str) == SOURCE)]
    g = g.assign(date=pd.to_datetime(g.date)).set_index(["location_id", "date"])[column]
    v = pd.Series(g.reindex(pd.MultiIndex.from_frame(st[["location_id", "date"]])).to_numpy(), index=st.index)
    bad = int((v <= 0).sum())
    st["y"] = np.log(v.where(v > 0))
    return st, bad


def event_rows(st: pd.DataFrame, pm: pd.DataFrame, events: pd.DataFrame, special: set) -> list:
    """A2 for Tet 2025 and the 5-day holiday, on each event's PM2.5 panel."""
    rows = []
    for name, share in EVENTS.items():
        event = events[events.event == name].iloc[0]
        length = (event.date_end - event.date_start).days + 1
        seasons = set(season_of(pd.date_range(event.date_start, event.date_end)))
        stations = panel(window_of(pm, event), event, share)
        sub = st[st.location_id.isin(stations)]
        row, _ = Q4.match_event(sub, event, KEYS, special, Q4.dropped_offsets(event),
                                Q4.placebo_starts(length, special), seasons)
        row.pop("_index", None)
        rows.append({"event": name, "panel_stations": len(stations), **row})
    return rows


def analyse(days: pd.DataFrame, daily: pd.DataFrame, events: pd.DataFrame, reps: int = REPS) -> dict:
    special = Q4.special_days(events)
    pm = Q4.prepare(days[days.source.astype(str) == SOURCE])
    matching, weekends = [], []
    for tracer in TRACERS:
        for variant, column in (("main", "value"), ("qc_ok", "value_ok")):
            st, bad = gas_table(days, daily, tracer, column)
            tag = {"tracer": tracer, "variant": variant, "dropped_nonpositive": bad}
            for r in event_rows(st, pm, events, special):
                matching.append({**tag, **r, "reading": reading(r.get("ci_low", np.nan), r.get("ci_high", np.nan))})
            w = Q4.weekend(st, KEYS, special, reps)
            weekends.append({**tag, **w, "reading": reading(w["ci_low"], w["ci_high"])})
    return {"matching": pd.DataFrame(matching), "weekend": pd.DataFrame(weekends)}


# ---- report --------------------------------------------------------------------------------------------
def _table(df: pd.DataFrame) -> str:
    def cell(v):
        return "—" if pd.isna(v) else f"{v:.1f}" if isinstance(v, float) else str(v)
    rows = [" | ".join(df.columns), " | ".join("---" for _ in df.columns)]
    rows += [" | ".join(cell(v) for v in r) for r in df.itertuples(index=False)]
    return "\n".join(f"| {r} |" for r in rows)


def side_by_side(res: dict, q4_matching: pd.DataFrame | None, q4_weekend: pd.DataFrame | None) -> pd.DataFrame:
    """Main variant: tracer effect next to the PM2.5 effect of Q4 on the same panel."""
    m = res["matching"][res["matching"].variant == "main"]
    rows = []
    for r in m.itertuples():
        pm = None
        if q4_matching is not None:
            q = q4_matching[(q4_matching.event == r.event) & (q4_matching.source == SOURCE)
                            & (q4_matching.variant == "main")]
            pm = q.iloc[0] if len(q) else None
        rows.append({"period": Q4.NAMES[r.event], "tracer": r.tracer.upper(), "matched": r.matched,
                     "tracer_effect": r.effect, "ci_low": r.ci_low, "ci_high": r.ci_high, "reading": r.reading,
                     "pm25_effect": np.nan if pm is None else pm.effect,
                     "pm25_ci": "—" if pm is None else f"{pm.ci_low:.1f} … {pm.ci_high:.1f}"})
    for r in res["weekend"][res["weekend"].variant == "main"].itertuples():
        pm = None
        if q4_weekend is not None:
            q = q4_weekend[q4_weekend.source == SOURCE]
            pm = q.iloc[0] if len(q) else None
        rows.append({"period": Q4.NAMES["weekend"], "tracer": r.tracer.upper(), "matched": r.matched,
                     "tracer_effect": r.effect, "ci_low": r.ci_low, "ci_high": r.ci_high, "reading": r.reading,
                     "pm25_effect": np.nan if pm is None else pm.effect,
                     "pm25_ci": "—" if pm is None else f"{pm.ci_low:.1f} … {pm.ci_high:.1f}"})
    return pd.DataFrame(rows)


def report(res: dict, both: pd.DataFrame) -> str:
    m = res["matching"]
    cols = ["tracer", "variant", "event", "panel_stations", "matched", "effect", "ci_low", "ci_high", "raw_effect",
            "placebos", "reading"]
    wk = ["tracer", "variant", "matched", "matched_stations", "effect", "ci_low", "ci_high", "reading"]
    bad = res["weekend"][["tracer", "variant", "dropped_nonpositive"]]
    return f"""# AC: hoạt động có giảm thật không (NO₂, CO trong các đợt của Q4)

> File **sinh tự động** bởi `src/aqp/analysis/activity_check.py`; đừng sửa tay. Cách tính chốt trong `docs/problem.md` mục 2.1 ("AC") trước khi tổng hợp bất kỳ giá trị NO₂, CO nào theo ngày. Kiểm tra **làm sau** mọi kết quả; không đổi phán quyết nào của Q4, không vào `all_tests`.

Mạng Hà Nội (Đại sứ quán không đo khí). Thủ tục đúng như phương án chính của Q4: cùng panel trạm, cùng khóa ghép, ±6 tuần, ≥ 3 ngày đối chứng, bỏ Giao thừa; CI 95 % bằng placebo (Tết, lễ) hoặc block bootstrap tuần (cuối tuần). Chỉ thay ln PM2.5 bằng ln NO₂ hoặc ln CO. `effect` = % thay đổi so với ngày đối chứng cùng nhóm thời tiết và mức cháy. NO₂ là chất chính (giao thông), CO là chất phụ (cũng từ đốt sinh khối).

## 1. Chất chỉ thị cạnh PM2.5 (phương án chính)

`pm25_effect`, `pm25_ci`: kết quả Q4 của mạng Hà Nội (`reports/q4/`), cùng panel, cùng thủ tục.

{_table(both)}

Cách đọc (chốt trước): CI dưới 0 → "{DROP}"; chứa 0 → "{NONE}"; trên 0 → "{RISE}". NO₂ giảm đo được mà PM2.5 không giảm → hoạt động có giảm nhưng PM2.5 không giảm theo tới mức phát hiện được. NO₂ không giảm → ở đợt đó Q4 không kiểm được giả thuyết về giảm hoạt động.

## 2. Tết và lễ, mọi phương án

{_table(m[cols])}

## 3. Cuối tuần, mọi phương án

{_table(res["weekend"][wk])}

Ngày hợp lệ bị bỏ vì giá trị ≤ 0 (ln không xác định):

{_table(bad)}

## 4. Giới hạn khi đọc

- **QC khí yếu hơn QC PM** (data card 5.14).
- **NO₂ cũng phụ thuộc thời tiết và quang hóa**; khóa ghép chỉ có 2 mức gió, 2 mức lớp biên, mưa và mức cháy.
- **Trạm gần đường** thì NO₂ chủ yếu phản ánh giao thông tại chỗ, không phải cả thành phố.
- Đây là kiểm tra điều kiện của thiết kế Q4, không phải kiểm định giả thuyết mới.
"""


def run(root: Path) -> None:
    p = root / "processed"
    days = pd.read_parquet(p / "features_daily.parquet")
    daily = pd.read_parquet(p / "daily.parquet")
    events = pd.read_csv(root / "external" / "events.csv", parse_dates=["date_start", "date_end"])
    res = analyse(days, daily, events)
    q4 = REPORTS_DIR / "q4"
    q4m = pd.read_csv(q4 / "matching.csv") if (q4 / "matching.csv").exists() else None
    q4w = pd.read_csv(q4 / "weekend.csv") if (q4 / "weekend.csv").exists() else None
    both = side_by_side(res, q4m, q4w)
    out = REPORTS_DIR / OUT
    out.mkdir(parents=True, exist_ok=True)
    for name, df in res.items():
        df = df.round({c: 4 for c in df.select_dtypes("number").columns})
        df.to_csv(out / f"{name}.csv", index=False, lineterminator="\n")
    (REPORTS_DIR / f"{OUT}.md").write_text(report(res, both), encoding="utf-8", newline="\n")
    print(both.round(1).to_string(index=False))
