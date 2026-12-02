"""Q1: how does Hanoi PM2.5 change with the season, the day of the week and the hour of the day?

Method fixed in docs/problem.md 2.1 ("Q1") before this module was first run. Main period only.

Reads   <data>/processed/daily.parquet, features_hourly.parquet, hourly_qc.parquet (core tier)
        <data>/external/events.csv
Writes  reports/q1/tests.csv      the two registered tests, per source and sensitivity variant
        reports/q1/monthly.csv    median and quartiles of the city daily value per month
        reports/q1/diurnal.csv    median city value per hour, season and day type
        reports/q1/peaks.csv      the morning and evening maximum of every diurnal curve
        reports/q1_cycles.md      the same results as a readable report (generated, do not edit)
        reports/figures/q1_monthly.png, q1_diurnal.png   (needs matplotlib: pip install -e ".[analysis]")
        plus the outputs of analysis/q1_extras.py (days of week, hourly intervals, missing days, calendar)

Rules
  Y1 city value  median across stations: of the valid station daily means (daily.parquet) or of the usable
                 station hours. hanoi_network needs >= MIN_STATIONS stations, us_embassy is one station.
  Y2 season      S = median(city days of Dec 2024 + Jan 2025) - median(city days of Jun-Aug 2024).
                 Point rule: "consistent" if S > 0, else "inconsistent" (verdicts.py). Blocks are resampled
                 within each group.
  Y3 week        D = median(Mon-Fri) - median(Sat-Sun) of the city days; every events.csv period and make-up
                 working day is left out. "Weekdays are higher" is supported only if the 95 % CI of D is above 0
                 (verdicts.py: supported / not supported / contradicted).
  Y4 diurnal     median over days of the city hourly value, per season x day type (same days as Y3).
                 Peaks are descriptive: the highest hour in MORNING and in EVENING; at_edge marks a maximum
                 on the border of its search range, which is then not a peak of its own.
  Y5 variants    main (qc != invalid, all stations), core (core tier), qc_ok (qc == ok);
                 diurnal only: no_lag_stations (without LAG_STATIONS, data card 5.12).

CLI: aqp analysis q1
"""
from pathlib import Path

import numpy as np
import pandas as pd

from aqp.analysis import q1_extras as extras
from aqp.analysis import verdicts as V
from aqp.analysis.stats import BLOCK_DAYS, REPS, SEED, bootstrap_ci
from aqp.config import MAIN_END, MAIN_START, REPORTS_DIR
from aqp.integrate.features_daily import season_of
from aqp.profiling.capture import table as capture_table

MIN_STATIONS = {"hanoi_network": 3, "us_embassy": 1}
WINTER = [(pd.Timestamp("2024-12-01"), pd.Timestamp("2025-02-01"))]
SUMMER = [(pd.Timestamp("2024-06-01"), pd.Timestamp("2024-09-01"))]
SEASONS = ("winter", "spring", "summer", "autumn")
MORNING, EVENING = range(4, 12), range(15, 24)
LAG_STATIONS = (2161292, 4946811)
FIRST, END = pd.Timestamp(MAIN_START.date()), pd.Timestamp(MAIN_END.date())
CALENDAR = pd.date_range(FIRST, END, freq="D", inclusive="left")


def city_daily(daily: pd.DataFrame, source: str, column: str = "value", stations=None) -> pd.Series:
    """Y1 on days: one value per calendar day of the main period, NaN where too few stations."""
    d = daily[(daily.parameter.astype(str) == "pm25") & (daily.source.astype(str) == source)]
    if stations is not None:
        d = d[d.location_id.isin(stations)]
    g = d.dropna(subset=[column]).groupby("date")[column].agg(["median", "size"])
    return g.loc[g["size"] >= MIN_STATIONS[source], "median"].reindex(CALENDAR)


def day_labels(events: pd.DataFrame) -> pd.Series:
    """Y3: per calendar day 1 = weekday, 0 = weekend, -1 = left out (holiday period or make-up day)."""
    label = pd.Series(np.where(CALENDAR.day_of_week < 5, 1, 0), index=CALENDAR)
    out = set()
    for r in events.itertuples():
        out |= set(pd.date_range(r.date_start, r.date_end))
    cells = events.get("makeup_workdays", pd.Series(dtype=object)).dropna().astype(str)
    out |= {pd.Timestamp(x.strip()) for c in cells for x in c.split(";") if x.strip()}
    label[label.index.isin(out)] = -1
    return label


