"""Q4: when human activity drops (Tet, holidays), by how much does PM2.5 change once the weather is matched?

Method fixed in docs/problem.md 1.5 (Q4, points 1-8) before any event day was compared with its controls.

Reads   <data>/processed/features_daily.parquet, features_hourly.parquet, hourly_qc.parquet (core tier)
        <data>/external/events.csv
Writes  reports/q4/matching.csv      matched effect, raw effect and their placebo intervals, every variant
        reports/q4/regression.csv    the log-linear cross-check
        reports/q4/weekend.csv       the weekend level of the dose-response
        reports/q4/tests.csv         verdicts for hypotheses (a), (b), (c)
        reports/q4/balance.csv       weather and fires of matched event days against their controls
        reports/q4/placebo.csv       the placebo estimates of the main variant (for the figure)
        reports/q4/new_year_eve.csv  hourly city PM2.5 around the Tet 2025 fireworks (descriptive)
        reports/q4_holidays.md       the same results as a readable report (generated)
        reports/figures/q4_effects.png   (needs matplotlib: pip install -e ".[analysis]")

Rules
  H1 special    every events.csv period, every make-up working day and the TET_GAP_DAYS before each Tet:
                never a control day, never inside a placebo period.
  H2 effect     per matched event station-day d = ln(PM2.5) - mean ln(PM2.5) of its controls: same station,
                +-WINDOW_DAYS around the period, equal on every matching key, >= MIN_CONTROLS days (rules M1-M4
                of profiling/matchability.py). E = exp(mean d) - 1. Raw: on the same station-days, controls are
                every valid non-special day of the station in the window. D = mean d (matched) - mean d (raw).
  H3 new year   the lunar new year day (fireworks after midnight) is left out of the Tet days; variant keeps it.
  H4 placebo    every run of calendar days as long as the event, starting 2024-02-01 and ending by 2025-03-15,
                touching no special day, with the same day offsets left out, computed exactly like the event.
                Kept if it matches >= PLACEBO_SHARE of the event's matched station-days. Interval on the log
                scale [est - q97.5, est - q2.5] of the placebo estimates; none below MIN_PLACEBOS.
  H5 verdicts   verdicts.py. (a) E < 0: supported / not supported / contradicted by its interval; "methods
                disagree" if supported but the regression has the other sign. (b) D > 0, the same way.
                (c) point rule: consistent if the point estimates order the drops Tet > 5-day holiday > weekend.
  H6 weekend    every non-special Saturday and Sunday of the main period, every network station, matched to
                non-special Monday-Friday days as in H2; interval by a block bootstrap of calendar weeks.
  H7 regression ln PM2.5 ~ station + month + wind_t3 + blh_t3 + rain_1mm + wd_q4 + ln(1 + upwind fires)
                + Tet + 5-day holiday + weekend + other special days + pre-Tet days, 2024-02-01 .. 2025-03-15,
                fire outage days and the lunar new year day dropped. Tet and holiday intervals by placebo
                (an indicator for the placebo period); weekend interval by a 7-day block bootstrap of days.
CLI: aqp analysis q4
"""
from pathlib import Path

import numpy as np
import pandas as pd

from aqp.analysis import verdicts as V
from aqp.analysis.stats import REPS, SEED, block_indices, bootstrap_ci
from aqp.config import MAIN_END, MAIN_START, REPORTS_DIR
from aqp.integrate.features_daily import season_of
from aqp.profiling.capture import table as capture_table
from aqp.profiling.matchability import EVENTS, MIN_CONTROLS, SCHEMES, TET_GAP_DAYS, WINDOW_DAYS, panel, window_of

FIRST = pd.Timestamp(MAIN_START.date())
MAIN_LAST = pd.Timestamp(MAIN_END.date()) - pd.Timedelta(days=1)
LAST = pd.Timestamp("2025-03-15")   # problem.md Q4 point 2: Tet 2025 controls may run to here
PLACEBO_SHARE, MIN_PLACEBOS = 0.5, 50
WEEK_BLOCK = 4
SOURCES = ("hanoi_network", "us_embassy")
REG_FACTORS = ("wind_t3", "blh_t3", "wd_q4")
NAMES = {"tet_2025": "Tết 2025", "le_30_4_2024": "Lễ 30/4/2024", "weekend": "Cuối tuần"}


def is_tet(name) -> bool:
    """A lunar new year period. tet_duong_lich_* (1 January) is not one; same test as rule M3."""
    return str(name).startswith("tet_2")


