"""Q1, second part: days of the week, intervals for the hourly curves, the missing-day check and the calendar.

Defined in docs/problem.md 2.1 ("Q1, additions") before it was first run, but AFTER the two registered
tests and the hourly medians had been seen. It adds no hypothesis test. Run by `aqp analysis q1`.

Reads   the tables of analysis/q1_cycles.py, plus <data>/processed/weather_hourly.parquet
Writes  reports/q1/by_weekday.csv, weekday_hour.csv, month_weekday_hour.csv, diurnal_ci.csv, gap_check.csv,
        calendar.csv, station_counts.csv
        reports/figures/q1_weekday.png, q1_calendar.png

Rules
  E1 weekday   median, quartiles and number of days of the city value per day of week (daily), per day of week
               x hour and per month x day of week x hour (hourly); holiday periods and make-up days left out (Y3)
  E2 diurnal   pointwise 95 % interval of each hourly median per season x day type (main variant): block
               bootstrap of calendar days, resampled within each contiguous stretch of the season. No interval
               for an hour with fewer than MIN_CI_DAYS days. Pointwise: not a band for the whole curve.
  E3 gaps      gap day = day of the main period without a hanoi_network city value. For each gap day with
               data in the other series: value minus the median of that series on the NON-gap days of the same
               month; the statistic is the median of these deviations, with a block bootstrap interval.
               Series: embassy daily PM2.5, and daily wind, rain, boundary layer of the ERA5 cell nearest the
               centre. An interval without 0 is a sign that losses are tied to that variable; one with 0 means
               "no sign found", not "no MNAR".
  E4 calendar  daily city value per source over the whole study window, with the number of network stations
"""
from pathlib import Path

import numpy as np
import pandas as pd

from aqp.analysis.stats import REPS, SEED, block_indices, bootstrap_ci
from aqp.config import HANOI_CENTER, STUDY_END, STUDY_START
from aqp.integrate.features_daily import daily_weather

MIN_CI_DAYS = 10
WEEKDAYS = ("T2", "T3", "T4", "T5", "T6", "T7", "CN")
GAP_SERIES = {"pm25_embassy": "PM2.5 ngày ở Đại sứ quán (µg/m³)", "wind_speed": "Gió trung bình ngày (m/s)",
              "rain": "Mưa cả ngày (mm)", "blh_day": "Lớp biên 9–17 giờ (m)"}
WHO_BINS = (15.0, 25.0, 37.5, 50.0, 75.0)  # WHO 2021 24-hour AQG and interim targets
WHO_LABELS = ("≤ 15", "15–25", "25–37,5", "37,5–50", "50–75", "> 75")
CALENDAR_COLORS = ("#86b6ef", "#5598e7", "#2a78d6", "#1c5cab", "#104281", "#0b1f3f")  # ordered, one hue


def spread(frame: pd.DataFrame, by: list) -> pd.DataFrame:
    """E1: median, quartiles and number of values of `pm25` per group."""
    g = frame.dropna(subset=["pm25"]).groupby(by).pm25
    out = pd.DataFrame({"median": g.median(), "q25": g.quantile(0.25), "q75": g.quantile(0.75), "days": g.size()})
    return out.reset_index()


def weekday_tables(city_day: pd.Series, city_hour: pd.DataFrame, label: pd.Series) -> dict:
    """E1. city_day: calendar-indexed; city_hour: date, local_hour, pm25; label: -1 = left out."""
    d = pd.DataFrame({"date": city_day.index, "pm25": city_day.to_numpy()})
    d = d[label.reindex(d.date).to_numpy() >= 0]
    h = city_hour[city_hour.date.map(label) >= 0]
    d = d.assign(weekday=d.date.dt.day_of_week + 1)
    h = h.assign(weekday=h.date.dt.day_of_week + 1, month=h.date.dt.strftime("%Y-%m"), hour=h.local_hour)
    return {"by_weekday": spread(d, ["weekday"]), "weekday_hour": spread(h, ["weekday", "hour"]),
            "month_weekday_hour": spread(h, ["month", "weekday", "hour"])}


def stretches(dates: pd.DatetimeIndex) -> list:
    """Contiguous runs of calendar days."""
    breaks = np.flatnonzero(np.diff(dates.to_numpy()) != np.timedelta64(1, "D")) + 1
    return [dates[i] for i in np.split(np.arange(len(dates)), breaks)]


