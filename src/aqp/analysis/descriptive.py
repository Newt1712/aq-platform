"""DS: distribution of daily values, Bland-Altman between the two sources, de-seasonalised trend at the embassy.

Descriptive, made AFTER every result; no verdict, not in all_tests. Method fixed in docs/problem.md 2.1 ("DS")
before any number below was computed. The diurnal cycle with CI and the weekday medians are in Q1 part two.

Reads   <data>/processed/daily.parquet (main period), embassy days of q4m_tet_years.load (2016 .. 2025-04)
Writes  reports/descriptive/{distribution, who_bins, bland_altman, trend_months, trend, trend_years}.csv,
        reports/descriptive.md, reports/figures/descriptive_{histogram, bland_altman, trend}.png

Rules
  S1 distribution  city daily values (Q1 rule Y1), main period, per source: quantiles, mean, skewness (raw, ln),
                   days per WHO 24-hour band.
  S2 agreement     days with both sources: d = ln network - ln embassy, m = mean of the two logs; bias = mean d,
                   limits = bias +- 1.96 sd(d), as ratios; proportional bias = OLS slope of d on m. CI of bias and
                   slope by a 7-day block bootstrap of the calendar. Secondary: the same in ug/m3.
  S3 trend         embassy, months with >= MIN_MONTH_DAYS valid days; y = ln(monthly median of daily values);
                   minus the mean y of the same calendar month; Theil-Sen slope per year, as % per year. CI by a
                   circular block bootstrap of the monthly series (blocks of 12 months). Yearly medians for years
                   with >= MIN_YEAR_MONTHS used months.

CLI: aqp analysis descriptive
"""
from pathlib import Path

import numpy as np
import pandas as pd

from aqp.analysis import q1_cycles as Q1
from aqp.analysis import q4m_tet_years as Q4M
from aqp.analysis.q1_extras import WHO_BINS, WHO_LABELS
from aqp.analysis.stats import REPS, bootstrap_ci
from aqp.config import REPORTS_DIR

QUANTILES = (0.05, 0.25, 0.5, 0.75, 0.95)
MIN_MONTH_DAYS, MIN_YEAR_MONTHS, TREND_BLOCK = 15, 6, 12
SOURCES = {"hanoi_network": "Mạng Hà Nội", "us_embassy": "Đại sứ quán"}
COLORS = {"hanoi_network": "#2a78d6", "us_embassy": "#eb6834"}
OUT = "descriptive"


# ---- S1 ------------------------------------------------------------------------------------------------
def _skew(x: np.ndarray) -> float:
    x = x[~np.isnan(x)]
    return float(((x - x.mean()) ** 3).mean() / x.std() ** 3) if len(x) > 2 else np.nan


def distribution(cities: dict) -> tuple:
    rows, bins = [], []
    for source, c in cities.items():
        v = c.dropna().to_numpy()
        rows.append({"source": source, "days": len(v), "mean": v.mean(),
                     **{f"q{int(q * 100)}": float(np.quantile(v, q)) for q in QUANTILES},
                     "skew": _skew(v), "skew_ln": _skew(np.log(v))})
        idx = np.digitize(v, WHO_BINS, right=True)
        for k, label in enumerate(WHO_LABELS):
            n = int((idx == k).sum())
            bins.append({"source": source, "band": label, "days": n, "share": 100 * n / len(v)})
    return pd.DataFrame(rows), pd.DataFrame(bins)


# ---- S2 ------------------------------------------------------------------------------------------------
def _slope(d: np.ndarray, m: np.ndarray) -> float:
    ok = ~np.isnan(d) & ~np.isnan(m)
    return float(np.polyfit(m[ok], d[ok], 1)[0]) if ok.sum() > 2 else np.nan


def _mean(d: np.ndarray, _m: np.ndarray | None = None) -> float:
    d = d[~np.isnan(d)]
    return float(d.mean()) if len(d) else np.nan


