"""Q2: how much of the variation of Hanoi PM2.5 goes with the weather?

Method fixed in docs/problem.md 2.1 ("Q2") before any PM2.5 value was grouped by weather. Main period only,
one value per city day.

Reads   <data>/processed/daily.parquet, weather_hourly.parquet, hourly_qc.parquet (core tier)
        reports/weather_groups.csv               the cut points (integrate/features_daily.py, rule DF3)
Writes  reports/q2/group_counts.csv              days and weeks per season and group definition; no PM2.5 value
        reports/q2/contrasts.csv                 pooled bad-against-good ratios, per source and variant
        reports/q2/by_season.csv                 the same contrasts season by season (descriptive)
        reports/q2/three_conditions.csv          wind, rain and boundary layer together (descriptive)
        reports/q2/cells.csv                     season x wind x rain x boundary layer (descriptive)
        reports/q2/variance.csv                  variance explained beyond the season, per source and variant
        reports/q2/variance_by_season.csv
        reports/q2/rose.csv, rose_quadrants.csv  pollution rose tables
        reports/q2_weather.md                    the same results as a readable report (generated)
        reports/figures/q2_contrast.png, q2_rose.png   (needs matplotlib: pip install -e ".[analysis]")

Rules
  K1 day       PM2.5: the city value of Q1 (rule Y1). Weather: the ERA5 cell nearest the centre (rule DF2),
               the same for both sources; groups from the committed cut points (rule DF3).
  K2 counts    group_counts takes only a has-value flag per day, never a concentration.
  K3 contrast  per season r = ln(median bad / median good); pooled R = 100 x (exp(mean r) - 1) with equal
               weight per season. A season enters only if each group has >= MIN_DAYS days in >= MIN_WEEKS
               calendar weeks. The primary contrast needs all four seasons; variants pool those that qualify.
               primary: bad = wind and boundary layer both at or below the median, good = both above.
               rain (secondary): bad = dry day, good = rain >= 1 mm.
  K4 verdict   verdicts.py: "supported" if the 95 % interval and R are above 0, "contradicted" if both are
               below 0, else "not supported".
  K5 variance  y = ln(city PM2.5). Baseline: season mean. Model: mean of season x wind x rain x boundary
               layer (2 groups). Leave one calendar week out; a cell with no training day falls back to the
               season mean. R2 = 1 - SSE(model) / SSE(baseline), may be negative. The interval resamples
               the squared errors and keeps the predictions fixed.
  K6 interval  circular block bootstrap, 7 calendar days, resampled within each contiguous stretch of a season.
               A replicate that misses a group entirely has no ratio: it is left out and counted
               (empty_replicates); above MAX_EMPTY of the replicates the run stops.
  K7 rose      per season x 8 wind sectors: days, median, days per WHO 24-hour class. Descriptive.

CLI: aqp analysis q2
"""
from pathlib import Path

import numpy as np
import pandas as pd

from aqp.analysis.q1_cycles import CALENDAR, END, FIRST, MIN_STATIONS, SEASONS, city_daily
from aqp.analysis.q1_extras import CALENDAR_COLORS, WHO_BINS, WHO_LABELS, city_weather, stretches
from aqp.analysis import verdicts as V
from aqp.analysis.stats import BLOCK_DAYS, REPS, SEED, bootstrap_ci
from aqp.config import MAIN_END, MAIN_START, REPORTS_DIR
from aqp.integrate.features_daily import SECTORS, QUADRANTS, groups, season_of
from aqp.profiling.capture import table as capture_table

MIN_DAYS, MIN_WEEKS = 10, 4
MIN_CELL_DAYS = 5          # cells and wind sectors with fewer days get no median
MAX_EMPTY = 0.01           # K6: share of bootstrap replicates that may miss a group entirely
STEADY = 0.5               # problem.md 2.3: variant without days whose wind keeps changing direction
CELL = ("wind_m2", "rain_1mm", "blh_m2")
SEASON_VI = {"winter": "Đông", "spring": "Xuân", "summer": "Hè", "autumn": "Thu"}


def _three(g: str, high: int):
    return (lambda d: (d[f"wind_{g}"] == 1) & ~d.rain_1mm & (d[f"blh_{g}"] == 1),
            lambda d: (d[f"wind_{g}"] == high) & d.rain_1mm & (d[f"blh_{g}"] == high))