def diurnal_ci(city_hour: pd.DataFrame, label: pd.Series, season_of_day: pd.Series, reps: int = REPS) -> pd.DataFrame:
    """E2. season_of_day: calendar-indexed season names."""
    wide = city_hour.pivot(index="date", columns="local_hour", values="pm25")
    wide = wide.reindex(index=season_of_day.index, columns=range(24))
    rows = []
    for season in sorted(season_of_day.unique()):
        parts = stretches(season_of_day.index[season_of_day == season])
        for day_type, code in (("weekday", 1), ("weekend", 0)):
            blocks = [np.where(label.reindex(p).to_numpy()[:, None] == code, wide.loc[p].to_numpy(dtype=float), np.nan)
                      for p in parts]
            every = np.vstack(blocks)
            days = (~np.isnan(every)).sum(axis=0)
            use = np.flatnonzero(days >= MIN_CI_DAYS)
            low, high, median = np.full(24, np.nan), np.full(24, np.nan), np.full(24, np.nan)
            median[days > 0] = np.nanmedian(every[:, days > 0], axis=0)
            if len(use):
                rng = np.random.default_rng(SEED)
                sims = np.empty((reps, len(use)))
                for r in range(reps):
                    sample = np.vstack([b[block_indices(len(b), rng)] for b in blocks])[:, use]
                    sims[r] = np.nanmedian(sample, axis=0)
                low[use], high[use] = np.nanquantile(sims, [0.025, 0.975], axis=0)
            rows += [{"season": season, "day_type": day_type, "hour": h, "median": median[h], "ci_low": low[h],
                      "ci_high": high[h], "days": int(days[h])} for h in range(24) if days[h] > 0]
    return pd.DataFrame(rows)


def _gap_statistic(values: np.ndarray, gap: np.ndarray, month: np.ndarray) -> float:
    deviations = []
    for m in np.unique(month):
        inside = month == m
        base = values[inside & ~gap]
        base = base[~np.isnan(base)]
        hit = values[inside & gap]
        hit = hit[~np.isnan(hit)]
        if len(base) and len(hit):
            deviations.append(hit - np.median(base))
    return float(np.median(np.concatenate(deviations))) if deviations else np.nan


def gap_check(network_day: pd.Series, series: dict, reps: int = REPS) -> pd.DataFrame:
    """E3. network_day and every series: calendar-indexed over the same days."""
    gap = network_day.isna().to_numpy()
    month = network_day.index.strftime("%Y%m").astype(int).to_numpy()
    rows = []
    for name, s in series.items():
        v = s.reindex(network_day.index).to_numpy(dtype=float)
        estimate = _gap_statistic(v, gap, month)
        lo, hi = bootstrap_ci(_gap_statistic, [(v, gap, month)], reps=reps)
        usual = float(np.nanmedian(v[~gap]))
        rows.append({"series": name, "gap_days": int(gap.sum()), "gap_days_with_data": int((gap & ~np.isnan(v)).sum()),
                     "median_deviation": estimate, "ci_low": lo, "ci_high": hi, "usual_level": usual,
                     "finding": "sign of non-random loss" if lo > 0 or hi < 0 else "no sign found"})
    return pd.DataFrame(rows)


def city_weather(weather: pd.DataFrame) -> pd.DataFrame:
    """Daily wind, rain, BLH (rule DF2) of one station in the ERA5 cell nearest the centre, indexed by date."""
    cells = weather[["location_id", "grid_lat", "grid_lon"]].drop_duplicates("location_id")
    distance = (cells.grid_lat - HANOI_CENTER[0]) ** 2 + (cells.grid_lon - HANOI_CENTER[1]) ** 2
    station = cells.loc[distance.idxmin(), "location_id"]
    d = daily_weather(weather[weather.location_id == station])
    return d.set_index(pd.to_datetime(d.local_date))


def calendar_values(daily: pd.DataFrame, min_stations: dict) -> tuple:
    """E4 -> (date x source city values over the study window, network stations with a valid day per date)."""
    days = pd.date_range(STUDY_START.date(), STUDY_END.date(), freq="D", inclusive="left")
    pm = daily[(daily.parameter.astype(str) == "pm25") & daily.value.notna()]
    values, counts = {}, None
    for source, minimum in min_stations.items():
        g = pm[pm.source.astype(str) == source].groupby("date").value.agg(["median", "size"])
        values[source] = g.loc[g["size"] >= minimum, "median"].reindex(days)
        if source == "hanoi_network":
            counts = g["size"].reindex(days, fill_value=0)
    return pd.DataFrame(values, index=days), counts