def bland_altman(net: pd.Series, emb: pd.Series, reps: int = REPS) -> tuple:
    """S2 -> (summary rows, the paired days)."""
    both = net.notna() & emb.notna() & (net > 0) & (emb > 0)
    pairs = pd.DataFrame({"network": net, "embassy": emb})
    pairs["d_log"] = np.where(both, np.log(net) - np.log(emb), np.nan)
    pairs["m_log"] = np.where(both, (np.log(net) + np.log(emb)) / 2, np.nan)
    pairs["d"] = np.where(both, net - emb, np.nan)
    pairs["m"] = np.where(both, (net + emb) / 2, np.nan)
    rows = []
    for scale, dc, mc in (("log", "d_log", "m_log"), ("ug_m3", "d", "m")):
        d, m = pairs[dc].to_numpy(), pairs[mc].to_numpy()
        bias, sd = _mean(d), float(np.nanstd(d, ddof=1))
        blo, bhi = bootstrap_ci(_mean, [(d, m)], reps=reps)
        slope = _slope(d, m)
        slo, shi = bootstrap_ci(_slope, [(d, m)], reps=reps)
        row = {"scale": scale, "days": int(both.sum()), "bias": bias, "bias_ci_low": blo, "bias_ci_high": bhi,
               "loa_low": bias - 1.96 * sd, "loa_high": bias + 1.96 * sd, "slope": slope, "slope_ci_low": slo,
               "slope_ci_high": shi}
        if scale == "log":
            row |= {"ratio": np.exp(bias), "ratio_ci_low": np.exp(blo), "ratio_ci_high": np.exp(bhi),
                    "ratio_loa_low": np.exp(row["loa_low"]), "ratio_loa_high": np.exp(row["loa_high"])}
        rows.append(row)
    return pd.DataFrame(rows), pairs[both.to_numpy()].rename_axis("date").reset_index()


def scale_factor(ba: pd.DataFrame, q1: pd.DataFrame | None, q2: pd.DataFrame | None) -> pd.DataFrame:
    """DS2: k = (1 + b/2)/(1 - b/2) from the log-scale slope, against observed log-effect ratios network/embassy."""
    b = ba.set_index("scale").loc["log"]
    k = lambda x: (1 + x / 2) / (1 - x / 2)  # noqa: E731
    rows = [{"item": "predicted from Bland-Altman slope", "network": np.nan, "embassy": np.nan,
             "factor": k(b.slope), "ci_low": k(b.slope_ci_low), "ci_high": k(b.slope_ci_high)}]
    if q1 is not None:
        t = q1[(q1.variant == "main") & (q1.test == "winter_minus_summer")].set_index("source")
        r = {s: np.log(t.loc[s, "a_median"] / t.loc[s, "b_median"]) for s in SOURCES}
        rows.append({"item": "Q1 winter / summer medians", "network": r["hanoi_network"],
                     "embassy": r["us_embassy"], "factor": r["hanoi_network"] / r["us_embassy"]})
    if q2 is not None:
        for contrast, label in (("wind_blh_2groups", "Q2 weak wind + low BLH"), ("rain_1mm", "Q2 dry vs rain")):
            t = q2[(q2.variant == "main") & (q2.contrast == contrast)].set_index("source")
            if not set(SOURCES) <= set(t.index):
                continue
            r = {s: np.log1p(t.loc[s, "percent"] / 100) for s in SOURCES}
            rows.append({"item": label, "network": r["hanoi_network"], "embassy": r["us_embassy"],
                         "factor": r["hanoi_network"] / r["us_embassy"]})
    return pd.DataFrame(rows)


# ---- S3 ------------------------------------------------------------------------------------------------
def theil_sen(t: np.ndarray, y: np.ndarray) -> float:
    ok = ~np.isnan(t) & ~np.isnan(y)
    t, y = t[ok], y[ok]
    if len(t) < 3:
        return np.nan
    i, j = np.triu_indices(len(t), 1)
    dt = t[j] - t[i]
    keep = dt != 0
    return float(np.median((y[j] - y[i])[keep] / dt[keep]))


def monthly_series(days: pd.DataFrame) -> pd.DataFrame:
    """S3: one row per calendar month from the first to the last month; y NaN where too few valid days."""
    d = days.assign(date=pd.to_datetime(days.local_date)).set_index("date").pm25.sort_index()
    month = d.index.to_period("M")
    g = d.groupby(month).agg(["median", "count"])
    full = pd.period_range(g.index.min(), g.index.max(), freq="M")
    g = g.reindex(full)
    used = g["count"].fillna(0) >= MIN_MONTH_DAYS
    y = np.log(g["median"].where(used))
    anomaly = y - y.groupby(full.month).transform("mean")
    t = full.year + (full.month - 0.5) / 12
    return pd.DataFrame({"month": full.astype(str), "t": t, "valid_days": g["count"].fillna(0).astype(int),
                         "used": used.to_numpy(), "median": g["median"].where(used).to_numpy(),
                         "anomaly": anomaly.to_numpy()})