def special_days(events: pd.DataFrame) -> set:
    """H1."""
    out = set()
    for r in events.itertuples():
        out |= set(pd.date_range(r.date_start, r.date_end))
        if is_tet(r.event):
            out |= set(pd.date_range(r.date_start - pd.Timedelta(days=TET_GAP_DAYS), periods=TET_GAP_DAYS))
    for cell in events.get("makeup_workdays", pd.Series(dtype=object)).dropna().astype(str):
        out |= {pd.Timestamp(x.strip()) for x in cell.split(";") if x.strip()}
    return out


def dropped_offsets(event: pd.Series, keep_new_year: bool = False) -> tuple:
    """H3: day offsets (from the start) left out of the event days."""
    if keep_new_year or pd.isna(event.get("lunar_new_year_day")):
        return ()
    return ((pd.Timestamp(event.lunar_new_year_day) - event.date_start).days,)


def prepare(days: pd.DataFrame, column: str = "pm25") -> pd.DataFrame:
    """Station-days with date, y = ln(value) (NaN if not valid) and string keys that keep missing as <NA>."""
    d = days.copy()
    d["date"] = pd.to_datetime(d.local_date)
    v = d[column].where(d.pm25.notna())
    if (v <= 0).any():
        raise SystemExit(f"{int((v <= 0).sum())} station-days have PM2.5 <= 0: the logarithm is undefined")
    d["y"] = np.log(v)
    for k in {k for keys in SCHEMES.values() for k in keys}:
        d[k] = d[k].astype("string")
    return d


def effects(st: pd.DataFrame, start: pd.Timestamp, end: pd.Timestamp, drop: tuple, keys: tuple,
            special: set, window: int = WINDOW_DAYS) -> dict | None:
    """H2 for one period [start, end] of one source and panel; `window` days on each side."""
    pad = pd.Timedelta(days=window)
    w = st[(st.date >= start - pad) & (st.date <= end + pad)]
    period = (w.date >= start) & (w.date <= end)
    left_out = w.date.isin([start + pd.Timedelta(days=o) for o in drop])
    target = w[period & ~left_out & w.y.notna()]
    pool = w[~period & ~w.date.isin(special) & w.y.notna()]
    if target.empty or pool.empty:
        return None
    raw = target.y - target.location_id.map(pool.groupby("location_id").y.mean())
    cols = ["location_id", *keys]
    t = target.dropna(subset=list(keys))[cols].reset_index()
    m = t.merge(pool.dropna(subset=list(keys))[[*cols, "y"]], on=cols)
    g = m.groupby("index").y.agg(["mean", "size"])
    g = g[g["size"] >= MIN_CONTROLS]
    if g.empty:
        return {"event_station_days": len(target), "matched": 0}
    d = target.y.loc[g.index] - g["mean"]
    return {"event_station_days": len(target), "matched": len(g), "matched_dates": target.date[g.index].nunique(),
            "matched_stations": target.location_id[g.index].nunique(), "median_controls": float(g["size"].median()),
            "adj": float(d.mean()), "raw": float(raw.loc[g.index].mean()), "index": g.index}


def placebo_starts(length: int, special: set, first: pd.Timestamp = FIRST, last: pd.Timestamp = LAST) -> list:
    """H4: start dates of every run of `length` days inside [first, last] that touches no special day."""
    starts = []
    for s in pd.date_range(first, last - pd.Timedelta(days=length - 1)):
        if not any(s + pd.Timedelta(days=i) in special for i in range(length)):
            starts.append(s)
    return starts


def interval(estimate: float, errors: np.ndarray) -> tuple:
    """H4: placebo interval on the log scale; NaN with too few placebos."""
    if len(errors) < MIN_PLACEBOS:
        return np.nan, np.nan
    q_low, q_high = np.quantile(errors, [0.025, 0.975])
    return estimate - q_high, estimate - q_low


def pct(x: float) -> float:
    return 100 * np.expm1(x)