def _wind_blh(g: str, high: int):
    return (lambda d: (d[f"wind_{g}"] == 1) & (d[f"blh_{g}"] == 1),
            lambda d: (d[f"wind_{g}"] == high) & (d[f"blh_{g}"] == high))


def _rain(column: str):
    return (lambda d: ~d[column].astype(bool), lambda d: d[column].astype(bool))


def _unfavourable(d: pd.DataFrame) -> pd.Series:
    return (d.wind_m2 == 1).astype(int) + (~d.rain_1mm).astype(int) + (d.blh_m2 == 1).astype(int)


# every definition that was counted before choosing; value = (bad days, good days)
DEFINITIONS = {
    "three_terciles": _three("t3", 3),
    "three_2groups": _three("m2", 2),
    "all3_vs_at_most_1": (lambda d: _unfavourable(d) == 3, lambda d: _unfavourable(d) <= 1),
    "wind_blh_terciles": _wind_blh("t3", 3),
    "wind_blh_2groups": _wind_blh("m2", 2),
    "rain_1mm": _rain("rain_1mm"),
    "rain_01mm": _rain("rain_01mm"),
}
PRIMARY, SECONDARY = "wind_blh_2groups", "rain_1mm"


def weather_days(weather: pd.DataFrame, cuts: pd.DataFrame) -> pd.DataFrame:
    """K1: calendar-indexed daily weather of the central cell with its groups."""
    w = city_weather(weather).reindex(CALENDAR)
    if w.wind_speed.isna().any():
        raise SystemExit(f"{int(w.wind_speed.isna().sum())} days of the main period have no weather")
    w["season"] = season_of(CALENDAR).to_numpy()
    return groups(w, cuts)


def weeks(index: pd.DatetimeIndex) -> int:
    return index.to_period("W").nunique()


def group_counts(days: pd.DataFrame, has_value: pd.Series) -> pd.DataFrame:
    """K2. has_value: calendar-indexed booleans."""
    if has_value.dtype != bool:
        raise SystemExit("group_counts takes a has-value flag, not concentrations")
    d = days[has_value.reindex(days.index, fill_value=False).to_numpy()]
    rows = []
    for name, (bad, good) in DEFINITIONS.items():
        for season in SEASONS:
            s = d[d.season == season]
            a, b = s[bad(s)], s[good(s)]
            rows.append({"definition": name, "season": season, "days": len(s), "bad_days": len(a),
                         "bad_weeks": weeks(a.index), "good_days": len(b), "good_weeks": weeks(b.index),
                         "enough": min(len(a), len(b)) >= MIN_DAYS and min(weeks(a.index), weeks(b.index)) >= MIN_WEEKS})
    return pd.DataFrame(rows)


def season_stretches(season: pd.Series, name: str) -> list:
    return stretches(season.index[season == name])


def _median(x: np.ndarray) -> float:
    x = x[~np.isnan(x)]
    return float(np.median(x)) if len(x) else np.nan


def _segments(frame: pd.DataFrame, season: str, columns: list) -> list:
    return [tuple(frame.loc[p, c].to_numpy() for c in columns) for p in season_stretches(frame.season, season)]


def pooled_ratio(parts: list):
    """K3: a bootstrap statistic over (value, bad, good) triples; parts = number of stretches per season."""
    def stat(*arrays):
        at, logs = 0, []
        for n in parts:
            chunk = arrays[at:at + 3 * n]
            at += 3 * n
            value, bad, good = (np.concatenate(chunk[k::3]) for k in range(3))
            logs.append(np.log(_median(value[bad]) / _median(value[good])))
        return 100 * np.expm1(np.mean(logs))
    return stat


def verdict(estimate: float, low: float, high: float) -> str:
    """K4."""
    return V.from_interval(estimate, low, high)


