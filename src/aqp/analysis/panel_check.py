"""FP: do Q1 and Q6 depend on which network stations report on a given day?

A sensitivity made AFTER every result; it changes no registered verdict and adds no row to all_tests.
Method fixed in docs/problem.md 2.1 ("FP") before any PM2.5 value was computed this way. Network only.

Reads   <data>/processed/daily.parquet, hourly_qc.parquet (core tier), <data>/external/{events, thresholds}.csv
Writes  reports/panel_check/{tests, station_effects, days}.csv, reports/panel_check.md

Rules
  F1 P1 panel     the core stations only (profiling/capture.py); a city value only on days with >= PANEL_MIN of
                  them; city value = their median.
  F2 P2 adjusted  ln PM2.5 = a(station) + b(day) by least squares (alternating means until the change is below
                  TOL) on every valid network station-day of the main period; mean of a(station) = 0, unweighted.
                  Adjusted value = PM2.5 * exp(-a(station)); city value = median of adjusted values, >= 3 stations.
  F3 P3           P2 on the days of P1.
  F4 tests        the registered Q1 (season S, weekday-weekend D) and Q6 (share above AQG; winter minus each other
                  season at AQG and at 50) with the same code and bootstrap; station effects are not refitted.
  F5 reading      against the main variant: same sign and label -> "does not depend on the stations"; same sign,
                  other label -> "direction holds, certainty changes"; other sign -> "depends on the stations".

CLI: aqp analysis panel-check
"""
from pathlib import Path

import numpy as np
import pandas as pd

from aqp.analysis import q1_cycles as Q1
from aqp.analysis import q6_exceedance as Q6
from aqp.analysis.stats import REPS
from aqp.config import MAIN_END, MAIN_START, REPORTS_DIR
from aqp.integrate.features_daily import season_of
from aqp.profiling.capture import table as capture_table

SOURCE = "hanoi_network"
PANEL_MIN = 6
TOL, MAX_ITER = 1e-10, 10_000
OUT = "panel_check"
SAME, CERTAINTY, DEPENDS = "does not depend on the stations", "direction holds, certainty changes", \
    "depends on the stations"


def network_days(daily: pd.DataFrame) -> pd.DataFrame:
    d = daily[(daily.parameter.astype(str) == "pm25") & (daily.source.astype(str) == SOURCE)]
    d = d.assign(date=pd.to_datetime(d.date)).dropna(subset=["value"])
    return d[d.date.isin(Q1.CALENDAR)][["location_id", "date", "value"]]


def station_effects(d: pd.DataFrame, tol: float = TOL, max_iter: int = MAX_ITER) -> pd.Series:
    """F2: a(station) of ln value = a(station) + b(day), centred to mean 0 over stations."""
    if (d.value <= 0).any():
        raise SystemExit("PM2.5 <= 0: the logarithm is undefined")
    y = np.log(d.value.to_numpy())
    s = d.location_id.to_numpy()
    t = d.date.to_numpy()
    a = pd.Series(0.0, index=np.unique(s))
    for _ in range(max_iter):
        b = pd.Series(y - a.reindex(s).to_numpy()).groupby(t).mean()
        new = pd.Series(y - b.reindex(t).to_numpy()).groupby(s).mean()
        new -= new.mean()
        if np.abs(new - a).max() < tol:
            a = new
            break
        a = new
    else:
        raise SystemExit("station effects did not converge")
    return a.rename("effect")


def city(d: pd.DataFrame, stations=None, min_stations: int = Q1.MIN_STATIONS[SOURCE],
         effects: pd.Series | None = None) -> pd.Series:
    """Median per calendar day of (adjusted) values, NaN with fewer than min_stations."""
    if stations is not None:
        d = d[d.location_id.isin(stations)]
    v = d.value if effects is None else d.value * np.exp(-d.location_id.map(effects))
    g = v.groupby(d.date).agg(["median", "size"])
    return g.loc[g["size"] >= min_stations, "median"].reindex(Q1.CALENDAR)


