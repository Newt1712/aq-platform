"""Q6: on how many days does Hanoi PM2.5 exceed the WHO 2021 and QCVN 05:2023 24-hour levels?

Method fixed in docs/problem.md 2.1 ("Q6") before any exceedance was counted.

Reads   <data>/processed/daily.parquet, hourly_qc.parquet (core tier)
        <data>/external/thresholds.csv
Writes  reports/q6/tests.csv          the registered tests, per source and variant
        reports/q6/by_season.csv      share of days above every level, per season (descriptive)
        reports/q6/by_month.csv       the same per month (descriptive)
        reports/q6/by_station.csv     station-days above every level, main period (descriptive)
        reports/q6/winters.csv        every winter of the study window (descriptive)
        reports/q6_exceedance.md      the same results as a readable report (generated)
        reports/figures/q6_exceedance.png   (needs matplotlib: pip install -e ".[analysis]")

Rules
  V1 day        the city value of Q1 (rule Y1); an exceedance is value > level on the unrounded value.
  V2 levels     WHO2021 pm25 24h AQG, IT4..IT1 and QCVN05:2023 pm25 24h by its valid_from / valid_to dates,
                all read from thresholds.csv.
  V3 majority   p = exceedance days / days with a value at the AQG; point rule: consistent if p >= 50 %.
  V4 winter     p(winter) - p(season) for each other season at the AQG; rejected if any of the three 95 %
                intervals contains 0 or the difference is <= 0. The same at 50 ug/m3 is reported as secondary.
  V5 interval   circular block bootstrap of calendar days (analysis/stats.py); V3 over the whole main
                calendar, V4 within each contiguous stretch of each season.
  V6 describe   by season, month, station (>= MIN_STATION_DAYS valid days) and winter of the study window.

CLI: aqp analysis q6
"""
from pathlib import Path

import numpy as np
import pandas as pd

from aqp.analysis.q1_cycles import CALENDAR, END, FIRST, MIN_STATIONS, SEASONS, city_daily
from aqp.analysis.q1_extras import CALENDAR_COLORS, WHO_LABELS, calendar_values, stretches
from aqp.analysis import verdicts as V
from aqp.analysis.stats import BLOCK_DAYS, REPS, SEED, bootstrap_ci
from aqp.config import MAIN_END, MAIN_START, REPORTS_DIR
from aqp.integrate.features_daily import season_of
from aqp.profiling.capture import table as capture_table

MIN_STATION_DAYS = 60
SECONDARY_LEVEL = 50.0
WHO_ORDER = ("AQG", "IT4", "IT3", "IT2", "IT1")
SEASON_VI = {"winter": "Đông", "spring": "Xuân", "summer": "Hè", "autumn": "Thu"}


def who_levels(thresholds: pd.DataFrame) -> dict:
    """V2: {'AQG': 15.0, 'IT4': 25.0, ...} for PM2.5 24 h."""
    t = thresholds[(thresholds.standard == "WHO2021") & (thresholds.pollutant == "pm25")
                   & (thresholds.averaging == "24h")].set_index("level")["value"].astype(float)
    missing = sorted(set(WHO_ORDER) - set(t.index))
    if missing:
        raise SystemExit(f"thresholds.csv has no WHO2021 pm25 24h level {missing}")
    return {k: float(t[k]) for k in WHO_ORDER}


def qcvn_level(thresholds: pd.DataFrame, dates: pd.DatetimeIndex) -> pd.Series:
    """V2: the QCVN 05:2023 PM2.5 24-hour limit in force on each date; every date must have exactly one."""
    t = thresholds[(thresholds.standard == "QCVN05:2023") & (thresholds.pollutant == "pm25")
                   & (thresholds.averaging == "24h")]
    out = pd.Series(np.nan, index=dates)
    hits = pd.Series(0, index=dates)
    for r in t.itertuples():
        start = pd.Timestamp(r.valid_from) if pd.notna(r.valid_from) else pd.Timestamp.min
        end = pd.Timestamp(r.valid_to) if pd.notna(r.valid_to) else pd.Timestamp.max
        inside = (dates >= start) & (dates <= end)
        out[inside] = float(r.value)
        hits[inside] += 1
    if (hits != 1).any():
        raise SystemExit(f"{int((hits != 1).sum())} dates have no or several QCVN limits")
    return out


def exceeds(city: pd.Series, level) -> np.ndarray:
    """V1: 1.0 above the level, 0.0 at or below, NaN without a value. level: number or date-aligned Series."""
    v = city.to_numpy(dtype=float)
    lim = level.reindex(city.index).to_numpy(dtype=float) if isinstance(level, pd.Series) else float(level)
    return np.where(np.isnan(v), np.nan, (v > lim).astype(float))