def _median(x: np.ndarray) -> float:
    x = x[~np.isnan(x)]
    return float(np.median(x)) if len(x) else np.nan


def season_test(city: pd.Series, winter=WINTER, summer=SUMMER, reps: int = REPS) -> dict:
    """Y2."""
    parts = [[(city[(city.index >= a) & (city.index < b)].to_numpy(),) for a, b in g] for g in (winter, summer)]
    w, s = (np.concatenate([p[0] for p in g]) for g in parts)
    n_w = len(parts[0])

    def diff(*arrays):
        return _median(np.concatenate(arrays[:n_w])) - _median(np.concatenate(arrays[n_w:]))

    lo, hi = bootstrap_ci(diff, parts[0] + parts[1], reps=reps)
    return {"test": "winter_minus_summer", "a_median": _median(w), "b_median": _median(s),
            "difference": _median(w) - _median(s), "ci_low": lo, "ci_high": hi,
            "percent_of_b": 100 * (_median(w) / _median(s) - 1), "a_days": int((~np.isnan(w)).sum()),
            "b_days": int((~np.isnan(s)).sum()),
            "verdict": V.from_point(_median(w) - _median(s))}


def week_test(city: pd.Series, label: pd.Series, reps: int = REPS) -> dict:
    """Y3."""
    v, lab = city.to_numpy(), label.reindex(city.index).to_numpy()

    def diff(values, labels):
        return _median(values[labels == 1]) - _median(values[labels == 0])

    lo, hi = bootstrap_ci(diff, [(v, lab)], reps=reps)
    a, b = _median(v[lab == 1]), _median(v[lab == 0])
    return {"test": "weekday_minus_weekend", "a_median": a, "b_median": b, "difference": a - b,
            "ci_low": lo, "ci_high": hi, "percent_of_b": 100 * (a / b - 1),
            "a_days": int((~np.isnan(v[lab == 1])).sum()), "b_days": int((~np.isnan(v[lab == 0])).sum()),
            "verdict": V.from_interval(a - b, lo, hi)}


def monthly(city: pd.Series) -> pd.DataFrame:
    g = city.dropna().groupby(city.dropna().index.strftime("%Y-%m"))
    return pd.DataFrame({"month": list(g.groups), "days": g.size().to_numpy(), "median": g.median().to_numpy(),
                         "q25": g.quantile(0.25).to_numpy(), "q75": g.quantile(0.75).to_numpy()})


def diurnal(hours: pd.DataFrame, label: pd.Series, source: str, keep, stations=None) -> pd.DataFrame:
    """Y4. hours: features_hourly columns location_id, source, local_date, local_hour, season, pm25, pm25_qc."""
    city = city_hourly(hours, source, keep, stations)
    city["day_type"] = city.date.map(label.map({1: "weekday", 0: "weekend"}))
    city = city.dropna(subset=["day_type"])
    g = city.groupby([city.season.astype(str), "day_type", "local_hour"])
    return g.agg(median=("pm25", "median"), days=("pm25", "size")).reset_index().rename(
        columns={"local_hour": "hour"})


def city_hourly(hours: pd.DataFrame, source: str, keep, stations=None) -> pd.DataFrame:
    """Y1 on hours: date, local_hour, pm25 (median over stations), n, season; only hours with enough stations."""
    h = hours[(hours.source.astype(str) == source) & keep(hours.pm25_qc.astype(str)) & hours.pm25.notna()]
    if stations is not None:
        h = h[h.location_id.isin(stations)]
    h = h.assign(date=pd.to_datetime(h.local_date))
    city = h.groupby(["date", "local_hour"]).agg(pm25=("pm25", "median"), n=("pm25", "size"),
                                                  season=("season", "first")).reset_index()
    return city[city.n >= MIN_STATIONS[source]].copy()


def peaks(curve: pd.DataFrame) -> pd.DataFrame:
    """Y4: the highest hour of each search range per season x day type."""
    rows = []
    for (season, day_type), g in curve.groupby(["season", "day_type"]):
        s = g.set_index("hour")["median"]
        for name, window in (("morning", MORNING), ("evening", EVENING)):
            w = s[s.index.isin(window)]
            if w.empty:
                continue
            hour = int(w.idxmax())
            rows.append({"season": season, "day_type": day_type, "peak": name, "hour": hour, "value": w.max(),
                         "lowest_of_day": s.min(), "highest_of_day": s.max(),
                         "at_edge": hour in (window.start, window.stop - 1)})
    return pd.DataFrame(rows)