def trend(months: pd.DataFrame, reps: int = REPS) -> pd.DataFrame:
    t, a = months.t.to_numpy(float), months.anomaly.to_numpy(float)
    slope = theil_sen(t, a)
    lo, hi = bootstrap_ci(theil_sen, [(t, a)], reps=reps, block=TREND_BLOCK)
    pct = lambda b: 100 * np.expm1(b)  # noqa: E731
    return pd.DataFrame([{"station": "us_embassy", "months_used": int(months.used.sum()),
                          "months_total": len(months), "first": months.month.iloc[0], "last": months.month.iloc[-1],
                          "slope_log_per_year": slope, "pct_per_year": pct(slope), "ci_low": pct(lo),
                          "ci_high": pct(hi)}])


def yearly(days: pd.DataFrame, months: pd.DataFrame) -> pd.DataFrame:
    d = days.assign(date=pd.to_datetime(days.local_date)).dropna(subset=["pm25"])
    used = months[months.used].month.str[:4].value_counts()
    g = d.groupby(d.date.dt.year).pm25.agg(["median", "count"])
    g["months_used"] = [int(used.get(str(y), 0)) for y in g.index]
    g["median"] = g["median"].where(g.months_used >= MIN_YEAR_MONTHS)
    return g.rename(columns={"count": "valid_days"}).rename_axis("year").reset_index()


# ---- run -----------------------------------------------------------------------------------------------
def analyse(daily: pd.DataFrame, embassy_days: pd.DataFrame, reps: int = REPS) -> dict:
    cities = {s: Q1.city_daily(daily, s) for s in SOURCES}
    dist, bins = distribution(cities)
    ba, pairs = bland_altman(cities["hanoi_network"], cities["us_embassy"], reps)
    months = monthly_series(embassy_days)
    return {"distribution": dist, "who_bins": bins, "bland_altman": ba, "pairs": pairs, "trend_months": months,
            "trend": trend(months, reps), "trend_years": yearly(embassy_days, months), "cities": cities}


def _style(plt):
    surface, ink, ink2 = "#fcfcfb", "#0b0b0b", "#52514e"
    plt.rcParams.update({"figure.facecolor": surface, "axes.facecolor": surface, "savefig.facecolor": surface,
                         "font.family": ["Segoe UI", "DejaVu Sans"], "text.color": ink, "axes.labelcolor": ink2,
                         "xtick.color": ink2, "ytick.color": ink2, "axes.edgecolor": "#c3c2b7",
                         "axes.spines.top": False, "axes.spines.right": False, "grid.color": "#e1e0d9",
                         "axes.grid": True, "grid.linewidth": 0.8})