def _style(plt) -> None:
    surface, ink, ink2 = "#fcfcfb", "#0b0b0b", "#52514e"
    plt.rcParams.update({"figure.facecolor": surface, "axes.facecolor": surface, "savefig.facecolor": surface,
                         "font.family": ["Segoe UI", "DejaVu Sans"], "text.color": ink, "axes.labelcolor": ink2,
                         "xtick.color": ink2, "ytick.color": ink2, "axes.edgecolor": "#c3c2b7",
                         "axes.spines.top": False, "axes.spines.right": False, "axes.grid": False})


def weekday_figure(by_day: pd.DataFrame, by_hour: pd.DataFrame, folder: Path, plt) -> None:
    """by_day: main-variant rows with a source column; by_hour: network weekday x hour rows."""
    from matplotlib.colors import LinearSegmentedColormap

    _style(plt)
    fig = plt.figure(figsize=(10.5, 7.2))
    grid = fig.add_gridspec(2, 2, height_ratios=[1, 1.05])
    top = max(by_day.q75.max(), by_day["median"].max()) * 1.15
    for k, (source, title) in enumerate((("hanoi_network", "Mạng trạm Hà Nội"), ("us_embassy", "Trạm Đại sứ quán Mỹ"))):
        ax = fig.add_subplot(grid[0, k])
        g = by_day[by_day.source == source].set_index("weekday").reindex(range(1, 8))
        ax.vlines(range(7), g.q25, g.q75, color="#9ec5f4", linewidth=7)
        ax.plot(range(7), g["median"], "o", color="#1c5cab", markersize=8)
        for i, (value, n) in enumerate(zip(g["median"], g.days)):
            ax.annotate(f"{value:.0f}", (i, value), textcoords="offset points", xytext=(8, -3), fontsize=9)
            ax.annotate(f"n={n:.0f}", (i, 0), textcoords="offset points", xytext=(0, 4), ha="center", fontsize=8,
                        color="#898781")
        ax.set_title(f"{title}: theo thứ (chấm: trung vị, thanh: tứ phân vị)", loc="left", fontsize=10)
        ax.set_xticks(range(7), WEEKDAYS)
        ax.set_ylim(0, top)
        ax.grid(axis="y", color="#e1e0d9", linewidth=0.8)
        ax.set_ylabel("µg/m³")
    ax = fig.add_subplot(grid[1, :])
    cells = by_hour.pivot(index="weekday", columns="hour", values="median").reindex(index=range(1, 8),
                                                                                   columns=range(24))
    ramp = LinearSegmentedColormap.from_list("blue", ["#cde2fb", "#6da7ec", "#2a78d6", "#184f95", "#0d366b"])
    image = ax.imshow(cells.to_numpy(dtype=float), aspect="auto", cmap=ramp)
    ax.set_yticks(range(7), WEEKDAYS)
    ax.set_xticks(range(0, 24, 3), [str(h) for h in range(0, 24, 3)])
    ax.set_xlabel("Giờ Việt Nam (đầu giờ đo)")
    ax.set_title("Mạng trạm Hà Nội: trung vị theo thứ × giờ, gộp bốn mùa (thang màu không bắt đầu từ 0: "
                 "đậm nhạt phóng đại chênh lệch)", loc="left", fontsize=10)
    fig.colorbar(image, ax=ax, fraction=0.025, pad=0.01, label="µg/m³")
    fig.suptitle("PM2.5 theo thứ trong tuần, 2/2024–1/2025, bỏ kỳ nghỉ và ngày làm bù (chỉ mô tả)", x=0.01,
                 ha="left", fontsize=13)
    fig.tight_layout()
    fig.savefig(folder / "q1_weekday.png", dpi=150)
    plt.close(fig)