def variants(daily: pd.DataFrame, core: set) -> tuple:
    d = network_days(daily)
    a = station_effects(d)
    p1 = city(d, core, PANEL_MIN)
    p3 = city(d, core, PANEL_MIN, a).where(p1.notna())
    return {"main": city(d), "P1_core_panel": p1, "P2_station_adjusted": city(d, effects=a),
            "P3_panel_adjusted": p3}, a


def tests(cities: dict, events: pd.DataFrame, thresholds: pd.DataFrame, reps: int = REPS) -> pd.DataFrame:
    """F4: one row per variant x test, with the estimate, CI and the label the registered rule gives."""
    label = Q1.day_labels(events)
    aqg = Q6.who_levels(thresholds)["AQG"]
    rows = []
    for name, c in cities.items():
        for r in (Q1.season_test(c, reps=reps), Q1.week_test(c, label, reps=reps)):
            rows.append({"variant": name, "question": "Q1", "test": r["test"], "estimate": r["difference"],
                         "ci_low": r["ci_low"], "ci_high": r["ci_high"], "verdict": r["verdict"]})
        m = Q6.majority_test(c, aqg, reps)
        rows.append({"variant": name, "question": "Q6", "test": "majority_above_aqg", "estimate": m["share"] - 50,
                     "ci_low": m["ci_low"] - 50, "ci_high": m["ci_high"] - 50, "verdict": m["verdict"]})
        for level, tag in ((aqg, "aqg"), (Q6.SECONDARY_LEVEL, "50")):
            for r in Q6.winter_test(c, level, reps).to_dict("records"):
                rows.append({"variant": name, "question": "Q6", "test": f"winter_minus_{r['other']}_{tag}",
                             "estimate": r["difference"], "ci_low": r["ci_low"], "ci_high": r["ci_high"],
                             "verdict": r["comparison"]})
    return pd.DataFrame(rows)


def reading(t: pd.DataFrame) -> pd.DataFrame:
    """F5."""
    main = t[t.variant == "main"].set_index("test")
    out = []
    for r in t.itertuples():
        m = main.loc[r.test]
        if r.variant == "main":
            out.append("")
        elif np.sign(r.estimate) != np.sign(m.estimate):
            out.append(DEPENDS)
        else:
            out.append(SAME if r.verdict == m.verdict else CERTAINTY)
    return t.assign(reading=out)


def day_counts(cities: dict) -> pd.DataFrame:
    season = pd.Series(season_of(Q1.CALENDAR).to_numpy(), index=Q1.CALENDAR)
    return pd.DataFrame({name: c.notna().groupby(season).sum() for name, c in cities.items()}).rename_axis(
        "season").reset_index()


def analyse(daily: pd.DataFrame, events: pd.DataFrame, thresholds: pd.DataFrame, core: set,
            reps: int = REPS) -> dict:
    cities, a = variants(daily, core)
    return {"tests": reading(tests(cities, events, thresholds, reps)), "days": day_counts(cities),
            "station_effects": a.rename_axis("location_id").reset_index().assign(
                core=lambda x: x.location_id.isin(core), factor=lambda x: np.exp(x.effect))}


# ---- report --------------------------------------------------------------------------------------------
def _table(df: pd.DataFrame) -> str:
    def cell(v):
        return "—" if pd.isna(v) else f"{v:.2f}" if isinstance(v, float) else str(v)
    rows = [" | ".join(map(str, df.columns)), " | ".join("---" for _ in df.columns)]
    rows += [" | ".join(cell(v) for v in r) for r in df.itertuples(index=False)]
    return "\n".join(f"| {r} |" for r in rows)


