"""Q3 (lean): does Hanoi PM2.5 rise in the hours and days after more fires are detected upwind?

Method fixed in docs/problem.md 2.1 ("Q3") before any fire-PM2.5 relation was computed.

Reads   <data>/processed/features_hourly.parquet, hourly_qc.parquet (core tier)
Writes  reports/q3/tests.csv      one row per source x region x variant x fire series
        reports/q3/ccf.csv        r(L) for L = 0..72 h with the pointwise 2.5-97.5 % band of the shuffled null
        reports/q3_fires.md       readable report (generated, do not edit)
        reports/figures/q3_ccf.png

Rules
  F1 series     y = ln city hourly PM2.5 (Q1 rule Y1; hours <= 0 left out); x = ln(1 + fires_<area>_up_24h),
                NaN where fire_missing. Local clock. Main: north_mountains 1 Feb - 30 Apr 2024, rrd 1 Oct -
                31 Dec 2024; secondary: rrd June 2024.
  F2 anomalies  per season-year: y minus its calendar month x hour-of-day mean, x minus its calendar month mean.
  F3 statistic  r(L) = Pearson correlation of x(t - L) and y(t), L = 0..MAX_LAG, t and t - L in the same
                season-year (pooled over season-years). r_max = max r(L) at lag L*.
  F4 null       the hour axis of each season-year is cut into consecutive blocks of BLOCK_H hours; the blocks
                of x are permuted (y fixed), REPS times. threshold = q95 of max_L r(L) under the null;
                p = (1 + #null >= r_max) / (1 + REPS).
  F5 verdict    supported if r_max > threshold, else not supported (one-sided: never contradicted).
  F6 direction  the same with x_other = ln(1 + fires_<area>_24h - fires_<area>_up_24h), fires of the area that
                are NOT upwind (negative control). Reading only, no extra test.
  F7 variants   core tier, qc == ok, r300 (fires_r300_up_24h), all_years (every season-year of the study window
                with >= MIN_DAYS days with a value). Compared on r(L*) at the main variant's L*, with the
                interval [r - q97.5, r - q2.5] of r(L*) under the same null.

CLI: aqp analysis q3
"""
from pathlib import Path

import numpy as np
import pandas as pd

from aqp.analysis import verdicts as V
from aqp.analysis.q1_cycles import city_hourly
from aqp.analysis.stats import REPS, SEED
from aqp.config import MAIN_END, MAIN_START, REPORTS_DIR, STUDY_END, STUDY_START
from aqp.profiling.capture import table as capture_table

MAX_LAG, BLOCK_H, MIN_DAYS = 72, 168, 30
LAGS = np.arange(MAX_LAG + 1)
SEASON_MONTHS = {"north_mountains": (2, 4), "rrd": (10, 12)}
MAIN = {"north_mountains": ("2024-02-01", "2024-05-01"), "rrd": ("2024-10-01", "2025-01-01")}
SECONDARY = {"rrd_june": ("rrd", "2024-06-01", "2024-07-01")}
SOURCES = ("hanoi_network", "us_embassy")
REGION_VI = {"north_mountains": "Miền núi phía Bắc (2–4/2024)", "rrd": "Đồng bằng sông Hồng (10–12/2024)",
             "rrd_june": "Đồng bằng sông Hồng, tháng 6/2024 (phụ)"}
KEEP = {"main": lambda q: q != "invalid", "qc_ok": lambda q: q == "ok"}


# ---- F1-F2: series --------------------------------------------------------------------------------------------
def segment(y: pd.Series, x: pd.Series, start, end) -> tuple:
    """F2 on one season-year: anomaly arrays (x, y) on the full hourly calendar [start, end)."""
    idx = pd.date_range(start, end, freq="h", inclusive="left")
    yy, xx = y.reindex(idx), x.reindex(idx)
    yy = yy - yy.groupby([idx.month, idx.hour]).transform("mean")
    xx = xx - xx.groupby(idx.month).transform("mean")
    return xx.to_numpy(float), yy.to_numpy(float)