def contrast(days: pd.DataFrame, city: pd.Series, definition: str, require_all: bool = False,
             reps: int = REPS) -> tuple:
    """K3 -> (pooled row, per-season rows). days may be a subset of the calendar (a variant's day filter)."""
    bad, good = DEFINITIONS[definition]
    frame = days[["season"]].copy()
    frame["value"] = city.reindex(days.index).to_numpy(dtype=float)
    frame["rainy"] = days.rain_1mm.to_numpy(dtype=float)
    has = frame.value.notna()
    frame["bad"] = (bad(days) & has).to_numpy(dtype=bool)
    frame["good"] = (good(days) & has).to_numpy(dtype=bool)
    frame = frame.reindex(CALENDAR)
    frame["season"] = season_of(CALENDAR).to_numpy()
    frame[["bad", "good"]] = frame[["bad", "good"]].fillna(False).astype(bool)
    used, segments, parts, rows = [], [], [], []
    for season in SEASONS:
        in_season = frame[frame.season == season]
        a, b = in_season[in_season.bad], in_season[in_season.good]
        enough = min(len(a), len(b)) >= MIN_DAYS and min(weeks(a.index), weeks(b.index)) >= MIN_WEEKS
        row = {"season": season, "bad_days": len(a), "good_days": len(b), "enough": enough,
               "rain_share_bad": a.rainy.mean(), "rain_share_good": b.rainy.mean()}
        if enough:
            seg = _segments(frame, season, ["value", "bad", "good"])
            missed = {}
            lo, hi = bootstrap_ci(pooled_ratio([len(seg)]), seg, reps=reps, max_empty=MAX_EMPTY, info=missed)
            ma, mb = a.value.median(), b.value.median()
            row |= {"bad_median": ma, "bad_q25": a.value.quantile(0.25), "bad_q75": a.value.quantile(0.75),
                    "good_median": mb, "good_q25": b.value.quantile(0.25), "good_q75": b.value.quantile(0.75),
                    "difference": ma - mb, "percent": 100 * (ma / mb - 1), "ci_low_percent": lo,
                    "ci_high_percent": hi, "empty_replicates": missed["empty"]}
            used.append(season)
            segments += seg
            parts.append(len(seg))
        rows.append(row)
    if require_all and len(used) < len(SEASONS):
        raise SystemExit(f"{definition}: only {used} reach {MIN_DAYS} days in {MIN_WEEKS} weeks per group")
    if not used:
        raise SystemExit(f"{definition}: no season reaches the minimum")
    stat = pooled_ratio(parts)
    estimate = float(stat(*[a for seg in segments for a in seg]))
    missed = {}
    lo, hi = bootstrap_ci(stat, segments, reps=reps, max_empty=MAX_EMPTY, info=missed)
    total = {"contrast": definition, "percent": estimate, "ci_low": lo, "ci_high": hi,
             "seasons": " ".join(used), "bad_days": sum(r["bad_days"] for r in rows if r["enough"]),
             "good_days": sum(r["good_days"] for r in rows if r["enough"]), "empty_replicates": missed["empty"],
             "verdict": verdict(estimate, lo, hi)}
    return total, pd.DataFrame(rows).assign(contrast=definition)


def cv_predictions(y: pd.Series, season: pd.Series, cell: pd.Series, week: pd.Series) -> pd.DataFrame:
    """K5: for every day, the season mean and the cell mean computed without that day's calendar week."""
    d = pd.DataFrame({"y": y, "season": season, "cell": cell, "week": week})
    d["base"], d["model"], d["fallback"] = np.nan, np.nan, False
    for w in d.week.unique():
        test, train = d.week == w, d[d.week != w]
        base = d.loc[test, "season"].map(train.groupby("season").y.mean())
        if base.isna().any():
            raise SystemExit(f"holding out week {w} leaves a season without any day")
        model = d.loc[test, "cell"].map(train.groupby("cell").y.mean())
        d.loc[test, "base"] = base.astype(float)
        d.loc[test, "fallback"] = model.isna()
        d.loc[test, "model"] = model.fillna(base).astype(float)
    return d


def _r2(sse_model: float, sse_base: float) -> float:
    return 1 - sse_model / sse_base


def _skill(*arrays) -> float:
    """Bootstrap statistic over (squared error of the model, of the baseline) pairs."""
    model, base = np.concatenate(arrays[0::2]), np.concatenate(arrays[1::2])
    return _r2(np.nansum(model), np.nansum(base))