def analyse(daily: pd.DataFrame, hours: pd.DataFrame, events: pd.DataFrame, core: set, reps: int = REPS) -> dict:
    label = day_labels(events)
    hours = hours[(pd.to_datetime(hours.local_date) >= FIRST) & (pd.to_datetime(hours.local_date) < END)]
    usable, ok = (lambda q: q != "invalid"), (lambda q: q == "ok")
    tests, months, curves = [], [], []
    for source in MIN_STATIONS:
        variants = [("main", "value", None, usable), ("qc_ok", "value_ok", None, ok)]
        if source == "hanoi_network":
            variants.insert(1, ("core", "value", core, usable))
        for name, column, stations, keep in variants:
            city = city_daily(daily, source, column, stations)
            for result in (season_test(city, reps=reps), week_test(city, label, reps=reps)):
                tests.append({"source": source, "variant": name, **result})
            months.append(monthly(city).assign(source=source, variant=name))
            curves.append(diurnal(hours, label, source, keep, stations).assign(source=source, variant=name))
        if source == "hanoi_network":
            kept = set(hours.location_id) - set(LAG_STATIONS)
            curves.append(diurnal(hours, label, source, usable, kept).assign(source=source,
                                                                             variant="no_lag_stations"))
    curve = pd.concat(curves, ignore_index=True)
    peak = pd.concat([peaks(g).assign(source=s, variant=v) for (s, v), g in curve.groupby(["source", "variant"])],
                     ignore_index=True)
    return {"tests": pd.DataFrame(tests), "monthly": pd.concat(months, ignore_index=True),
            "diurnal": curve, "peaks": peak}


def second_part(daily: pd.DataFrame, hours: pd.DataFrame, events: pd.DataFrame, weather: pd.DataFrame,
                reps: int = REPS) -> dict:
    """analysis/q1_extras.py on the main variant of both sources."""
    label = day_labels(events)
    hours = hours[(pd.to_datetime(hours.local_date) >= FIRST) & (pd.to_datetime(hours.local_date) < END)]
    season = pd.Series(season_of(CALENDAR).to_numpy(), index=CALENDAR)
    days = {s: city_daily(daily, s) for s in MIN_STATIONS}
    tables = {"by_weekday": [], "weekday_hour": [], "month_weekday_hour": [], "diurnal_ci": []}
    for source in MIN_STATIONS:
        city_hour = city_hourly(hours, source, lambda q: q != "invalid")
        for name, df in extras.weekday_tables(days[source], city_hour, label).items():
            tables[name].append(df.assign(source=source))
        tables["diurnal_ci"].append(extras.diurnal_ci(city_hour, label, season, reps).assign(source=source))
    out = {name: pd.concat(parts, ignore_index=True) for name, parts in tables.items()}
    wx = extras.city_weather(weather).reindex(CALENDAR)
    series = {"pm25_embassy": days["us_embassy"], **{c: wx[c] for c in ("wind_speed", "rain", "blh_day")}}
    out["gap_check"] = extras.gap_check(days["hanoi_network"], series, reps)
    values, counts = extras.calendar_values(daily, MIN_STATIONS)
    out["calendar"] = values.rename_axis("date").reset_index()
    out["station_counts"] = counts.rename("stations").rename_axis("date").reset_index()
    return out