def _share(x: np.ndarray) -> float:
    x = x[~np.isnan(x)]
    return float(x.mean()) if len(x) else np.nan


def majority_test(city: pd.Series, level: float, reps: int = REPS) -> dict:
    """V3 (V5: one segment over the whole calendar)."""
    e = exceeds(city, level)
    p = _share(e)
    lo, hi = bootstrap_ci(_share, [(e,)], reps=reps)
    return {"test": "majority_above_aqg", "level": level, "share": 100 * p, "ci_low": 100 * lo,
            "ci_high": 100 * hi, "days": int((~np.isnan(e)).sum()), "above": int(np.nansum(e)),
            "verdict": V.INCONSISTENT if p < 0.5 else V.CONSISTENT}


def season_parts(index: pd.DatetimeIndex, values: np.ndarray, season: str) -> list:
    seasons = pd.Series(season_of(index).to_numpy(), index=index)
    s = pd.Series(values, index=index)
    return [(s.loc[p].to_numpy(),) for p in stretches(seasons.index[seasons == season])]


def winter_test(city: pd.Series, level: float, reps: int = REPS) -> pd.DataFrame:
    """V4: one row per other season; `comparison` = the verdict of this comparison alone."""
    e = exceeds(city, level)
    winter = season_parts(city.index, e, "winter")
    rows = []
    for other in SEASONS[1:]:
        parts = season_parts(city.index, e, other)
        n = len(winter)

        def diff(*arrays):
            return _share(np.concatenate(arrays[:n])) - _share(np.concatenate(arrays[n:]))

        estimate = diff(*[a for p in winter + parts for a in p])
        lo, hi = bootstrap_ci(diff, winter + parts, reps=reps)
        rows.append({"test": "winter_minus_season", "level": level, "other": other,
                     "winter_share": 100 * _share(np.concatenate([p[0] for p in winter])),
                     "other_share": 100 * _share(np.concatenate([p[0] for p in parts])),
                     "difference": 100 * estimate, "ci_low": 100 * lo, "ci_high": 100 * hi,
                     "comparison": V.from_interval(estimate, lo, hi)})
    return pd.DataFrame(rows)


def share_table(city: pd.Series, levels: dict, qcvn: pd.Series, by: pd.Series) -> pd.DataFrame:
    """V6: per group, days with a value, days without, and % above every level."""
    rows = []
    for key in pd.unique(by):
        inside = (by == key).to_numpy()
        c = city[inside]
        row = {"group": key, "days": int(c.notna().sum()), "missing_days": int(c.isna().sum()),
               "median": float(c.median()) if c.notna().any() else np.nan}
        for name, value in levels.items():
            row[f"pct_above_{name}"] = 100 * _share(exceeds(c, value))
        row["pct_above_QCVN"] = 100 * _share(exceeds(c, qcvn))
        rows.append(row)
    return pd.DataFrame(rows)


def by_station(daily: pd.DataFrame, levels: dict, qcvn: pd.Series) -> pd.DataFrame:
    """V6: stations with >= MIN_STATION_DAYS valid days in the main period."""
    d = daily[(daily.parameter.astype(str) == "pm25") & daily.value.notna()
              & (daily.date >= FIRST) & (daily.date < END)]
    rows = []
    for (source, station), g in d.groupby([d.source.astype(str), "location_id"]):
        if len(g) < MIN_STATION_DAYS:
            continue
        v = pd.Series(g.value.to_numpy(), index=pd.DatetimeIndex(g.date))
        row = {"source": source, "location_id": station, "valid_days": len(g), "median": float(v.median())}
        for name, value in levels.items():
            row[f"pct_above_{name}"] = 100 * float((v > value).mean())
        row["pct_above_QCVN"] = 100 * float((v.to_numpy() > qcvn.reindex(v.index).to_numpy()).mean())
        rows.append(row)
    return pd.DataFrame(rows)