def match_event(st: pd.DataFrame, event: pd.Series, keys: tuple, special: set, drop: tuple,
                starts: list, seasons: set | None = None) -> tuple:
    """H2 + H4 for one event -> (summary row, placebo frame)."""
    length = (event.date_end - event.date_start).days + 1
    real = effects(st, event.date_start, event.date_end, drop, keys, special)
    if real is None or real["matched"] == 0:
        return {"event_station_days": 0 if real is None else real["event_station_days"], "matched": 0}, None
    rows = []
    for s in starts:
        e = s + pd.Timedelta(days=length - 1)
        p = effects(st, s, e, drop, keys, special)
        if p is not None and p["matched"] >= PLACEBO_SHARE * real["matched"]:
            rows.append({"start": s, "adj": p["adj"], "raw": p["raw"], "diff": p["adj"] - p["raw"],
                         "same_season": set(season_of(pd.date_range(s, e))) <= seasons if seasons else False})
    plac = pd.DataFrame(rows, columns=["start", "adj", "raw", "diff", "same_season"])
    out = {k: real[k] for k in ("event_station_days", "matched", "matched_dates", "matched_stations",
                                "median_controls")}
    diff = real["adj"] - real["raw"]
    for tag, sub in (("", plac), ("_same_season", plac[plac.same_season])):
        lo, hi = interval(real["adj"], sub.adj.to_numpy())
        dlo, dhi = interval(diff, sub["diff"].to_numpy())
        out |= {f"placebos{tag}": len(sub), f"ci_low{tag}": pct(lo), f"ci_high{tag}": pct(hi),
                f"diff_ci_low{tag}": dlo, f"diff_ci_high{tag}": dhi}
    out |= {"effect": pct(real["adj"]), "raw_effect": pct(real["raw"]), "diff": diff, "_index": real["index"]}
    return out, plac


def balance(st: pd.DataFrame, raw_days: pd.DataFrame, event: pd.Series, keys: tuple, special: set,
            drop: tuple) -> pd.DataFrame:
    """Continuous weather and fires of matched event station-days against the mean of their own controls."""
    pad = pd.Timedelta(days=WINDOW_DAYS)
    w = st[(st.date >= event.date_start - pad) & (st.date <= event.date_end + pad)]
    period = (w.date >= event.date_start) & (w.date <= event.date_end)
    left = w.date.isin([event.date_start + pd.Timedelta(days=o) for o in drop])
    target = w[period & ~left & w.y.notna()].dropna(subset=list(keys))
    pool = w[~period & ~w.date.isin(special) & w.y.notna()].dropna(subset=list(keys))
    cols = ["location_id", *keys]
    m = target[cols].reset_index().merge(pool[cols].reset_index().rename(columns={"index": "ctrl"}), on=cols)
    m = m[m.groupby("index").ctrl.transform("size") >= MIN_CONTROLS]
    vars_ = ["wind_speed", "rain", "blh_day", "fires_up_day"]
    v = raw_days[vars_].astype(float)
    ev = v.loc[m["index"].unique()].mean()
    ct = v.loc[m.ctrl].set_axis(m["index"].to_numpy()).groupby(level=0).mean().mean()
    return pd.DataFrame({"variable": vars_, "event_mean": ev.to_numpy(), "control_mean": ct.to_numpy()})