def figures(res: dict, folder: Path, extra: dict | None = None) -> None:
    try:
        import matplotlib
    except ImportError:
        raise SystemExit('figures need matplotlib: pip install -e ".[analysis]"') from None
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    surface, ink, ink2, grid = "#fcfcfb", "#0b0b0b", "#52514e", "#e1e0d9"
    colors = {"weekday": "#2a78d6", "weekend": "#eb6834"}
    plt.rcParams.update({"figure.facecolor": surface, "axes.facecolor": surface, "savefig.facecolor": surface,
                         "font.family": ["Segoe UI", "DejaVu Sans"], "text.color": ink, "axes.labelcolor": ink2,
                         "xtick.color": ink2, "ytick.color": ink2, "axes.edgecolor": "#c3c2b7",
                         "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True,
                         "axes.grid.axis": "y", "grid.color": grid, "grid.linewidth": 0.8})
    folder.mkdir(parents=True, exist_ok=True)

    m = res["monthly"]
    m = m[m.variant == "main"]
    names = {"hanoi_network": "Mạng trạm Hà Nội (trung vị các trạm)", "us_embassy": "Trạm Đại sứ quán Mỹ"}
    months = [f"{d:%Y-%m}" for d in pd.date_range(FIRST, END, freq="MS", inclusive="left")]
    ticks = [f"{int(x[5:])}/{x[2:4]}" for x in months]
    fig, axes = plt.subplots(2, 1, figsize=(10, 6.4), sharex=True, sharey=True)
    for ax, (source, title) in zip(axes, names.items()):
        g = m[m.source == source].set_index("month").reindex(months)
        x = np.arange(len(months))
        ax.vlines(x, g.q25, g.q75, color="#9ec5f4", linewidth=7, label="Khoảng tứ phân vị")
        ax.plot(x, g["median"], "o", color="#1c5cab", markersize=8, label="Trung vị")
        for i, (value, days) in enumerate(zip(g["median"], g.days)):
            if pd.notna(value):
                ax.annotate(f"{value:.0f}", (i, value), textcoords="offset points", xytext=(9, -3), fontsize=9)
                ax.annotate(f"n={days:.0f}", (i, 0), textcoords="offset points", xytext=(0, 4), ha="center",
                            fontsize=8, color="#898781")
        ax.set_title(title, loc="left", fontsize=11)
        ax.set_ylim(0, 1.12 * max(m.q75.max(), m["median"].max()))  # shared axis: set from all data
        ax.set_ylabel("µg/m³")
    axes[0].legend(frameon=False, loc="upper center", ncols=2, fontsize=9)
    axes[1].set_xticks(np.arange(len(months)), ticks)
    fig.suptitle("PM2.5 ngày theo tháng, 2/2024–1/2025 (n = số ngày có giá trị)", x=0.01, ha="left", fontsize=13)
    fig.tight_layout()
    fig.savefig(folder / "q1_monthly.png", dpi=150)
    plt.close(fig)

    c = res["diurnal"]
    c = c[(c.variant == "main") & (c.source == "hanoi_network")]
    titles = {"winter": "Đông (12–2)", "spring": "Xuân (3–4)", "summer": "Hè (5–8)", "autumn": "Thu (9–11)"}
    fig, axes = plt.subplots(2, 2, figsize=(10, 6.4), sharex=True, sharey=True)
    for ax, season in zip(axes.ravel(), SEASONS):
        for start in (7, 17):
            ax.axvspan(start, start + 2, color="#e1e0d9", alpha=0.55, linewidth=0)
        for day_type, label in (("weekday", "Ngày thường"), ("weekend", "Cuối tuần")):
            g = c[(c.season == season) & (c.day_type == day_type)].set_index("hour").reindex(range(24))
            ax.plot(np.arange(24) + 0.5, g["median"], color=colors[day_type], linewidth=2, label=label)
            if extra is not None:
                band = extra["diurnal_ci"]
                band = band[(band.source == "hanoi_network") & (band.season == season)
                            & (band.day_type == day_type)].set_index("hour").reindex(range(24))
                ax.fill_between(np.arange(24) + 0.5, band.ci_low.astype(float), band.ci_high.astype(float),
                                color=colors[day_type], alpha=0.16, linewidth=0)
        counts = c[c.season == season].groupby("day_type").days.median()
        ax.set_title(f"{titles[season]} · khoảng {counts.get('weekday', 0):.0f} ngày thường, "
                     f"{counts.get('weekend', 0):.0f} ngày cuối tuần", loc="left", fontsize=10)
        top = c["median"].max() if extra is None else max(c["median"].max(), extra["diurnal_ci"].query(
            "source == 'hanoi_network'").ci_high.max())
        ax.set_ylim(0, 1.05 * top)
        ax.set_xlim(0, 24)
        ax.set_xticks(range(0, 25, 3))
    for ax in axes[:, 0]:
        ax.set_ylabel("µg/m³")
    for ax in axes[1]:
        ax.set_xlabel("Giờ Việt Nam")
    axes[0, 0].legend(frameon=False, fontsize=9)
    fig.suptitle("Chu kỳ ngày của PM2.5, mạng Hà Nội, 2/2024–1/2025 (dải màu: CI 95 % từng giờ; vùng xám: "
                 "giờ cao điểm)", x=0.01, ha="left", fontsize=12)
    fig.tight_layout()
    fig.savefig(folder / "q1_diurnal.png", dpi=150)
    plt.close(fig)
    if extra is not None:
        by_hour = extra["weekday_hour"]
        extras.weekday_figure(extra["by_weekday"], by_hour[by_hour.source == "hanoi_network"], folder, plt)
        cal = extra["calendar"].set_index("date")
        extras.calendar_figure(cal, extra["station_counts"].set_index("date").stations, folder, plt)