def figures(res: dict, folder: Path) -> None:
    try:
        import matplotlib
    except ImportError:
        raise SystemExit('figures need matplotlib: pip install -e ".[analysis]"') from None
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    _style(plt)
    folder.mkdir(parents=True, exist_ok=True)

    # histogram on the ln scale, one panel per source (small multiples, shared x)
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.4), sharex=True, sharey=True)
    edges = np.linspace(np.log(3), np.log(300), 40)
    ticks = [5, 15, 25, 50, 75, 150, 300]
    for ax, (source, c) in zip(axes, res["cities"].items()):
        v = np.log(c.dropna().to_numpy())
        ax.hist(v, bins=edges, color=COLORS[source], edgecolor="#fcfcfb", linewidth=1)
        for lv in (15, 50):
            ax.axvline(np.log(lv), color="#52514e", linewidth=1, linestyle="--")
            ax.text(np.log(lv), ax.get_ylim()[1] * 0.95, f" {lv}", color="#52514e", fontsize=9, va="top")
        ax.set_xticks(np.log(ticks), [str(t) for t in ticks])
        ax.set_title(f"{SOURCES[source]} ({len(v)} ngày)", loc="left", fontsize=11)
        ax.set_xlabel("PM2.5 trung bình ngày (µg/m³, thang log)")
    axes[0].set_ylabel("Số ngày")
    fig.suptitle("Phân bố PM2.5 ngày, 2/2024 – 1/2025 (đường đứt: WHO AQG 15, QCVN 50)", x=0.01, ha="left")
    fig.tight_layout()
    fig.savefig(folder / "descriptive_histogram.png", dpi=150)
    plt.close(fig)

    # Bland-Altman on the log scale, axes labelled as ratios and geometric means
    p, b = res["pairs"], res["bland_altman"].set_index("scale").loc["log"]
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.scatter(np.exp(p.m_log), np.exp(p.d_log), s=18, color=COLORS["hanoi_network"], alpha=0.7,
               edgecolor="#fcfcfb", linewidth=0.5)
    ax.set_xscale("log")
    ax.set_yscale("log")
    for value, label in ((b.ratio, f"độ lệch {b.ratio:.2f}"), (b.ratio_loa_low, f"{b.ratio_loa_low:.2f}"),
                         (b.ratio_loa_high, f"{b.ratio_loa_high:.2f}")):
        ax.axhline(value, color="#52514e", linewidth=1.2 if "lệch" in label else 1,
                   linestyle="-" if "lệch" in label else "--")
        ax.text(ax.get_xlim()[1], value, f" {label}", color="#52514e", fontsize=9, va="center")
    ax.axhline(1, color="#c3c2b7", linewidth=1)
    yt, xt = [0.4, 0.5, 0.6, 0.7, 0.8, 1.0], [10, 15, 25, 50, 75, 100]
    ax.set_yticks(yt, [f"{v:.1f}".replace(".", ",") for v in yt])
    ax.set_xticks(xt, [str(v) for v in xt])
    ax.minorticks_off()
    ax.set_xlabel("Trung bình nhân của hai nguồn (µg/m³)")
    ax.set_ylabel("Tỷ số mạng Hà Nội / Đại sứ quán")
    ax.set_title(f"Bland–Altman theo ngày, {int(b.days)} ngày có cả hai nguồn", loc="left", fontsize=11)
    fig.tight_layout()
    fig.savefig(folder / "descriptive_bland_altman.png", dpi=150)
    plt.close(fig)

    # trend: de-seasonalised monthly anomaly with the Theil-Sen line
    m, tr = res["trend_months"], res["trend"].iloc[0]
    fig, ax = plt.subplots(figsize=(11, 4.4))
    ax.plot(m.t, 100 * np.expm1(m.anomaly), "o", color=COLORS["us_embassy"], markersize=4)
    t0 = np.nanmedian(m.t[m.used])
    a0 = np.nanmedian(m.anomaly - tr.slope_log_per_year * (m.t - t0))
    line = a0 + tr.slope_log_per_year * (m.t - t0)
    ax.plot(m.t, 100 * np.expm1(line), color="#52514e", linewidth=2)
    ax.axhline(0, color="#c3c2b7", linewidth=1)
    ax.set_ylabel("So với trung bình cùng tháng (%)")
    ax.set_title(f"Đại sứ quán: trung vị tháng đã khử mùa, {tr.pct_per_year:+.1f} %/năm "
                 f"(CI {tr.ci_low:+.1f} đến {tr.ci_high:+.1f}); một trạm", loc="left", fontsize=11)
    fig.tight_layout()
    fig.savefig(folder / "descriptive_trend.png", dpi=150)
    plt.close(fig)


def _table(df: pd.DataFrame) -> str:
    def cell(v):
        return "—" if pd.isna(v) else f"{v:.3f}" if isinstance(v, float) and abs(v) < 1 else \
            f"{v:.1f}" if isinstance(v, float) else str(v)
    rows = [" | ".join(map(str, df.columns)), " | ".join("---" for _ in df.columns)]
    rows += [" | ".join(cell(v) for v in r) for r in df.itertuples(index=False)]
    return "\n".join(f"| {r} |" for r in rows)