def winters(values: pd.DataFrame, counts: pd.Series, levels: dict, qcvn: pd.Series) -> pd.DataFrame:
    """V6: every complete Dec-Feb winter inside the study window, per source; QCVN as in force and at 45."""
    rows = []
    for year in sorted({d.year for d in values.index if d.month == 12}):
        days = pd.date_range(f"{year}-12-01", f"{year + 1}-03-01", inclusive="left")
        if not days.isin(values.index).all():
            continue
        for source in values.columns:
            c = values.loc[days, source]
            rows.append({"winter": f"{year}-{str(year + 1)[2:]}", "source": source, "calendar_days": len(days),
                         "days": int(c.notna().sum()),
                         "network_stations_median": float(counts.reindex(days).median()),
                         "median": float(c.median()) if c.notna().any() else np.nan,
                         "pct_above_AQG": 100 * _share(exceeds(c, levels["AQG"])),
                         "pct_above_50": 100 * _share(exceeds(c, SECONDARY_LEVEL)),
                         "pct_above_QCVN": 100 * _share(exceeds(c, qcvn)),
                         "pct_above_QCVN45": 100 * _share(exceeds(c, 45.0))})
    return pd.DataFrame(rows)


def analyse(daily: pd.DataFrame, thresholds: pd.DataFrame, core: set, reps: int = REPS) -> dict:
    levels = who_levels(thresholds)
    qcvn_main = qcvn_level(thresholds, CALENDAR)
    tests, seasons, months = [], [], []
    for source in MIN_STATIONS:
        variants = {"main": city_daily(daily, source), "qc_ok": city_daily(daily, source, "value_ok")}
        if source == "hanoi_network":
            variants["core"] = city_daily(daily, source, stations=core)
        for variant, city in variants.items():
            tags = {"source": source, "variant": variant}
            m = majority_test(city, levels["AQG"], reps)
            tests.append({**tags, **m, "role": "primary"})
            for level, role in ((levels["AQG"], "primary"), (SECONDARY_LEVEL, "secondary")):
                w = winter_test(city, level, reps)
                verdict = V.combine(w.comparison)
                for r in w.to_dict("records"):
                    tests.append({**tags, **r, "role": role, "verdict": verdict})
            if variant == "main":
                season = pd.Series(season_of(CALENDAR).to_numpy(), index=CALENDAR)
                month = pd.Series(CALENDAR.strftime("%Y-%m"), index=CALENDAR)
                seasons.append(share_table(city, levels, qcvn_main, season).assign(source=source))
                months.append(share_table(city, levels, qcvn_main, month).assign(source=source))
    values, counts = calendar_values(daily, MIN_STATIONS)
    qcvn_all = qcvn_level(thresholds, values.index)
    join = lambda parts: pd.concat(parts, ignore_index=True)
    return {"tests": pd.DataFrame(tests), "by_season": join(seasons).rename(columns={"group": "season"}),
            "by_month": join(months).rename(columns={"group": "month"}),
            "by_station": by_station(daily, levels, qcvn_main),
            "winters": winters(values, counts, levels, qcvn_all)}


def figures(res: dict, daily: pd.DataFrame, folder: Path) -> None:
    try:
        import matplotlib
    except ImportError:
        raise SystemExit('figures need matplotlib: pip install -e ".[analysis]"') from None
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Patch

    surface, ink, ink2 = "#fcfcfb", "#0b0b0b", "#52514e"
    plt.rcParams.update({"figure.facecolor": surface, "axes.facecolor": surface, "savefig.facecolor": surface,
                         "font.family": ["Segoe UI", "DejaVu Sans"], "text.color": ink, "axes.labelcolor": ink2,
                         "xtick.color": ink2, "ytick.color": ink2, "axes.edgecolor": "#c3c2b7",
                         "axes.spines.top": False, "axes.spines.right": False})
    folder.mkdir(parents=True, exist_ok=True)
    bins = [0, 15, 25, 37.5, 50, 75, np.inf]
    months = [f"{d:%Y-%m}" for d in pd.date_range(FIRST, END, freq="MS", inclusive="left")]
    fig, axes = plt.subplots(2, 1, figsize=(10.5, 6.8), sharex=True)
    titles = {"hanoi_network": "Mạng trạm Hà Nội (trung vị các trạm)", "us_embassy": "Trạm Đại sứ quán Mỹ"}
    for ax, (source, title) in zip(axes, titles.items()):
        city = city_daily(daily, source).dropna()
        cls = pd.cut(city, bins, labels=list(WHO_LABELS), right=True)
        table = pd.crosstab(city.index.strftime("%Y-%m"), cls).reindex(index=months, columns=list(WHO_LABELS),
                                                                         fill_value=0)
        share = table.div(table.sum(axis=1).replace(0, np.nan), axis=0) * 100
        bottom = np.zeros(len(months))
        for label, color in zip(WHO_LABELS, CALENDAR_COLORS):
            ax.bar(range(len(months)), share[label].fillna(0), bottom=bottom, color=color, width=0.8,
                   edgecolor=surface, linewidth=1)
            bottom += share[label].fillna(0).to_numpy()
        for i, n in enumerate(table.sum(axis=1)):
            ax.annotate(f"n={n}", (i, 100), textcoords="offset points", xytext=(0, 3), ha="center", fontsize=8,
                        color="#898781")
        ax.set_ylim(0, 108)
        ax.set_ylabel("% số ngày có giá trị")
        ax.set_title(title, loc="left", fontsize=11)
    axes[1].set_xticks(range(len(months)), [f"{int(m[5:])}/{m[2:4]}" for m in months])
    fig.legend(handles=[Patch(color=c, label=f"{t} µg/m³") for c, t in zip(CALENDAR_COLORS, WHO_LABELS)],
               loc="lower center", ncols=6, frameon=False, fontsize=9)
    fig.suptitle("PM2.5 ngày theo bậc WHO 24 giờ, 2/2024–1/2025. Mọi phần trên bậc nhạt nhất là ngày vượt "
                 "AQG 15 µg/m³", x=0.01, ha="left", fontsize=12)
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    fig.savefig(folder / "q6_exceedance.png", dpi=150)
    plt.close(fig)