def _table(df: pd.DataFrame) -> str:
    def cell(v):
        return f"{v:.1f}" if isinstance(v, (float, np.floating)) else str(v)
    head = "| " + " | ".join(df.columns) + " |\n|" + "---|" * len(df.columns) + "\n"
    return head + "".join("| " + " | ".join(cell(v) for v in r) + " |\n" for r in df.itertuples(index=False))


LIMITS = """- **Ba mốc "mùa đông" không trùng nhau.** Giả thuyết viết "11–2", tiêu chí so 12–1 với 6–8, còn định nghĩa mùa của dự án là 12–2. `consistent` chỉ nói về phép so 12–1 với 6–8; muốn biết riêng từng tháng thì đọc bảng mục 2. Không sửa tiêu chí sau khi đã thấy số.
- **Giờ cao điểm không có tiêu chí bác bỏ** từ đầu, nên phần theo giờ không kết luận giả thuyết đúng hay sai.
- **Phép so ngày thường và cuối tuần có độ phân giải thấp:** độ rộng CI ở mục 1 lớn so với chính mức PM2.5, nên một chênh lệch cỡ một vài chục phần trăm theo một trong hai chiều vẫn có thể không bị phát hiện. Nhãn `not supported` nghĩa là "không đủ bằng chứng", không phải "hai nhóm bằng nhau".
- **Dải CI theo giờ là từng điểm.** Nó không phải khoảng cho cả đường, và hai dải chồng hay tách nhau không phải một kiểm định.
- **Kiểm ngày trống (mục 6) có độ phủ giới hạn:** PM2.5 chỉ so được ở những ngày trống mà Đại sứ quán có số. Bốn chuỗi được kiểm và không hiệu chỉnh multiple comparisons, nên một dấu hiệu đơn lẻ có thể do may rủi. Dấu hiệu ở một biến thời tiết không cho biết PM2.5 ở mạng Hà Nội những ngày đó là bao nhiêu.
- **Một năm duy nhất.** Mỗi tháng chỉ xuất hiện một lần, nên đây là mô tả của giai đoạn này, không phải quy luật nhiều năm. Tháng 2 ở đây là 2/2024 (mùa đông trước), còn tháng 12 và 1 thuộc mùa đông sau.
- **Nhóm trạm thay đổi theo tháng.** Giá trị thành phố là trung vị của các trạm có số liệu hôm đó; phương án core giữ nhóm trạm ổn định hơn.
- **`not supported` không có nghĩa là hai nhóm bằng nhau.** Giả thuyết "ngày thường cao hơn cuối tuần" không được ủng hộ vì CI chứa 0. CI còn rộng và số ngày cuối tuần ít: dữ liệu vẫn phù hợp với chênh lệch khá lớn theo cả hai chiều (CI ở mục 1, chia cho `b_median`).
- **Chưa điều chỉnh thời tiết.** Chênh lệch giữa các mùa và giữa các giờ gồm cả tác động của gió, mưa, lớp biên. Đỉnh buổi tối trùng giờ cao điểm cũng là lúc lớp biên hạ thấp, nên hình dạng này **không** tách được tác động của giao thông (xem Q2, Q5).
- **Chu kỳ ngày chỉ mô tả.** Ở nhiều ô mùa × loại ngày, dải CI từng giờ (hình ở mục 3) rộng so với mức lên xuống của chính đường trung vị, và giờ đỉnh đổi giữa các phương án (mục 4). Không nên diễn giải từng đỉnh.
"""