def report(res: dict) -> str:
    ba = res["bland_altman"]
    return f"""# DS: mô tả bổ sung

> File **sinh tự động** bởi `src/aqp/analysis/descriptive.py`; đừng sửa tay. Cách tính chốt trong `docs/problem.md` mục 2.1 ("DS") trước khi tính. **Mô tả**, làm sau mọi kết quả; không có phán quyết. Chu kỳ ngày có CI và trung vị theo thứ: `reports/q1_cycles.md`, `reports/q1/{{diurnal_ci,by_weekday}}.csv`.

## 1. Phân bố giá trị ngày (giai đoạn chính)

{_table(res["distribution"])}

Theo bậc WHO 24 giờ (µg/m³):

{_table(res["who_bins"])}

Hình: `reports/figures/descriptive_histogram.png`.

## 2. Bland–Altman: mạng Hà Nội so với Đại sứ quán (theo ngày)

Thang log: `bias` = trung bình ln(mạng) − ln(Đại sứ quán); `ratio` = exp(bias); giới hạn đồng thuận 95 % `ratio_loa_*`; `slope` = độ dốc của chênh lệch theo mức (≠ 0 nghĩa là chênh lệch đổi theo mức nồng độ). Dòng `ug_m3`: cùng phép tính trên µg/m³. CI bằng block bootstrap 7 ngày.

{_table(ba)}

Hình: `reports/figures/descriptive_bland_altman.png`.

### Độ lớn của một hiệu ứng phụ thuộc nguồn đo (DS2)

Độ dốc dương ở trên nghĩa là sai lệch giữa hai nguồn **không thuần dạng nhân**: tỷ số mạng / Đại sứ quán tăng theo mức nồng độ. Hệ quả: một chênh lệch trên thang log đo bằng mạng gấp khoảng k = (1 + b/2)/(1 − b/2) lần chênh lệch đo bằng Đại sứ quán. `network`, `embassy`: ln của tỷ số hai nhóm ở mỗi nguồn; `factor` = network / embassy.

{_table(res["scale_factor"])}

Cách đọc: độ dốc này **củng cố việc không nối chuỗi** hai nguồn. Nó **không** cho phép coi "so bằng %" là đã khử sai lệch giữa hai nguồn: % của cùng một hiệu ứng có thể khác nhau giữa hai nguồn. Vì vậy so **chiều** của hiệu ứng giữa hai nguồn thì được, so **độ lớn** thì không, và không nguồn nào là chuẩn.

## 3. Xu hướng đã khử mùa, trạm Đại sứ quán (một trạm)

Tháng có ≥ {MIN_MONTH_DAYS} ngày hợp lệ; ln(trung vị tháng) trừ trung bình của cùng tháng lịch; độ dốc Theil–Sen; CI bằng block bootstrap vòng, khối {TREND_BLOCK} tháng. Không khử thời tiết.

{_table(res["trend"])}

Trung vị theo năm (chỉ năm có ≥ {MIN_YEAR_MONTHS} tháng được dùng):

{_table(res["trend_years"])}

Hình: `reports/figures/descriptive_trend.png`.

## 4. Giới hạn khi đọc

- **Xu hướng chỉ của một trạm**; không khử thời tiết, nên năm có thời tiết khác thường vẫn ảnh hưởng. Mục 1.4 của `docs/problem.md` từng để xu hướng ngoài phạm vi vì không nối được chuỗi giữa các nguồn; ở đây không nối chuỗi nào.
- **QC dữ liệu cũ yếu hơn** (data card 5.26); **2022 thiếu nhiều tháng**.
- **Hai nguồn đo khác nhau** (thiết bị, vị trí, cách tổng hợp thành phố), nên chênh lệch ở mục 2 gồm cả khác biệt vị trí, không chỉ sai số đo.
- **Độ lớn (%) của một hiệu ứng phụ thuộc nguồn đo** (mục 2, DS2); chỉ so được chiều giữa hai nguồn.
"""


def run(root: Path) -> None:
    daily = pd.read_parquet(root / "processed" / "daily.parquet")
    res = analyse(daily, Q4M.load(root))
    q1p, q2p = REPORTS_DIR / "q1" / "tests.csv", REPORTS_DIR / "q2" / "contrasts.csv"
    res["scale_factor"] = scale_factor(res["bland_altman"], pd.read_csv(q1p) if q1p.exists() else None,
                                       pd.read_csv(q2p) if q2p.exists() else None)
    out = REPORTS_DIR / OUT
    out.mkdir(parents=True, exist_ok=True)
    for name in ("distribution", "who_bins", "bland_altman", "trend_months", "trend", "trend_years", "scale_factor"):
        df = res[name]
        df = df.round({c: 4 for c in df.select_dtypes("number").columns})
        df.to_csv(out / f"{name}.csv", index=False, lineterminator="\n")
    (REPORTS_DIR / f"{OUT}.md").write_text(report(res), encoding="utf-8", newline="\n")
    figures(res, REPORTS_DIR / "figures")
    for name in ("distribution", "bland_altman", "trend", "trend_years", "scale_factor"):
        print(res[name].round(3).to_string(index=False))