def variance(days: pd.DataFrame, city: pd.Series, cell_columns: tuple = CELL, reps: int = REPS) -> tuple:
    """K5 -> (one row, per-season rows)."""
    d = days.assign(value=city.reindex(days.index).to_numpy(dtype=float)).dropna(subset=["value"])
    if (d.value <= 0).any():
        raise SystemExit("a city value is not positive: the logarithm is undefined")
    y = np.log(d.value)
    cell = d.season.astype(str)
    for c in cell_columns:
        cell = cell + "|" + d[c].astype(str)
    p = cv_predictions(y, d.season.astype(str), cell, pd.Series(d.index.to_period("W").astype(str), index=d.index))
    err = pd.DataFrame({"model": (p.y - p.model) ** 2, "base": (p.y - p.base) ** 2}).reindex(CALENDAR)
    calendar_season = pd.Series(season_of(CALENDAR).to_numpy(), index=CALENDAR)
    segments = [(err.loc[part, "model"].to_numpy(), err.loc[part, "base"].to_numpy())
                for s in SEASONS for part in season_stretches(calendar_season, s)]
    lo, hi = bootstrap_ci(_skill, segments, reps=reps)
    in_base = ((y - y.groupby(d.season).transform("mean")) ** 2).sum()
    in_model = ((y - y.groupby(cell).transform("mean")) ** 2).sum()
    row = {"days": len(d), "cells": cell.nunique(), "fallback_days": int(p.fallback.sum()),
           "r2_cv": _r2(err.model.sum(), err.base.sum()), "ci_low": lo, "ci_high": hi,
           "r2_in_sample": _r2(in_model, in_base),
           "season_share_in_sample": _r2(in_base, ((y - y.mean()) ** 2).sum())}
    by_season = []
    for s, g in p.groupby("season"):
        by_season.append({"season": s, "days": len(g), "fallback_days": int(g.fallback.sum()),
                          "r2_cv": _r2(((g.y - g.model) ** 2).sum(), ((g.y - g.base) ** 2).sum())})
    return row, pd.DataFrame(by_season)


def cells_table(days: pd.DataFrame, city: pd.Series) -> pd.DataFrame:
    """Season x wind x rain x boundary layer; no median below MIN_CELL_DAYS days."""
    d = days.assign(value=city.reindex(days.index).to_numpy(dtype=float)).dropna(subset=["value"])
    index = pd.MultiIndex.from_product([SEASONS, (1, 2), (False, True), (1, 2)], names=["season", *CELL])
    g = d.groupby(["season", *CELL]).value.agg(["size", "median"]).reindex(index)
    g["size"] = g["size"].fillna(0).astype(int)
    g.loc[g["size"] < MIN_CELL_DAYS, "median"] = np.nan
    return g.rename(columns={"size": "days"}).reset_index()


def rose_table(days: pd.DataFrame, city: pd.Series, column: str, sectors: tuple) -> pd.DataFrame:
    """K7."""
    d = days.assign(value=city.reindex(days.index).to_numpy(dtype=float)).dropna(subset=["value", column])
    d["who"] = pd.cut(d.value, [0, *WHO_BINS, np.inf], labels=list(WHO_LABELS))
    rows = []
    for season in SEASONS:
        s = d[d.season == season]
        for sector in sectors:
            g = s[s[column].astype(str) == sector]
            counts = g.who.value_counts()
            rows.append({"season": season, "sector": sector, "days": len(g),
                         "share_of_season": len(g) / len(s) if len(s) else np.nan,
                         "median": g.value.median() if len(g) >= MIN_CELL_DAYS else np.nan,
                         **{f"days_{label}": int(counts.get(label, 0)) for label in WHO_LABELS}})
    return pd.DataFrame(rows)