def report(res: dict, extra: dict | None = None) -> str:
    t = res["tests"][["source", "variant", "test", "a_median", "b_median", "difference", "ci_low", "ci_high",
                      "percent_of_b", "a_days", "b_days", "verdict"]]
    m = res["monthly"]
    m = m[m.variant == "main"].pivot(index="month", columns="source", values="median").round(1).reset_index()
    p = res["peaks"]
    p = p[(p.variant == "main") & (p.source == "hanoi_network")]
    p = p[["season", "day_type", "peak", "hour", "value", "lowest_of_day", "highest_of_day", "at_edge"]]
    spread = res["peaks"][res["peaks"].source == "hanoi_network"]
    spread = (spread.pivot_table(index=["season", "day_type", "peak"], columns="variant", values="hour")
              .astype("Int64").reset_index())
    return "\n".join([
        "# Q1: PM2.5 theo mùa, ngày trong tuần, giờ trong ngày\n",
        "> File **sinh tự động** bởi `src/aqp/analysis/q1_cycles.py` (`aqp analysis q1`); đừng sửa tay. "
        "Cách tính được chốt trong `docs/problem.md` mục 2.1 trước khi chạy lần đầu.\n",
        f"Giai đoạn chính {FIRST:%d/%m/%Y} – {END - pd.Timedelta(days=1):%d/%m/%Y}. Đơn vị µg/m³. CI 95 % bằng "
        f"block bootstrap vòng: khối {BLOCK_DAYS} ngày lịch, {REPS:,} lần, seed {SEED}. Giờ ghi là **đầu** giờ đo.\n",
        "## 1. Hai kiểm định đã đăng ký\n",
        "`winter_minus_summer`: a = tháng 12/2024 và 1/2025, b = tháng 6–8/2024. "
        "`weekday_minus_weekend`: a = thứ Hai–thứ Sáu, b = thứ Bảy–Chủ nhật, bỏ kỳ nghỉ và ngày làm bù.\n",
        V.LEGEND, _table(t),
        V.direction_lines(V.direction_check(res["tests"], ["source", "test"], "difference", "ci_low", "ci_high"),
                          ["source", "test"]),
        "## 2. Trung vị ngày theo tháng (phương án chính)\n", _table(m),
        "![PM2.5 theo tháng](figures/q1_monthly.png)\n",
        "## 3. Chu kỳ ngày (mạng Hà Nội, phương án chính)\n",
        "Đỉnh là giờ cao nhất trong khoảng tìm: sáng 4–11 giờ, tối 15–23 giờ. `at_edge = True` nghĩa là giá trị "
        "lớn nhất nằm ở mép khoảng, tức không phải một đỉnh riêng.\n",
        _table(p), "![Chu kỳ ngày](figures/q1_diurnal.png)\n",
        "## 4. Giờ đỉnh theo từng phương án sensitivity\n", _table(spread),
        *(extras.report_sections(extra, _table) if extra is not None else []),
        f"## {8 if extra is not None else 5}. Giới hạn khi đọc\n", LIMITS])


def run(root: Path) -> None:
    p = root / "processed"
    daily = pd.read_parquet(p / "daily.parquet")
    hours = pd.read_parquet(p / "features_hourly.parquet", columns=["location_id", "source", "local_date",
                                                                     "local_hour", "season", "pm25", "pm25_qc"])
    events = pd.read_csv(root / "external" / "events.csv", parse_dates=["date_start", "date_end"])
    qc = pd.read_parquet(p / "hourly_qc.parquet")
    qc["utc"] = pd.to_datetime(qc.utc, utc=True)
    tiers = capture_table(qc, MAIN_START, MAIN_END)
    core = set(tiers[(tiers.parameter.astype(str) == "pm25") & (tiers.tier == "core")
                     & (tiers.source.astype(str) == "hanoi_network")].location_id)
    res = analyse(daily, hours, events, core)
    weather = pd.read_parquet(p / "weather_hourly.parquet")
    extra = second_part(daily, hours, events, weather)
    out = REPORTS_DIR / "q1"
    out.mkdir(parents=True, exist_ok=True)
    for name, df in {**res, **extra}.items():
        if "date" in df.columns:
            df = df.assign(date=df.date.dt.strftime("%Y-%m-%d"))
        df.round(2).to_csv(out / f"{name}.csv", index=False, lineterminator="\n")
    (REPORTS_DIR / "q1_cycles.md").write_text(report(res, extra), encoding="utf-8", newline="\n")
    figures(res, REPORTS_DIR / "figures", extra)
    cols = ["source", "variant", "test", "difference", "ci_low", "ci_high", "percent_of_b", "verdict"]
    print(f"core network stations: {len(core)}")
    print(res["tests"][cols].round(1).to_string(index=False))
    print(extra["gap_check"].round(2).to_string(index=False))