def weekend(st: pd.DataFrame, keys: tuple, special: set, reps: int = REPS) -> dict:
    """H6."""
    pad = pd.Timedelta(days=WINDOW_DAYS)
    base = st[st.y.notna() & ~st.date.isin(special)]
    target = base[(base.date >= FIRST) & (base.date <= MAIN_LAST) & (base.date.dt.day_of_week >= 5)]
    pool = base[(base.date >= FIRST - pad) & (base.date <= MAIN_LAST + pad) & (base.date.dt.day_of_week < 5)]
    cols = ["location_id", *keys]
    t = target.dropna(subset=list(keys))[[*cols, "date", "y"]].reset_index()
    m = t.merge(pool.dropna(subset=list(keys))[[*cols, "date", "y"]], on=cols, suffixes=("", "_c"))
    m = m[(m.date_c - m.date).abs() <= pad]
    g = m.groupby("index").agg(y=("y", "first"), yc=("y_c", "mean"), n=("y_c", "size"), date=("date", "first"))
    g = g[g.n >= MIN_CONTROLS]
    g["d"] = g.y - g.yc
    week = ((g.date - FIRST).dt.days // 7).to_numpy()
    n_weeks = (MAIN_LAST - FIRST).days // 7 + 1
    sums = np.bincount(week, weights=g.d.to_numpy(), minlength=n_weeks)
    counts = np.bincount(week, minlength=n_weeks).astype(float)
    stat = lambda s, c: s.sum() / c.sum() if c.sum() else np.nan
    lo, hi = bootstrap_ci(stat, [(sums, counts)], reps=reps, block=WEEK_BLOCK)
    return {"event_station_days": len(target), "matched": len(g), "matched_dates": g.date.nunique(),
            "matched_stations": g.index.map(target.location_id).nunique(), "effect": pct(g.d.mean()),
            "ci_low": pct(lo), "ci_high": pct(hi)}


def design(st: pd.DataFrame, events: pd.DataFrame, special: set, station_fe: bool, with_fire: bool = True):
    """H7 -> (rows, X with named columns, y)."""
    period = lambda name: set().union(*[set(pd.date_range(r.date_start, r.date_end))
                                        for r in events[events.event.map(lambda e: e.startswith(name) and
                                                                         (name != "tet_" or is_tet(e)))].itertuples()])
    nye = {pd.Timestamp(x) for x in events.lunar_new_year_day.dropna()}
    d = st[st.y.notna() & (st.date >= FIRST) & (st.date <= LAST) & ~st.date.isin(nye) & st.wd_q4.notna()]
    if with_fire:
        d = d[~d.fire_missing.astype(bool)]
    tet, le = period("tet_"), period("le_")
    pre = set().union(*[set(pd.date_range(r.date_start - pd.Timedelta(days=TET_GAP_DAYS), periods=TET_GAP_DAYS))
                        for r in events[events.event.map(is_tet)].itertuples()])
    X = pd.DataFrame({"intercept": 1.0}, index=d.index)
    parts = [d.date.dt.strftime("%Y-%m").rename("month"), *(d[f] for f in REG_FACTORS)]
    if station_fe:
        parts.insert(0, d.location_id.astype(str).rename("station"))
    for p in parts:
        X = X.join(pd.get_dummies(p, prefix=p.name, drop_first=True, dtype=float))
    X["rain"] = (d.rain_1mm == "True").astype(float)
    if with_fire:
        X["log_fires"] = np.log1p(d.fires_up_day.astype(float))
    X["tet"] = d.date.isin(tet).astype(float)
    X["le5"] = d.date.isin(le).astype(float)
    X["weekend"] = ((d.date.dt.day_of_week >= 5) & ~d.date.isin(special)).astype(float)
    X["other_special"] = (d.date.isin(special) & ~d.date.isin(tet | le | pre)).astype(float)
    X["pre_tet"] = d.date.isin(pre).astype(float)
    return d, X, d.y.to_numpy()


def _fit(X: np.ndarray, y: np.ndarray) -> np.ndarray:
    return np.linalg.lstsq(X, y, rcond=None)[0]


def regression(st: pd.DataFrame, events: pd.DataFrame, special: set, station_fe: bool,
               with_fire: bool = True, reps: int = REPS) -> pd.DataFrame:
    """H7: Tet and holiday by placebo, weekend by block bootstrap of days."""
    d, X, y = design(st, events, special, station_fe, with_fire)
    names = list(X.columns)
    A = X.to_numpy()
    beta = _fit(A, y)
    rows = []
    for col, name in (("tet", "tet_2025"), ("le5", "le_30_4_2024")):
        event = events[events.event == name].iloc[0]
        length = (event.date_end - event.date_start).days + 1
        drop = dropped_offsets(event)
        real_rows = int(((d.date >= event.date_start) & (d.date <= event.date_end)).sum())
        errs = []
        for s in placebo_starts(length, special):
            days = {s + pd.Timedelta(days=i) for i in range(length) if i not in drop}
            ind = d.date.isin(days).to_numpy(dtype=float)
            if ind.sum() < PLACEBO_SHARE * real_rows:
                continue
            errs.append(_fit(np.column_stack([A, ind]), y)[-1])
        b = beta[names.index(col)]
        lo, hi = interval(b, np.array(errs))
        rows.append({"term": name, "station_days": int(X[col].sum()), "effect": pct(b), "ci_low": pct(lo),
                     "ci_high": pct(hi), "placebos": len(errs), "interval": "placebo"})
    # weekend: 7-day block bootstrap of calendar days, all rows of a day together
    calendar = pd.date_range(FIRST, LAST)
    by_day = [np.flatnonzero((d.date == day).to_numpy()) for day in calendar]
    rng = np.random.default_rng(SEED)
    k = names.index("weekend")
    sims = []
    for _ in range(reps):
        idx = np.concatenate([by_day[i] for i in block_indices(len(calendar), rng)])
        sims.append(_fit(A[idx], y[idx])[k])
    lo, hi = np.quantile(sims, [0.025, 0.975])
    rows.append({"term": "weekend", "station_days": int(X.weekend.sum()), "effect": pct(beta[k]), "ci_low": pct(lo),
                 "ci_high": pct(hi), "placebos": np.nan, "interval": "block bootstrap"})
    tet_years = d.date[X.tet == 1].dt.year.value_counts().sort_index()
    out = pd.DataFrame(rows)
    out["rows"], out["tet_rows_by_year"] = len(d), " ".join(f"{y}:{n}" for y, n in tet_years.items())
    return out


def new_year_eve(hours: pd.DataFrame, events: pd.DataFrame) -> pd.DataFrame:
    """Descriptive: city median PM2.5 per hour from 18:00 the day before the lunar new year to 06:00 on it."""
    day = pd.Timestamp(events.set_index("event").lunar_new_year_day["tet_2025"])
    h = hours[hours.pm25.notna() & (hours.pm25_qc.astype(str) != "invalid")].copy()
    h["t"] = pd.to_datetime(h.local_date) + pd.to_timedelta(h.local_hour, unit="h")
    h = h[(h.t >= day - pd.Timedelta(hours=6)) & (h.t <= day + pd.Timedelta(hours=6))]
    g = h.groupby([h.source.astype(str), "t"]).pm25.agg(["median", "size"]).reset_index()
    g = g[(g.source == "us_embassy") | (g["size"] >= 3)]
    return g.rename(columns={"size": "stations", "t": "local_time"})


def analyse(days: pd.DataFrame, events: pd.DataFrame, core: set, hours: pd.DataFrame | None = None,
            reps: int = REPS) -> dict:
    special = special_days(events)
    data = {"main": prepare(days), "qc_ok": prepare(days, "pm25_ok")}
    matching, placebo, bal, tests = [], [], [], []
    main_effects = {}
    for name, share in EVENTS.items():
        event = events[events.event == name].iloc[0]
        length = (event.date_end - event.date_start).days + 1
        seasons = set(season_of(pd.date_range(event.date_start, event.date_end)))
        w = window_of(data["main"].assign(pm25_hours=days.pm25_hours), event)
        stations = panel(w, event, share)
        drop = dropped_offsets(event)
        variants = [(f"scheme_{s}" if s != "main" else "main", "main", keys, None, drop)
                    for s, keys in SCHEMES.items()]
        variants += [("qc_ok", "qc_ok", SCHEMES["main"], None, drop), ("core", "main", SCHEMES["main"], core, drop)]
        if drop:
            variants.append(("keep_new_year", "main", SCHEMES["main"], None, ()))
        for source in SOURCES:
            for variant, table, keys, only, dr in variants:
                if only is not None and source != "hanoi_network":
                    continue
                st = data[table]
                keep = set(stations) & (only if only is not None else set(stations))
                st = st[st.location_id.isin(keep) & (st.source.astype(str) == source)]
                if st.empty:
                    continue
                starts = placebo_starts(length, special)
                row, plac = match_event(st, event, keys, special, dr, starts, seasons)
                index = row.pop("_index", None)
                matching.append({"event": name, "source": source, "variant": variant, "panel_stations": len(keep),
                                 **row})
                if variant == "main" and plac is not None:
                    placebo.append(plac.assign(event=name, source=source))
                    main_effects[(name, source)] = row
                    bal.append(balance(st, days, event, keys, special, dr).assign(event=name, source=source))
    m = pd.DataFrame(matching)
    weekends, regs = [], []
    for source in SOURCES:
        st = data["main"][data["main"].source.astype(str) == source]
        weekends.append({"source": source, **weekend(st, SCHEMES["main"], special, reps)})
        for fire in (True, False):
            regs.append(regression(st, events, special, source == "hanoi_network", fire, reps)
                        .assign(source=source, model="with_fire" if fire else "no_fire"))
    wk = pd.DataFrame(weekends)
    reg = pd.concat(regs, ignore_index=True)
    for source in SOURCES:
        main = m[(m.source == source) & (m.variant == "main")].set_index("event")
        r = reg[(reg.source == source) & (reg.model == "with_fire")].set_index("term")
        for name in EVENTS:
            if name not in main.index or main.loc[name].matched == 0:
                continue
            e = main.loc[name]
            a = V.from_interval(e.effect, e.ci_low, e.ci_high, direction=-1)
            same = np.sign(r.loc[name, "effect"]) == np.sign(e.effect)
            verdict = "methods disagree" if a == V.SUPPORTED and not same else a
            tests.append({"source": source, "hypothesis": "a_decrease", "event": name, "estimate": e.effect,
                          "ci_low": e.ci_low, "ci_high": e.ci_high, "regression": r.loc[name, "effect"],
                          "verdict": verdict})
            tests.append({"source": source, "hypothesis": "b_adjusted_smaller", "event": name, "estimate": e["diff"],
                          "ci_low": e.diff_ci_low, "ci_high": e.diff_ci_high, "regression": np.nan,
                          "verdict": V.from_interval(e["diff"], e.diff_ci_low, e.diff_ci_high)})
        drops = {n: -main.loc[n].effect for n in EVENTS if n in main.index and main.loc[n].matched}
        drops["weekend"] = -wk.set_index("source").loc[source, "effect"]
        order = len(drops) == 3 and drops["tet_2025"] > drops["le_30_4_2024"] > drops["weekend"]
        tests.append({"source": source, "hypothesis": "c_dose_order", "event": "tet > le > weekend",
                      "estimate": np.nan, "ci_low": np.nan, "ci_high": np.nan, "regression": np.nan,
                      "verdict": V.CONSISTENT if order else V.INCONSISTENT,
                      "drops": " ".join(f"{k}:{v:.1f}" for k, v in drops.items())})
    out = {"matching": m, "regression": reg, "weekend": wk, "tests": pd.DataFrame(tests),
           "balance": pd.concat(bal, ignore_index=True) if bal else pd.DataFrame(),
           "placebo": pd.concat(placebo, ignore_index=True) if placebo else pd.DataFrame()}
    if hours is not None:
        out["new_year_eve"] = new_year_eve(hours, events)
    return out


def figures(res: dict, folder: Path) -> None:
    try:
        import matplotlib
    except ImportError:
        raise SystemExit('figures need matplotlib: pip install -e ".[analysis]"') from None
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    surface, ink, ink2 = "#fcfcfb", "#0b0b0b", "#52514e"
    plt.rcParams.update({"figure.facecolor": surface, "axes.facecolor": surface, "savefig.facecolor": surface,
                         "font.family": ["Segoe UI", "DejaVu Sans"], "text.color": ink, "axes.labelcolor": ink2,
                         "xtick.color": ink2, "ytick.color": ink2, "axes.edgecolor": "#c3c2b7",
                         "axes.spines.top": False, "axes.spines.right": False, "grid.color": "#e1e0d9"})
    folder.mkdir(parents=True, exist_ok=True)
    fig, (left, right) = plt.subplots(1, 2, figsize=(13, 5.6), gridspec_kw={"width_ratios": [1.25, 1]})
    m, reg, wk = res["matching"], res["regression"], res["weekend"]
    src = {"hanoi_network": "Hà Nội", "us_embassy": "Đại sứ quán"}
    rows = []
    for name in ("tet_2025", "le_30_4_2024"):
        for source in SOURCES:
            e = m[(m.event == name) & (m.source == source) & (m.variant == "main")]
            if len(e) and e.iloc[0].matched:
                e = e.iloc[0]
                rows.append((f"{NAMES[name]} · {src[source]} · ghép", e.effect, e.ci_low, e.ci_high, "#1c5cab"))
                rows.append((f"{NAMES[name]} · {src[source]} · so thô", e.raw_effect, np.nan, np.nan, "#eb6834"))
            r = reg[(reg.term == name) & (reg.source == source) & (reg.model == "with_fire")]
            if len(r):
                r = r.iloc[0]
                rows.append((f"{NAMES[name]} · {src[source]} · hồi quy", r.effect, r.ci_low, r.ci_high, "#898781"))
    for source in SOURCES:
        w = wk[wk.source == source].iloc[0]
        rows.append((f"Cuối tuần · {src[source]} · ghép", w.effect, w.ci_low, w.ci_high, "#1c5cab"))
    for i, (label, est, lo, hi, color) in enumerate(rows):
        if not np.isnan(lo):
            left.hlines(i, lo, hi, color=color, linewidth=2)
        left.plot(est, i, "o", color=color, markersize=8)
    left.axvline(0, color=ink2, linewidth=1)
    left.set_yticks(range(len(rows)), [r[0] for r in rows], fontsize=8)
    left.invert_yaxis()
    left.grid(axis="x")
    left.set_xlabel("Thay đổi PM2.5 so với ngày đối chứng (%), CI 95 %")
    left.set_title("Xanh: ghép theo thời tiết (CI placebo) · cam: so thô · xám: hồi quy", loc="left", fontsize=10)
    p = res["placebo"]
    p = p[(p.event == "tet_2025") & (p.source == "hanoi_network")]
    e = m[(m.event == "tet_2025") & (m.source == "hanoi_network") & (m.variant == "main")].iloc[0]
    right.hist(100 * np.expm1(p.adj), bins=30, color="#9ec5f4", edgecolor=surface)
    right.axvline(e.effect, color="#1c5cab", linewidth=2.5)
    right.annotate(f"Tết 2025: {e.effect:.0f} %", (e.effect, right.get_ylim()[1] * 0.92), xytext=(6, 0),
                   textcoords="offset points", fontsize=9, color="#1c5cab")
    right.set_xlabel("Ước lượng trên đợt ngày thường cùng độ dài (%)")
    right.set_ylabel("Số đợt placebo")
    right.set_title(f"Hà Nội: {len(p)} đợt placebo (hiệu ứng thật = 0)", loc="left", fontsize=10)
    fig.suptitle("Q4: PM2.5 trong kỳ nghỉ so với ngày đối chứng cùng thời tiết", x=0.01, ha="left", fontsize=13)
    fig.tight_layout()
    fig.savefig(folder / "q4_effects.png", dpi=150)
    plt.close(fig)


def _table(df: pd.DataFrame, digits: int = 1) -> str:
    def cell(v):
        if isinstance(v, (float, np.floating)):
            return "—" if np.isnan(v) else f"{v:.{digits}f}"
        return str(v)
    head = "| " + " | ".join(df.columns) + " |\n|" + "---|" * len(df.columns) + "\n"
    return head + "".join("| " + " | ".join(cell(v) for v in r) + " |\n" for r in df.itertuples(index=False))


LIMITS = """- **Tết 2025 nằm đúng điểm chuyển mùa.** Trong cửa sổ đối chứng, 12/2024–1/2025 bẩn hơn hẳn 2–3/2025. Ghép theo nhóm thời tiết chọn phần lớn ngày đối chứng ở 2–3/2025, còn hồi quy so trong cùng tháng; vì vậy hai cách cho kết quả khác chiều. Với một lần Tết, dữ liệu **không tách được** tác động của kỳ nghỉ khỏi sự chuyển mùa.
- **Một lần Tết, một kỳ lễ.** Mỗi sự kiện chỉ xảy ra một lần; kết quả là của **lần đó** (case study), không phải quy luật.
- **CI placebo giả định** sai số trong kỳ nghỉ giống sai số trên các đợt ngày thường. Kỳ nghỉ không rơi ngẫu nhiên vào lịch (Tết luôn ở cuối mùa đông), nên giả định này không kiểm được trọn; phương án chỉ dùng placebo cùng mùa là một phần kiểm tra.
- **Q4 đo tổng thay đổi gắn với kỳ nghỉ:** giao thông, sản xuất, người rời thành phố, đốt vàng mã, pháo. Không tách được từng nguồn, và không phải "phần do con người" của cả năm.
- **Ghép thô:** gió và lớp biên 2 mức, mưa, mức cháy; không ghép hướng gió ở phương án chính. Ngưỡng nhóm tính theo mùa, nên cửa sổ đối chứng của Tết (12–3) trộn ngưỡng mùa đông và mùa xuân. Xem bảng balance.
- **Ghép chỉ trên phần ghép được.** Lễ 30/4/2024 chỉ ghép được một phần nhỏ trạm-ngày; ước lượng đại diện cho phần đó.
- **Thứ tự liều lượng (c)** chỉ so điểm ước lượng; các CI có thể chồng nhau.
- **Hồi quy** giả định quan hệ cộng tính trên thang log; biến Tết gồm cả các ngày Tết 2024 có trong mẫu.
"""


def report(res: dict) -> str:
    m = res["matching"]
    cols = ["event", "source", "variant", "panel_stations", "event_station_days", "matched", "matched_dates",
            "effect", "ci_low", "ci_high", "raw_effect", "diff", "diff_ci_low", "diff_ci_high", "placebos",
            "placebos_same_season", "ci_low_same_season", "ci_high_same_season"]
    m = m[[c for c in cols if c in m.columns]]
    t = res["tests"]
    reg = res["regression"][["source", "model", "term", "station_days", "effect", "ci_low", "ci_high", "placebos",
                             "interval", "rows", "tet_rows_by_year"]]
    parts = [
        "# Q4: PM2.5 trong Tết và kỳ nghỉ, sau khi ghép theo thời tiết\n",
        "> File **sinh tự động** bởi `src/aqp/analysis/q4_holidays.py` (`aqp analysis q4`); đừng sửa tay. Cách "
        "tính được chốt trong `docs/problem.md` mục 1.5 (Q4, điểm 1–8) trước khi chạy.\n",
        "`effect` = PM2.5 ngày sự kiện so với ngày đối chứng cùng trạm, cùng nhóm thời tiết và mức cháy (%); âm là "
        "giảm. `raw_effect` = so với mọi ngày đối chứng của trạm, trên **cùng** các trạm-ngày. `diff` = hai cách "
        "trên thang log (dương: sau ghép giảm ít hơn so thô). CI 95 % bằng placebo theo thời gian.\n",
        "## 1. Phán quyết\n", V.LEGEND, _table(t),
        "(c) chỉ xét thứ tự của **điểm ước lượng**; khi CI của cả ba mức đều chứa 0 thì thứ tự này gần như chỉ là "
        "nhiễu, nên `inconsistent` ở (c) không mang thông tin về quan hệ liều lượng.\n",
        V.direction_lines(V.direction_check(m, ["event", "source"], "effect", "ci_low", "ci_high"),
                          ["event", "source"]),
        "## 2. Matching: mọi phương án\n", _table(m), "![Hiệu ứng](figures/q4_effects.png)\n",
        "## 3. Cuối tuần (mức thấp nhất của quan hệ liều lượng)\n", _table(res["weekend"]),
        "## 4. Hồi quy kiểm tra chéo\n", _table(reg),
        "## 5. Balance sau ghép (chỉ mô tả)\n",
        "Trung bình giá trị liên tục của trạm-ngày sự kiện ghép được, so với trung bình các ngày đối chứng của "
        "chúng.\n", _table(res["balance"], 2) if len(res["balance"]) else "—\n",
    ]
    if "new_year_eve" in res:
        parts += ["## 6. Đêm Giao thừa 2025 theo giờ (chỉ mô tả)\n",
                  "Trung vị thành phố (mạng Hà Nội cần ≥ 3 trạm). Ngày mùng 1 bị bỏ khỏi ngày sự kiện ở phương án "
                  "chính.\n", _table(res["new_year_eve"].assign(local_time=res["new_year_eve"].local_time
                                                                 .dt.strftime("%d/%m %H:%M")))]
    parts += ["## 7. Giới hạn khi đọc\n", LIMITS]
    return "\n".join(parts)


def run(root: Path) -> None:
    p = root / "processed"
    days = pd.read_parquet(p / "features_daily.parquet")
    events = pd.read_csv(root / "external" / "events.csv", parse_dates=["date_start", "date_end"])
    hours = pd.read_parquet(p / "features_hourly.parquet",
                            columns=["location_id", "source", "local_date", "local_hour", "pm25", "pm25_qc"])
    qc = pd.read_parquet(p / "hourly_qc.parquet")
    qc["utc"] = pd.to_datetime(qc.utc, utc=True)
    tiers = capture_table(qc, MAIN_START, MAIN_END)
    core = set(tiers[(tiers.parameter.astype(str) == "pm25") & (tiers.tier == "core")
                     & (tiers.source.astype(str) == "hanoi_network")].location_id)
    res = analyse(days, events, core, hours)
    out = REPORTS_DIR / "q4"
    out.mkdir(parents=True, exist_ok=True)
    for name, df in res.items():
        df.round({c: 4 for c in df.select_dtypes("number").columns}).to_csv(out / f"{name}.csv", index=False, lineterminator="\n")
    (REPORTS_DIR / "q4_holidays.md").write_text(report(res), encoding="utf-8", newline="\n")
    figures(res, REPORTS_DIR / "figures")
    print(res["tests"].round(2).to_string(index=False))
    print(res["matching"][["event", "source", "variant", "matched", "effect", "ci_low", "ci_high", "raw_effect",
                           "placebos"]].round(1).to_string(index=False))