def analyse(daily: pd.DataFrame, days: pd.DataFrame, core: set, reps: int = REPS) -> dict:
    steady = days[days.wind_steadiness >= STEADY]
    counts, contrasts, by_season, three, cells, spread, spread_season, rose, rose4 = ([] for _ in range(9))
    for source in MIN_STATIONS:
        main = city_daily(daily, source)
        counts.append(group_counts(days, main.reindex(days.index).notna()).assign(source=source))
        series = {"main": (days, main), "qc_ok": (days, city_daily(daily, source, "value_ok")),
                  "steady_wind": (steady, main)}
        if source == "hanoi_network":
            series["core"] = (days, city_daily(daily, source, stations=core))
        for base, extra in ((PRIMARY, {"terciles": "wind_blh_terciles"}), (SECONDARY, {"rain_01mm": "rain_01mm"})):
            runs = [(v, d, c, base) for v, (d, c) in series.items()]
            runs += [(v, days, main, definition) for v, definition in extra.items()]
            for variant, d, city, definition in runs:
                total, seasons = contrast(d, city, definition, variant == "main", reps)
                role = "primary" if base == PRIMARY else "secondary"
                tags = {"source": source, "role": role, "variant": variant}
                contrasts.append({**tags, **total})
                by_season.append(seasons.assign(**tags))
        variants = [(v, d, c, CELL) for v, (d, c) in series.items()]
        variants += [("terciles", days, main, ("wind_t3", "rain_1mm", "blh_t3")),
                     ("with_wind_direction", days, main, (*CELL, "wd_q4")),
                     ("rain_01mm", days, main, ("wind_m2", "rain_01mm", "blh_m2"))]
        for variant, d, city, cell_columns in variants:
            row, seasons = variance(d, city, cell_columns, reps)
            spread.append({"source": source, "variant": variant, **row})
            spread_season.append(seasons.assign(source=source, variant=variant))
        for definition in ("three_2groups", "three_terciles"):
            bad, good = DEFINITIONS[definition]
            d = days.assign(value=main.reindex(days.index).to_numpy(dtype=float)).dropna(subset=["value"])
            table = group_counts(days, main.reindex(days.index).notna())
            for r in table[table.definition == definition].to_dict("records"):
                if r["enough"]:
                    s = d[d.season == r["season"]]
                    r |= {"bad_median": s[bad(s)].value.median(), "good_median": s[good(s)].value.median()}
                    r["percent"] = 100 * (r["bad_median"] / r["good_median"] - 1)
                three.append({**r, "source": source})
        cells.append(cells_table(days, main).assign(source=source))
        rose.append(rose_table(days, main, "wd_8", SECTORS).assign(source=source))
        rose4.append(rose_table(days, main, "wd_q4", QUADRANTS).assign(source=source))
    join = lambda parts: pd.concat(parts, ignore_index=True)
    three = pd.DataFrame(three)
    for column in ("bad_median", "good_median", "percent"):
        if column not in three:
            three[column] = np.nan
    return {"group_counts": join(counts), "contrasts": pd.DataFrame(contrasts), "by_season": join(by_season),
            "three_conditions": three, "cells": join(cells), "variance": pd.DataFrame(spread),
            "variance_by_season": join(spread_season), "rose": join(rose), "rose_quadrants": join(rose4)}