def season_years(area: str) -> list:
    """F7 all_years: (start, end) of every season of the area inside the study window."""
    first, last = SEASON_MONTHS[area]
    lo, hi = pd.Timestamp(STUDY_START.date()), pd.Timestamp(STUDY_END.date())
    out = []
    for year in range(lo.year, hi.year + 1):
        a, b = pd.Timestamp(year, first, 1), pd.Timestamp(year, last, 1) + pd.offsets.MonthBegin(1)
        a, b = max(a, lo), min(b, hi)
        if a < b:
            out.append((a, b))
    return out


# ---- F3-F4: correlation and null ------------------------------------------------------------------------------
def _sums(x: np.ndarray, y: np.ndarray) -> np.ndarray:
    """Per lag: n, sum a, sum b, sum aa, sum bb, sum ab of the pairs (x[t - L], y[t])."""
    out = np.zeros((len(LAGS), 6))
    n = len(x)
    for i, lag in enumerate(LAGS):
        if lag >= n:
            continue
        a, b = x[: n - lag], y[lag:]
        ok = ~(np.isnan(a) | np.isnan(b))
        a, b = a[ok], b[ok]
        out[i] = (len(a), a.sum(), b.sum(), (a * a).sum(), (b * b).sum(), (a * b).sum())
    return out


def ccf(segments: list) -> np.ndarray:
    """F3: r(L) pooled over the segments [(x, y), ...]."""
    s = sum(_sums(x, y) for x, y in segments)
    n, sa, sb, saa, sbb, sab = s.T
    with np.errstate(invalid="ignore", divide="ignore"):
        return (n * sab - sa * sb) / np.sqrt((n * saa - sa ** 2) * (n * sbb - sb ** 2))


def shuffle_blocks(x: np.ndarray, rng: np.random.Generator, block: int = BLOCK_H) -> np.ndarray:
    """F4: x with its consecutive blocks in random order (the last block may be shorter)."""
    blocks = [np.arange(i, min(i + block, len(x))) for i in range(0, len(x), block)]
    return x[np.concatenate([blocks[k] for k in rng.permutation(len(blocks))])]


def null(segments: list, reps: int = REPS, seed: int = SEED) -> np.ndarray:
    """F4: reps x lags matrix of r(L) with x block-shuffled inside each segment."""
    rng = np.random.default_rng(seed)
    return np.array([ccf([(shuffle_blocks(x, rng), y) for x, y in segments]) for _ in range(reps)])