def _table(df: pd.DataFrame, digits: int = 1) -> str:
    def cell(v):
        if isinstance(v, (float, np.floating)):
            return "—" if np.isnan(v) else f"{v:.{digits}f}"
        return str(v)
    head = "| " + " | ".join(df.columns) + " |\n|" + "---|" * len(df.columns) + "\n"
    return head + "".join("| " + " | ".join(cell(v) for v in r) + " |\n" for r in df.itertuples(index=False))


LIMITS = """- **Ngày của thành phố vượt ngưỡng** nghĩa là trung vị các trạm vượt. Một trạm riêng lẻ có thể vượt nhiều hoặc ít ngày hơn (mục 4).
- **Mẫu số là ngày có giá trị.** Ngày cả mạng mất dữ liệu (45 ngày ở giai đoạn chính) không được tính; những ngày đó có gió yếu hơn (Q1), nên tỷ lệ có thể bị lệch xuống.
- **WHO 24 giờ là khuyến nghị sức khỏe** gắn với phân vị 99 (khoảng 3–4 ngày vượt mỗi năm), không phải giới hạn pháp lý. QCVN 05:2023 mới là giới hạn tối đa.
- **Đơn vị:** QCVN dùng µg/Nm³ (25 °C, 760 mmHg); số ở đây là µg/m³ của OpenAQ, không quy đổi.
- **Hai nguồn lệch nhau** (Đại sứ quán cao hơn phần lớn trạm mạng), nên tỷ lệ vượt khác nhau giữa hai nguồn; không cộng hay so mức tuyệt đối.
- **Giá trị sát ngưỡng** nhạy với sai số đo; ngưỡng thấp như 15 µg/m³ dễ bão hòa ở mùa ô nhiễm (gần như mọi ngày đều vượt), làm phép so giữa các mùa ở ngưỡng này kém phân biệt.
- **Các mùa đông của khung mở rộng** có số trạm và độ phủ rất khác nhau; chỉ mô tả, không kết luận xu hướng.
- **Ba chênh lệch theo mùa** không hiệu chỉnh multiple comparisons.
- **Mùa đông của giai đoạn chính gồm 2/2024, 12/2024 và 1/2025.** Tháng 2/2024 sạch hơn hẳn hai tháng kia (hình), nên "mùa đông" ở đây thấp hơn mùa đông 12/2024–2/2025 ở mục 5. Khác với mốc 12–1 của Q1.
"""


def comparable(t: pd.DataFrame) -> pd.DataFrame:
    """One row per variant of each comparison, with the estimate and CI measured from its null (majority: 50 %)."""
    major = t.test == "majority_above_aqg"
    return t.assign(test=t.test + " " + t.level.map("{:g}".format) + np.where(major, "", " " + t.other.fillna("")),
                    estimate=np.where(major, t.share - 50, t.difference),
                    low=np.where(major, t.ci_low - 50, t.ci_low), high=np.where(major, t.ci_high - 50, t.ci_high))