def figures(res: dict, folder: Path) -> None:
    try:
        import matplotlib
    except ImportError:
        raise SystemExit('figures need matplotlib: pip install -e ".[analysis]"') from None
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Patch

    surface, ink, ink2, grid = "#fcfcfb", "#0b0b0b", "#52514e", "#e1e0d9"
    plt.rcParams.update({"figure.facecolor": surface, "axes.facecolor": surface, "savefig.facecolor": surface,
                         "font.family": ["Segoe UI", "DejaVu Sans"], "text.color": ink, "axes.labelcolor": ink2,
                         "xtick.color": ink2, "ytick.color": ink2, "axes.edgecolor": "#c3c2b7",
                         "axes.spines.top": False, "axes.spines.right": False, "grid.color": grid,
                         "grid.linewidth": 0.8, "axes.axisbelow": True})
    folder.mkdir(parents=True, exist_ok=True)

    fig, (left, right) = plt.subplots(1, 2, figsize=(12.5, 5.6), gridspec_kw={"width_ratios": [1, 1.15]})
    s = res["by_season"]
    s = s[(s.source == "hanoi_network") & (s.variant == "main") & (s.contrast == PRIMARY)].set_index("season")
    s = s.reindex(SEASONS)
    for offset, key, color, label in ((-0.16, "bad", "#eb6834", "Gió yếu và lớp biên thấp"),
                                      (0.16, "good", "#2a78d6", "Gió mạnh và lớp biên cao")):
        x = np.arange(len(SEASONS)) + offset
        left.vlines(x, s[f"{key}_q25"].astype(float), s[f"{key}_q75"].astype(float), color=color, alpha=0.35,
                    linewidth=7)
        left.plot(x, s[f"{key}_median"], "o", color=color, markersize=8, label=label)
        for xi, value, n in zip(x, s[f"{key}_median"], s[f"{key}_days"]):
            left.annotate(f"{value:.0f}", (xi, value), textcoords="offset points", xytext=(7, -3), fontsize=9)
            left.annotate(f"n={n}", (xi, 0), textcoords="offset points", xytext=(0, 4), ha="center", fontsize=8,
                          color="#898781")
    left.set_xticks(np.arange(len(SEASONS)), [SEASON_VI[x] for x in SEASONS])
    left.set_ylim(0, 1.18 * max(s.bad_q75.max(), s.good_q75.max()))
    left.set_ylabel("PM2.5 ngày (µg/m³)")
    left.grid(axis="y")
    left.legend(frameon=False, fontsize=9, loc="upper center")
    left.set_title("Mạng Hà Nội: trung vị và tứ phân vị", loc="left", fontsize=10)

    names = {"main": "chính", "core": "tầng core", "qc_ok": "chỉ qc = ok", "steady_wind": "bỏ ngày gió đổi hướng",
             "terciles": "chia 3 mức", "rain_01mm": "mưa ≥ 0,1 mm"}
    role_names = {"primary": "Gió + lớp biên", "secondary": "Khô so với mưa"}
    source_names = {"hanoi_network": "Hà Nội", "us_embassy": "Đại sứ quán"}
    c = res["contrasts"]
    y, labels = 0, []
    for role in ("primary", "secondary"):
        rows = c[(c.role == role) & ((c.source == "hanoi_network") | (c.variant == "main"))]
        for r in rows.itertuples():
            color = "#1c5cab" if r.variant == "main" else "#898781"
            right.hlines(y, r.ci_low, r.ci_high, color=color, linewidth=2)
            right.plot(r.percent, y, "o", color=color, markersize=8)
            note = "" if len(r.seasons.split()) == 4 else f" ({len(r.seasons.split())} mùa)"
            labels.append((y, f"{role_names[role]} · {source_names[r.source]} · {names[r.variant]}{note}"))
            y += 1
        y += 0.8
    right.axvline(0, color=ink2, linewidth=1)
    right.set_yticks([p for p, _ in labels], [t for _, t in labels], fontsize=8)
    right.invert_yaxis()
    right.grid(axis="x")
    right.set_xlabel("Nhóm xấu cao hơn nhóm tốt (%), gộp trong mùa, CI 95 %")
    right.set_title("Gộp bốn mùa (đậm: phương án chính)", loc="left", fontsize=10)
    fig.suptitle("PM2.5 theo thời tiết trong cùng mùa, 2/2024–1/2025", x=0.01, ha="left", fontsize=13)
    fig.tight_layout()
    fig.savefig(folder / "q2_contrast.png", dpi=150)
    plt.close(fig)

    r = res["rose"]
    r = r[r.source == "hanoi_network"]
    fig, axes = plt.subplots(1, 4, figsize=(14, 4.8), subplot_kw={"projection": "polar"})
    angles = np.deg2rad(np.arange(8) * 45)
    top = r.days.max() * 1.08
    for ax, season in zip(axes, SEASONS):
        g = r[r.season == season].set_index("sector").reindex(SECTORS)
        base = np.zeros(8)
        for label, color in zip(WHO_LABELS, CALENDAR_COLORS):
            values = g[f"days_{label}"].to_numpy(dtype=float)
            ax.bar(angles, values, width=np.deg2rad(38), bottom=base, color=color, edgecolor=surface, linewidth=1)
            base += values
        ax.set_theta_zero_location("N")
        ax.set_theta_direction(-1)
        ax.set_xticks(angles, ["B", "ĐB", "Đ", "ĐN", "N", "TN", "T", "TB"], fontsize=9)
        ax.set_ylim(0, top)
        ax.set_rlabel_position(247)
        ax.tick_params(axis="y", labelsize=7)
        ax.set_title(f"{SEASON_VI[season]} ({int(g.days.sum())} ngày)", fontsize=10, pad=14)
    fig.legend(handles=[Patch(color=c, label=f"{t} µg/m³") for c, t in zip(CALENDAR_COLORS, WHO_LABELS)],
               loc="lower center", ncols=6, frameon=False, fontsize=9)
    fig.suptitle("Pollution rose, mạng Hà Nội: hướng gió thổi tới từ đâu. Độ dài = số ngày; màu = bậc PM2.5 ngày "
                 "theo mốc WHO 24 giờ", x=0.01, ha="left", fontsize=12)
    fig.tight_layout(rect=(0, 0.08, 1, 0.95))
    fig.savefig(folder / "q2_rose.png", dpi=150)
    plt.close(fig)


def _table(df: pd.DataFrame, digits: int = 1) -> str:
    def cell(v):
        if isinstance(v, (float, np.floating)):
            return "—" if np.isnan(v) else f"{v:.{digits}f}"
        return str(v)
    head = "| " + " | ".join(df.columns) + " |\n|" + "---|" * len(df.columns) + "\n"
    return head + "".join("| " + " | ".join(cell(v) for v in r) + " |\n" for r in df.itertuples(index=False))