def report(res: dict, core: set) -> str:
    t = res["tests"]
    wide = t.pivot(index=["question", "test"], columns="variant", values="estimate").reset_index()
    return f"""# FP: Q1, Q6 khi nhóm trạm không đổi theo ngày

> File **sinh tự động** bởi `src/aqp/analysis/panel_check.py`; đừng sửa tay. Cách tính chốt trong `docs/problem.md` mục 2.1 ("FP") trước khi tính. Sensitivity **làm sau** mọi kết quả: không đổi phán quyết đã đăng ký, không vào `all_tests`. Chỉ mạng Hà Nội.

**Core** = trạm hoạt động ≥ 300 ngày trong giai đoạn chính và có ≥ 70 % số giờ của cả giai đoạn dùng được ({len(core)} trạm: {", ".join(map(str, sorted(core)))}).

- `main`: phương án đã đăng ký (trung vị các trạm có số liệu hôm đó, ≥ 3 trạm).
- `P1_core_panel`: chỉ trạm core, chỉ ngày có ≥ {PANEL_MIN} trạm core.
- `P2_station_adjusted`: mọi trạm, sau khi khử hiệu ứng trạm bằng mô hình ln PM2.5 = trạm + ngày.
- `P3_panel_adjusted`: P2 trên các ngày của P1.

## 1. Ước lượng theo phương án

Q1: chênh lệch trung vị, µg/m³. Q6 `majority_above_aqg`: tỷ lệ ngày vượt AQG trừ 50 (điểm %); `winter_minus_*`: chênh lệch tỷ lệ vượt ngưỡng (điểm %).

{_table(wide)}

## 2. Chi tiết và cách đọc

Cách đọc (chốt trước), so với `main`: cùng dấu và cùng nhãn → "{SAME}"; cùng dấu, khác nhãn → "{CERTAINTY}"; khác dấu → "{DEPENDS}".

{_table(t)}

## 3. Số ngày có giá trị theo mùa

{_table(res["days"])}

## 4. Hiệu ứng trạm (P2)

`factor` = exp(hiệu ứng): trạm cao hơn trạm "trung bình" bao nhiêu lần, sau khi đã tính đến ngày đo.

{_table(res["station_effects"].sort_values("effect"))}

## 5. Giới hạn khi đọc

- **CI không gồm độ bất định của hiệu ứng trạm** (không khớp lại trong mỗi lần lặp bootstrap).
- **Mô hình hai chiều giả định hiệu ứng trạm không đổi theo mùa** (trên thang log). Trạm có chênh lệch với các trạm khác lớn hơn vào mùa đông thì vẫn còn một phần ảnh hưởng.
- **Ngưỡng của Q6 so trên giá trị đã khử** ở P2, P3, tức mức của một trạm "trung bình" về vị trí, không phải trung vị của các trạm đo hôm đó.
- **P1 có rất ít ngày vào tháng 2–3/2024** (xem mục 3), nên mùa đông và mùa xuân của P1 chủ yếu là 12/2024–1/2025 và 4–5/2024.
"""


def run(root: Path) -> None:
    p = root / "processed"
    daily = pd.read_parquet(p / "daily.parquet")
    events = pd.read_csv(root / "external" / "events.csv", parse_dates=["date_start", "date_end"])
    thresholds = pd.read_csv(root / "external" / "thresholds.csv")
    qc = pd.read_parquet(p / "hourly_qc.parquet")
    qc["utc"] = pd.to_datetime(qc.utc, utc=True)
    tiers = capture_table(qc, MAIN_START, MAIN_END)
    core = set(tiers[(tiers.parameter.astype(str) == "pm25") & (tiers.tier == "core")
                     & (tiers.source.astype(str) == SOURCE)].location_id)
    res = analyse(daily, events, thresholds, core)
    out = REPORTS_DIR / OUT
    out.mkdir(parents=True, exist_ok=True)
    for name, df in res.items():
        df = df.round({c: 4 for c in df.select_dtypes("number").columns})
        df.to_csv(out / f"{name}.csv", index=False, lineterminator="\n")
    (REPORTS_DIR / f"{OUT}.md").write_text(report(res, core), encoding="utf-8", newline="\n")
    print(res["tests"].round(2).to_string(index=False))
    print(res["days"].to_string(index=False))