def report(res: dict) -> str:
    t = res["tests"]
    major = t[t.test == "majority_above_aqg"][["source", "variant", "share", "ci_low", "ci_high", "days", "above",
                                                "verdict"]]
    win = t[t.test == "winter_minus_season"][["source", "variant", "role", "level", "other", "winter_share",
                                              "other_share", "difference", "ci_low", "ci_high", "comparison",
                                              "verdict"]]
    s = res["by_season"]
    st = res["by_station"].sort_values(["source", "pct_above_AQG"])
    return "\n".join([
        "# Q6: số ngày PM2.5 vượt ngưỡng WHO 2021 và QCVN 05:2023\n",
        "> File **sinh tự động** bởi `src/aqp/analysis/q6_exceedance.py` (`aqp analysis q6`); đừng sửa tay. "
        "Cách tính được chốt trong `docs/problem.md` mục 2.1 trước khi chạy.\n",
        f"Giai đoạn chính {FIRST:%d/%m/%Y} – {END - pd.Timedelta(days=1):%d/%m/%Y}, đơn vị là một ngày của thành "
        f"phố. Vượt = trung bình ngày > ngưỡng. Tỷ lệ tính trên **ngày có giá trị**. CI 95 % bằng block bootstrap: "
        f"khối {BLOCK_DAYS} ngày lịch, {REPS:,} lần, seed {SEED}. Đơn vị: %.\n",
        "## 1. \"Đa số ngày vượt AQG 15 µg/m³\"\n",
        V.LEGEND, "Tiêu chí điểm: `inconsistent` nếu `share` < 50 %. Phán quyết đã đăng ký là dòng "
        "`hanoi_network` · `main`.\n", _table(major),
        "## 2. \"Vượt nhiều nhất trong mùa đông\"\n",
        "`difference` = % ngày vượt của mùa đông trừ % của mùa `other`, theo điểm phần trăm. `comparison` = nhãn của "
        "riêng phép so đó; `verdict` = `supported` chỉ khi cả ba phép so `supported`. **primary** ở AQG 15; **secondary** ở 50 µg/m³ "
        "(WHO IT-2, cũng là QCVN trong giai đoạn chính). Ở AQG 15 µg/m³ tỷ lệ vượt của nhiều mùa gần 100 %, nên "
        "phép so gần chạm trần: `not supported` ở đây không có nghĩa là mùa đông sạch hơn.\n", _table(win),
        V.direction_lines(V.direction_check(comparable(t), ["source", "test"], "estimate", "low", "high"),
                          ["source", "test"]),
        "![Theo bậc WHO](figures/q6_exceedance.png)\n",
        "## 3. Theo mùa (chỉ mô tả)\n", _table(s),
        "Theo tháng: `reports/q6/by_month.csv`.\n",
        f"## 4. Theo trạm (chỉ mô tả; trạm có ≥ {MIN_STATION_DAYS} ngày hợp lệ trong giai đoạn chính)\n",
        _table(st),
        "## 5. Các mùa đông 2022–23 đến 2025–26 (chỉ mô tả, không kết luận xu hướng)\n",
        "`pct_above_QCVN`: ngưỡng đang hiệu lực (50 đến hết 2025, 45 từ 2026); `pct_above_QCVN45`: đếm cả khung "
        "theo 45. `network_stations_median`: số trạm mạng có ngày hợp lệ, trung vị theo ngày.\n",
        _table(res["winters"]),
        "## 6. Giới hạn khi đọc\n", LIMITS])


def run(root: Path) -> None:
    p = root / "processed"
    daily = pd.read_parquet(p / "daily.parquet")
    thresholds = pd.read_csv(root / "external" / "thresholds.csv")
    qc = pd.read_parquet(p / "hourly_qc.parquet")
    qc["utc"] = pd.to_datetime(qc.utc, utc=True)
    tiers = capture_table(qc, MAIN_START, MAIN_END)
    core = set(tiers[(tiers.parameter.astype(str) == "pm25") & (tiers.tier == "core")
                     & (tiers.source.astype(str) == "hanoi_network")].location_id)
    res = analyse(daily, thresholds, core)
    out = REPORTS_DIR / "q6"
    out.mkdir(parents=True, exist_ok=True)
    for name, df in res.items():
        df.round(3).to_csv(out / f"{name}.csv", index=False, lineterminator="\n")
    (REPORTS_DIR / "q6_exceedance.md").write_text(report(res), encoding="utf-8", newline="\n")
    figures(res, daily, REPORTS_DIR / "figures")
    t = res["tests"]
    print(f"core network stations: {len(core)}")
    print(t[t.test == "majority_above_aqg"][["source", "variant", "share", "ci_low", "ci_high", "days",
                                             "verdict"]].round(1).to_string(index=False))
    print(t[t.test == "winter_minus_season"][["source", "variant", "role", "other", "difference", "ci_low",
                                              "ci_high", "comparison", "verdict"]].round(1).to_string(index=False))