LIMITS = """- **"Gắn với", không phải "do".** Đây là dữ liệu quan sát. Gió, mưa và lớp biên đi cùng khối khí, hướng gió, nhiệt độ và cả lịch hoạt động; phép so trong mùa không tách được các thứ đó.
- **Phần không giải thích được không phải "phần do con người".** Nó gồm nguồn thải, vận chuyển từ xa, thời tiết chưa đưa vào, sai số của ERA5 và của cảm biến, và việc chia nhóm thô.
- **Chia nhóm thô làm mất thông tin.** Một mô hình dùng giá trị liên tục có thể giải thích nhiều hơn; con số ở mục 4 chỉ nói về **cách chia nhóm này**.
- **Kiểm định chính không tách mưa.** Nhóm xấu và nhóm tốt đều gồm cả ngày mưa lẫn ngày khô, với tỷ lệ khác nhau (cột `rain_share_*` ở mục 2). Vì vậy con số của phép so chính không phải chênh lệch khi **giữ mưa như nhau**; mưa có thể làm nó lớn lên hoặc nhỏ đi.
- **Thiết kế đã đổi** so với bản đăng ký đầu tiên (đơn vị ngày, 2 nhóm, mưa tách riêng), dựa trên số ngày. Quyết định được đưa ra **sau** khi đã thấy kết quả Q1.
- **Thời tiết là của một ô ERA5** (mô hình tái phân tích), không phải đo tại trạm.
- **Một năm duy nhất**, mỗi mùa một lần. Nhóm trạm thay đổi theo ngày. Ngày cả mạng mất dữ liệu có gió yếu hơn (Q1), nên dữ liệu thiếu chưa chắc ngẫu nhiên.
- **Hai khoảng (chính và mưa) không hiệu chỉnh multiple comparisons.** Số liệu từng mùa, bảng tổ hợp, ba điều kiện và pollution rose chỉ mô tả.
- **CI của phương sai giải thích được** giữ nguyên các dự đoán, nên không gồm độ bất định của việc ước lượng trung bình; các tuần liền nhau cũng không hoàn toàn độc lập.
"""