def evaluate(segments: list, ref_lag: int | None = None, reps: int = REPS) -> dict:
    """F3-F5 (+ F7 interval at ref_lag, default the own L*)."""
    r = ccf(segments)
    if not np.isfinite(r).any():
        return {"r": r, "band": None, "row": {"r_max": np.nan}}
    nl = null(segments, reps)
    lag = int(np.nanargmax(r))
    ref = lag if ref_lag is None else ref_lag
    mx = np.nanmax(nl, axis=1)
    thr = float(np.quantile(mx, 0.95))
    at = nl[:, ref]
    n_pairs = int(sum(_sums(x, y)[ref, 0] for x, y in segments))
    row = {"r_max": float(r[lag]), "lag_max": lag, "threshold": thr,
           "p_perm": (1 + int((mx >= r[lag]).sum())) / (1 + reps),
           "verdict": V.SUPPORTED if r[lag] > thr else V.NOT_SUPPORTED,
           "ref_lag": ref, "r_ref": float(r[ref]), "ci_low": float(r[ref] - np.quantile(at, 0.975)),
           "ci_high": float(r[ref] - np.quantile(at, 0.025)), "hours": n_pairs,
           "days": int(sum(len({t // 24 for t in np.flatnonzero(~np.isnan(y))}) for _, y in segments))}
    band = np.quantile(nl, [0.025, 0.975], axis=0)
    return {"r": r, "band": band, "row": row}


# ---- data -----------------------------------------------------------------------------------------------------
def city_series(hours: pd.DataFrame, source: str, keep, stations=None) -> pd.Series:
    """F1: ln city value indexed by local hour start."""
    c = city_hourly(hours, source, keep, stations)
    c = c[c.pm25 > 0]
    return pd.Series(np.log(c.pm25.to_numpy()), index=c.date + pd.to_timedelta(c.local_hour, unit="h")).sort_index()


def fire_series(hours: pd.DataFrame) -> pd.DataFrame:
    """F1/F6: one row per local hour; x columns already ln(1 + count), NaN where fire_missing."""
    cols = [c for c in hours.columns if c.startswith("fires_")]
    f = hours.drop_duplicates("local_time").set_index("local_time")[cols + ["fire_missing"]].sort_index()
    out = pd.DataFrame(index=pd.DatetimeIndex(f.index))
    miss = f.fire_missing.astype(bool).to_numpy()
    for area in ("rrd", "north_mountains", "r300"):
        up, total = f[f"fires_{area}_up_24h"].astype(float), f[f"fires_{area}_24h"].astype(float)
        out[f"{area}_upwind"] = np.where(miss, np.nan, np.log1p(up))
        out[f"{area}_other"] = np.where(miss, np.nan, np.log1p(total - up))
    return out


def _days_with_value(y: pd.Series, a, b) -> int:
    s = y[(y.index >= a) & (y.index < b)]
    return int(s.index.normalize().nunique())


def analyse(hours: pd.DataFrame, core: set, reps: int = REPS) -> dict:
    fires = fire_series(hours)
    tests, curves = [], []
    for source in SOURCES:
        ys = {"main": city_series(hours, source, KEEP["main"]), "qc_ok": city_series(hours, source, KEEP["qc_ok"])}
        if source == "hanoi_network":
            ys["core"] = city_series(hours, source, KEEP["main"], core)
        regions = [(r, r, a, b, "main") for r, (a, b) in MAIN.items()] + \
                  [(name, r, a, b, "secondary") for name, (r, a, b) in SECONDARY.items()]
        for name, area, a, b, role in regions:
            for series in ("upwind", "other"):
                col = f"{area}_{series}"
                main = evaluate([segment(ys["main"], fires[col], a, b)], reps=reps)
                lag = main["row"].get("lag_max")
                runs = {"main": main}
                if role == "main" and series == "upwind" and lag is not None:
                    for v in [k for k in ys if k != "main"]:
                        runs[v] = evaluate([segment(ys[v], fires[col], a, b)], lag, reps)
                    runs["r300"] = evaluate([segment(ys["main"], fires[f"r300_{series}"], a, b)], lag, reps)
                    segs = [segment(ys["main"], fires[col], s, e) for s, e in season_years(area)
                            if _days_with_value(ys["main"], s, e) >= MIN_DAYS]
                    runs["all_years"] = evaluate(segs, lag, reps)
                    runs["all_years"]["row"]["season_years"] = len(segs)
                for variant, res in runs.items():
                    tests.append({"source": source, "region": name, "role": role, "series": series,
                                  "variant": variant, **res["row"]})
                if main["band"] is not None:
                    curves.append(pd.DataFrame({"source": source, "region": name, "series": series, "lag": LAGS,
                                                "r": main["r"], "null_q025": main["band"][0],
                                                "null_q975": main["band"][1]}))
    return {"tests": pd.DataFrame(tests), "ccf": pd.concat(curves, ignore_index=True)}


# ---- F6 reading -----------------------------------------------------------------------------------------------
def reading(tests: pd.DataFrame) -> pd.DataFrame:
    m = tests[tests.variant == "main"].pivot_table(index=["source", "region"], columns="series", values="verdict",
                                                   aggfunc="first")
    def text(up, other):
        if up == V.SUPPORTED and other != V.SUPPORTED:
            return "chỉ điểm cháy đầu gió vượt ngưỡng: khớp với vận chuyển khói"
        if up == V.SUPPORTED:
            return "cả hai vượt ngưỡng: không tách được tín hiệu cháy khỏi mùa hoặc thời tiết chung"
        if other == V.SUPPORTED:
            return ("chỉ điểm cháy **không** ở phía đầu gió vượt ngưỡng: không có bằng chứng vận chuyển khói; "
                    "cháy và PM2.5 cùng tăng vì một yếu tố chung không đi qua hướng gió (ví dụ ngày khô, lặng gió)")
        return "không chuỗi nào vượt ngưỡng: không có bằng chứng vận chuyển khói"
    return pd.DataFrame([{"source": s, "region": r, "upwind": row.upwind, "other": row.other,
                          "reading": text(row.upwind, row.other)} for (s, r), row in m.iterrows()])


# ---- report ---------------------------------------------------------------------------------------------------
def _table(df: pd.DataFrame) -> str:
    def cell(v):
        if isinstance(v, (float, np.floating)):
            return "—" if np.isnan(v) else f"{v:.3f}" if abs(v) < 10 else f"{v:.0f}"
        return str(v)
    rows = [" | ".join(df.columns), " | ".join("---" for _ in df.columns)]
    rows += [" | ".join(cell(v) for v in r) for r in df.itertuples(index=False)]
    return "\n".join(f"| {r} |" for r in rows) + "\n"


LIMITS = """- Tương quan không phải nhân quả. Negative control (điểm cháy không ở phía đầu gió) chỉ loại được phần nhiễu chung theo mùa và thời tiết khô, không loại được mọi confounder.
- Mỗi vùng chỉ có một mùa trong giai đoạn chính (khoảng 13 khối 7 ngày), nên lực kiểm định thấp; "not supported" là không đủ bằng chứng, không phải bằng chứng là cháy không ảnh hưởng.
- "Đầu gió" dùng gió của một ô ERA5 ở trung tâm Hà Nội tại giờ phát hiện (góc 45°, cố định trong bảng feature), không phải quỹ đạo khối khí.
- VIIRS quét khoảng 2 lần mỗi ngày, nên chuỗi 24 giờ là bậc thang; đám cháy nhỏ hoặc dưới mây bị đếm thiếu (nhất là tháng 6).
"""


def report(res: dict) -> str:
    t = res["tests"]
    main = t[(t.variant == "main") & (t.series == "upwind")]
    cols = ["source", "region", "role", "r_max", "lag_max", "threshold", "p_perm", "verdict", "hours", "days"]
    ctrl = t[(t.variant == "main") & (t.series == "other")][cols]
    var = t[(t.series == "upwind") & (t.role == "main")][["source", "region", "variant", "ref_lag", "r_ref", "ci_low",
                                                          "ci_high", "hours"]]
    check = V.direction_check(t[(t.series == "upwind") & (t.role == "main")], ["source", "region"], "r_ref",
                              "ci_low", "ci_high")
    return "\n".join([
        "# Q3 — Đốt sinh khối và PM2.5 (bản gọn)\n",
        "> File **sinh tự động** bởi `src/aqp/analysis/q3_fires.py` (`aqp analysis q3`); đừng sửa tay. "
        "Cách tính: `docs/problem.md` mục 2.1 (\"Q3\"), ghi trước khi tính.\n",
        "**Câu hỏi:** PM2.5 có tăng sau khi số điểm cháy **phía đầu gió** tăng không (trễ 0–72 giờ)? "
        "Chuỗi đã khử trung bình tháng × giờ; null = xáo các khối 7 ngày của chuỗi cháy. **Ngưỡng** = phân vị 95 % "
        "của tương quan lớn nhất qua 73 độ trễ dưới null.\n",
        V.LEGEND,
        "Ở Q3, `supported` theo **quy tắc ngưỡng** đã đăng ký: r_max vượt ngưỡng của null. Khoảng ở mục 3 chỉ dùng "
        "để so dấu giữa các phương án.\n",
        "## 1. Kiểm định (điểm cháy phía đầu gió)\n", _table(main[cols]),
        "## 2. Negative control: điểm cháy cùng vùng nhưng không ở phía đầu gió\n", _table(ctrl),
        "**Cách đọc (đăng ký trước):**\n",
        "\n".join(f"- {r.source} · {r.region}: {r.reading}." for r in reading(t).itertuples()) + "\n",
        "## 3. Sensitivity: r tại độ trễ L* của phương án chính\n",
        "Khoảng = [r − q97,5, r − q2,5] của r(L*) dưới cùng null xáo khối.\n", _table(var),
        V.direction_lines(check, ["source", "region"]),
        "## 4. Giới hạn\n", LIMITS,
        "Hình: `reports/figures/q3_ccf.png` (r theo độ trễ, dải 95 % từng điểm của null).\n",
    ])


def figures(res: dict, folder: Path) -> None:
    try:
        import matplotlib
    except ImportError:
        raise SystemExit('figures need matplotlib: pip install -e ".[analysis]"') from None
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    surface, ink, ink2, grid = "#fcfcfb", "#0b0b0b", "#52514e", "#e1e0d9"
    colors = {"upwind": "#eb6834", "other": "#2a78d6"}
    labels = {"upwind": "Điểm cháy phía đầu gió", "other": "Điểm cháy không ở phía đầu gió (đối chứng)"}
    plt.rcParams.update({"figure.facecolor": surface, "axes.facecolor": surface, "savefig.facecolor": surface,
                         "font.family": ["Segoe UI", "DejaVu Sans"], "text.color": ink, "axes.labelcolor": ink2,
                         "xtick.color": ink2, "ytick.color": ink2, "axes.edgecolor": "#c3c2b7",
                         "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True,
                         "axes.grid.axis": "y", "grid.color": grid, "grid.linewidth": 0.8})
    folder.mkdir(parents=True, exist_ok=True)
    c, t = res["ccf"], res["tests"]
    regions = list(MAIN)
    fig, axes = plt.subplots(len(SOURCES), len(regions), figsize=(11, 6.4), sharex=True, sharey=True)
    for i, source in enumerate(SOURCES):
        for j, region in enumerate(regions):
            ax = axes[i, j]
            for series in ("other", "upwind"):
                g = c[(c.source == source) & (c.region == region) & (c.series == series)]
                if g.empty:
                    continue
                ax.fill_between(g.lag, g.null_q025, g.null_q975, color=colors[series], alpha=0.12, linewidth=0)
                ax.plot(g.lag, g.r, color=colors[series], linewidth=2, label=labels[series])
                thr = t[(t.source == source) & (t.region == region) & (t.series == series) & (t.variant == "main")]
                if series == "upwind" and len(thr):
                    ax.axhline(thr.threshold.iloc[0], color=ink2, linewidth=1, linestyle="--",
                               label="Ngưỡng (q95 của max qua độ trễ)")
            ax.axhline(0, color="#c3c2b7", linewidth=0.8)
            name = "Mạng trạm Hà Nội" if source == "hanoi_network" else "Trạm Đại sứ quán Mỹ"
            ax.set_title(f"{name} · {REGION_VI[region]}", loc="left", fontsize=10)
            ax.set_xticks(range(0, MAX_LAG + 1, 12))
        axes[i, 0].set_ylabel("Tương quan r")
    for ax in axes[-1]:
        ax.set_xlabel("Độ trễ (giờ) của chuỗi cháy so với PM2.5")
    axes[0, 0].legend(frameon=False, fontsize=8, loc="upper right")
    fig.suptitle("PM2.5 giờ và số điểm cháy 24 giờ trước đó (chuỗi đã khử tháng × giờ; dải = 95 % của null xáo khối)",
                 x=0.01, ha="left", fontsize=12)
    fig.tight_layout()
    fig.savefig(folder / "q3_ccf.png", dpi=150)
    plt.close(fig)


def run(root: Path) -> None:
    p = root / "processed"
    cols = ["location_id", "source", "local_time", "local_date", "local_hour", "season", "pm25", "pm25_qc",
            "fire_missing"] + [f"fires_{a}{u}_24h" for a in ("rrd", "north_mountains", "r300") for u in ("", "_up")]
    hours = pd.read_parquet(p / "features_hourly.parquet", columns=cols)
    qc = pd.read_parquet(p / "hourly_qc.parquet")
    qc["utc"] = pd.to_datetime(qc.utc, utc=True)
    tiers = capture_table(qc, MAIN_START, MAIN_END)
    core = set(tiers[(tiers.parameter.astype(str) == "pm25") & (tiers.tier == "core")
                     & (tiers.source.astype(str) == "hanoi_network")].location_id)
    res = analyse(hours, core)
    out = REPORTS_DIR / "q3"
    out.mkdir(parents=True, exist_ok=True)
    res["tests"].round(5).to_csv(out / "tests.csv", index=False, lineterminator="\n")
    res["ccf"].round(5).to_csv(out / "ccf.csv", index=False, lineterminator="\n")
    (REPORTS_DIR / "q3_fires.md").write_text(report(res), encoding="utf-8", newline="\n")
    figures(res, REPORTS_DIR / "figures")
    show = ["source", "region", "series", "variant", "r_max", "lag_max", "threshold", "p_perm", "verdict", "r_ref",
            "ci_low", "ci_high", "hours"]
    print(res["tests"][show].round(3).to_string(index=False))
    print(reading(res["tests"]).to_string(index=False))