def calendar_figure(values: pd.DataFrame, counts: pd.Series, folder: Path, plt) -> None:
    from matplotlib.colors import BoundaryNorm, ListedColormap
    from matplotlib.patches import Patch, Rectangle

    _style(plt)
    months = pd.period_range(values.index.min(), values.index.max(), freq="M")
    row = {m: i for i, m in enumerate(months)}
    colors = ListedColormap(CALENDAR_COLORS)
    norm = BoundaryNorm([0, *WHO_BINS, 1e9], colors.N)
    fig, axes = plt.subplots(1, 3, figsize=(13, 12), sharey=True, gridspec_kw={"width_ratios": [1, 1, 0.28]})
    titles = {"hanoi_network": "Mạng trạm Hà Nội (trung vị các trạm)", "us_embassy": "Trạm Đại sứ quán Mỹ"}
    for ax, source in zip(axes, titles):
        for day, value in values[source].items():
            y, x = row[day.to_period("M")], day.day - 1
            if np.isnan(value):  # missing is drawn unlike any concentration: pale grey with a hatch
                ax.add_patch(Rectangle((x, y), 0.92, 0.92, facecolor="#efeee9", edgecolor="#c3c2b7",
                                       hatch="////", linewidth=0))
            else:
                ax.add_patch(Rectangle((x, y), 0.92, 0.92, facecolor=colors(norm(value)), linewidth=0))
        ax.set_xlim(0, 31)
        ax.set_ylim(len(months), 0)
        ax.set_title(titles[source], loc="left", fontsize=11)
        ax.set_xticks([0.46, 9.46, 19.46, 30.46], ["1", "10", "20", "31"])
        ax.set_xlabel("Ngày trong tháng")
        ax.spines["left"].set_visible(False)
    axes[0].set_yticks([i + 0.46 for i in range(len(months))], [f"{m.month}/{str(m.year)[2:]}" for m in months],
                       fontsize=8)
    stations = counts.groupby(counts.index.to_period("M")).median().reindex(months, fill_value=0)
    axes[2].barh([i + 0.46 for i in range(len(months))], stations, height=0.8, color="#898781")
    for i, v in enumerate(stations):
        axes[2].annotate(f"{v:.0f}", (v, i + 0.46), textcoords="offset points", xytext=(3, -3), fontsize=7)
    axes[2].set_title("Số trạm mạng có ngày hợp lệ\n(trung vị trong tháng)", loc="left", fontsize=9)
    handles = [Patch(color=c, label=f"{t} µg/m³") for c, t in zip(CALENDAR_COLORS, WHO_LABELS)]
    handles.append(Patch(facecolor="#efeee9", edgecolor="#c3c2b7", hatch="////", label="không có giá trị"))
    fig.legend(handles=handles, loc="lower center", ncols=7, frameon=False, fontsize=9)
    fig.suptitle("PM2.5 trung bình ngày, 11/2022–10/2026. Bậc màu theo mốc WHO 24 giờ. Chỉ mô tả: số trạm và "
                 "nguồn thay đổi theo thời gian", x=0.01, ha="left", fontsize=12)
    fig.tight_layout(rect=(0, 0.03, 1, 0.98))
    fig.savefig(folder / "q1_calendar.png", dpi=130)
    plt.close(fig)


def report_sections(extra: dict, table) -> list:
    """Markdown of the second part; `table` renders a DataFrame."""
    days = extra["by_weekday"].copy()
    days["weekday"] = days.weekday.map(dict(enumerate(WEEKDAYS, 1)))
    gaps = extra["gap_check"].copy()
    gaps["series"] = gaps.series.map(GAP_SERIES)
    return [
        "## 5. Theo thứ trong tuần (chỉ mô tả)\n",
        "Bỏ kỳ nghỉ và ngày làm bù. **Không kiểm định thứ nào khác thứ nào:** tìm khác biệt sau khi đã thấy số "
        "rất dễ chọn trúng dao động ngẫu nhiên. Bảng thứ × giờ và tháng × thứ × giờ nằm ở `reports/q1/` "
        "(`weekday_hour.csv`, `month_weekday_hour.csv`; mỗi ô tháng × thứ × giờ chỉ có vài ngày).\n",
        table(days[["source", "weekday", "median", "q25", "q75", "days"]]),
        "![Theo thứ](figures/q1_weekday.png)\n",
        "## 6. Những ngày cả mạng mất dữ liệu có khác thường không? (kiểm MNAR)\n",
        "Ngày trống = ngày của giai đoạn chính mà mạng Hà Nội không có giá trị thành phố. `median_deviation` = "
        "trung vị của (giá trị ngày trống − trung vị các ngày không trống cùng tháng). CI chứa 0 nghĩa là "
        "**không phát hiện** dấu hiệu, không phải đã chứng minh là mất ngẫu nhiên.\n",
        table(gaps),
        "## 7. Lịch 11/2022–10/2026 (chỉ mô tả, không kết luận xu hướng)\n",
        "![Calendar heatmap](figures/q1_calendar.png)\n",
    ]