def report(res: dict) -> str:
    c = res["contrasts"][["source", "role", "variant", "percent", "ci_low", "ci_high", "seasons", "bad_days",
                          "good_days", "empty_replicates", "verdict"]]
    s = res["by_season"]
    s = s[(s.variant == "main")][["source", "role", "season", "bad_days", "good_days", "bad_median",
                                  "good_median", "difference", "percent", "ci_low_percent", "ci_high_percent",
                                  "empty_replicates", "rain_share_bad", "rain_share_good"]]
    three = res["three_conditions"]
    three = three[three.source == "hanoi_network"][["definition", "season", "bad_days", "good_days", "enough",
                                                    "bad_median", "good_median", "percent"]]
    cells = res["cells"]
    cells = cells[cells.source == "hanoi_network"].drop(columns="source")
    rose = res["rose_quadrants"]
    rose = rose[rose.source == "hanoi_network"][["season", "sector", "days", "share_of_season", "median"]]
    v = res["variance"]
    vs = res["variance_by_season"]
    return "\n".join([
        "# Q2: thời tiết gắn với bao nhiêu biến động của PM2.5\n",
        "> File **sinh tự động** bởi `src/aqp/analysis/q2_weather.py` (`aqp analysis q2`); đừng sửa tay. "
        "Cách tính được chốt trong `docs/problem.md` mục 2.1 trước khi chạy.\n",
        f"Giai đoạn chính {FIRST:%d/%m/%Y} – {END - pd.Timedelta(days=1):%d/%m/%Y}, đơn vị là một ngày của thành "
        f"phố. CI 95 % bằng block bootstrap: khối {BLOCK_DAYS} ngày lịch, {REPS:,} lần, seed {SEED}.\n",
        "## 1. Nhóm xấu so với nhóm tốt, gộp trong mùa\n",
        "`percent` = nhóm xấu cao hơn nhóm tốt bao nhiêu %: trung bình log của tỷ lệ hai trung vị trong từng mùa, "
        "mỗi mùa trọng số bằng nhau. **primary**: xấu = gió và lớp biên đều ≤ trung vị của mùa, tốt = cả hai trên "
        "trung vị. **secondary**: xấu = ngày mưa < 1 mm, tốt = ngày mưa ≥ 1 mm. Phán quyết đã đăng ký là dòng `hanoi_network` · `primary` · `main`. `empty_replicates`: "
        "số lần lặp bootstrap không có ngày nào ở một nhóm, nên bị bỏ.\n",
        V.LEGEND, _table(c),
        V.direction_lines(V.direction_check(res["contrasts"], ["source", "role"], "percent", "ci_low", "ci_high"),
                          ["source", "role"]),
        "![Phép so xấu và tốt](figures/q2_contrast.png)\n",
        "## 2. Từng mùa (chỉ mô tả)\n",
        "`rain_share_*`: tỷ lệ ngày mưa ≥ 1 mm trong nhóm (cột mô tả, thêm sau khi đã thấy kết quả; không đổi "
        "phép tính nào).\n", _table(s, 2),
        "## 3. Đủ ba điều kiện, và bảng tổ hợp (chỉ mô tả)\n",
        f"Xấu = gió thấp, không mưa, lớp biên thấp; tốt = ngược cả ba. Chỉ ghi trung vị khi mỗi nhóm có ≥ "
        f"{MIN_DAYS} ngày thuộc ≥ {MIN_WEEKS} tuần. Mạng Hà Nội:\n", _table(three),
        f"Mọi tổ hợp, mạng Hà Nội (nhóm 1 = ≤ trung vị; ô dưới {MIN_CELL_DAYS} ngày không ghi trung vị):\n",
        _table(cells),
        "## 4. Thời tiết giải thích thêm được bao nhiêu\n",
        "`r2_cv`: mức giảm sai số bình phương (trên ln PM2.5) khi biết thêm nhóm thời tiết, so với chỉ biết mùa, "
        "đo trên **tuần không dùng để tính trung bình**. `r2_in_sample`: cùng phép tính trên chính dữ liệu (cao "
        "hơn thực lực). `season_share_in_sample`: phần mà riêng mùa giải thích, đo trên chính dữ liệu. "
        "`fallback_days`: ngày phải dùng trung bình mùa vì tổ hợp không còn ngày nào để học.\n",
        _table(v, 2), "Từng mùa, mạng Hà Nội, phương án chính (chỉ mô tả):\n",
        _table(vs[(vs.source == "hanoi_network") & (vs.variant == "main")][["season", "days", "fallback_days",
                                                                            "r2_cv"]], 2),
        "## 5. Pollution rose (chỉ mô tả)\n",
        "![Pollution rose](figures/q2_rose.png)\n",
        f"4 góc phần tư, mạng Hà Nội (hướng dưới {MIN_CELL_DAYS} ngày không ghi trung vị). Bảng 8 hướng ở "
        "`reports/q2/rose.csv`.\n", _table(rose, 2),
        "## 6. Số ngày theo từng cách định nghĩa nhóm\n",
        "`reports/q2/group_counts.csv`: đếm chỉ bằng cờ \"ngày có giá trị\". Đây là căn cứ để chọn phép so.\n",
        "## 7. Giới hạn khi đọc\n", LIMITS])


def run(root: Path) -> None:
    p = root / "processed"
    daily = pd.read_parquet(p / "daily.parquet")
    cuts = pd.read_csv(REPORTS_DIR / "weather_groups.csv")
    days = weather_days(pd.read_parquet(p / "weather_hourly.parquet"), cuts)
    qc = pd.read_parquet(p / "hourly_qc.parquet")
    qc["utc"] = pd.to_datetime(qc.utc, utc=True)
    tiers = capture_table(qc, MAIN_START, MAIN_END)
    core = set(tiers[(tiers.parameter.astype(str) == "pm25") & (tiers.tier == "core")
                     & (tiers.source.astype(str) == "hanoi_network")].location_id)
    res = analyse(daily, days, core)
    out = REPORTS_DIR / "q2"
    out.mkdir(parents=True, exist_ok=True)
    for name, df in res.items():
        df.round(3).to_csv(out / f"{name}.csv", index=False, lineterminator="\n")
    (REPORTS_DIR / "q2_weather.md").write_text(report(res), encoding="utf-8", newline="\n")
    figures(res, REPORTS_DIR / "figures")
    print(f"core network stations: {len(core)}")
    cols = ["source", "role", "variant", "percent", "ci_low", "ci_high", "seasons", "verdict"]
    print(res["contrasts"][cols].round(1).to_string(index=False))
    print(res["variance"].round(3).to_string(index=False))
