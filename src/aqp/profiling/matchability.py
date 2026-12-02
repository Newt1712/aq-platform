"""Can the Q4 matching find controls? Counted before any PM2.5 value is read (docs/problem.md Q4).

Reads   <data>/processed/features_daily.parquet  only the columns in COLUMNS: no PM2.5 value is loaded,
                                                 pm25_hours alone says whether a station-day is valid
        <data>/external/events.csv               holiday periods and make-up working days
Writes  reports/q4_matchability.csv              per event x source x matching scheme: matched station-days, dates

Rules
  M1 window     the event period extended by WINDOW_DAYS on both sides
  M2 panel      stations with a valid day (pm25_hours >= VALID_HOURS) on at least the event's share of all
                calendar days of the window; main = hanoi_network, us_embassy is the replication
  M3 controls   valid station-days of the window that are in no events.csv period and are not a make-up
                working day; for a Tet event also not in the TET_GAP_DAYS days before it
  M4 matched    an event station-day with >= MIN_CONTROLS controls of the same station that equal it on
                every key of the scheme. A NULL key (fire outage) matches nothing.

CLI: aqp profile matchability
"""
from pathlib import Path

import pandas as pd

from aqp.config import REPORTS_DIR

WINDOW_DAYS = 42  # +-6 weeks
VALID_HOURS = 18  # docs/problem.md 3.2
MIN_CONTROLS = 3
TET_GAP_DAYS = 7
EVENTS = {"tet_2025": 0.70, "le_30_4_2024": 0.60}  # event -> panel threshold (20-26/4/2024: network-wide gap)
SCHEMES = {  # name -> matching keys; "main" is the primary scheme since 2026-11-27
    "main": ("wind_m2", "rain_1mm", "blh_m2", "fire_m2"),
    "sens_terciles": ("wind_t3", "rain_1mm", "blh_t3", "fire_m2"),
    "sens_wind_dir": ("wind_m2", "rain_1mm", "blh_m2", "wd_q4", "fire_m2"),
    "sens_all_groups": ("wind_t3", "rain_1mm", "blh_t3", "wd_q4", "fire_m2"),
    "sens_no_fire": ("wind_m2", "rain_1mm", "blh_m2"),
}
KEY_COLS = sorted({k for keys in SCHEMES.values() for k in keys})
COLUMNS = ["location_id", "source", "local_date", "event", "pm25_hours", *KEY_COLS]


def window_of(days: pd.DataFrame, event: pd.Series) -> pd.DataFrame:
    """M1."""
    pad = pd.Timedelta(days=WINDOW_DAYS)
    return days[(days.date >= event.date_start - pad) & (days.date <= event.date_end + pad)]


def panel(window: pd.DataFrame, event: pd.Series, share: float) -> list:
    """M2."""
    n_days = (event.date_end - event.date_start).days + 1 + 2 * WINDOW_DAYS
    valid = window[window.pm25_hours >= VALID_HOURS].groupby("location_id").size()
    return sorted(valid[valid / n_days >= share].index)


def controls(window: pd.DataFrame, event: pd.Series, makeup: set) -> pd.DataFrame:
    """M3."""
    c = window[(window.pm25_hours >= VALID_HOURS) & window.event.isna() & ~window.date.isin(makeup)]
    if event.event.startswith("tet_2"):
        gap = (c.date >= event.date_start - pd.Timedelta(days=TET_GAP_DAYS)) & (c.date < event.date_start)
        c = c[~gap]
    return c


def count_controls(target: pd.DataFrame, pool: pd.DataFrame, keys: tuple) -> pd.Series:
    """M4: number of controls of each event station-day (index of target)."""
    cols = ["location_id", *keys]
    types = {k: "object" for k in keys}
    sizes = pool.dropna(subset=list(keys))[cols].astype(types).value_counts().rename("n").reset_index()
    got = target[cols].astype(types).merge(sizes, on=cols, how="left")["n"]
    got = got.where(~target[list(keys)].isna().any(axis=1).to_numpy(), 0).fillna(0)
    return pd.Series(got.to_numpy(dtype=int), index=target.index)


def matchability(days: pd.DataFrame, events: pd.DataFrame, wanted: dict = EVENTS) -> pd.DataFrame:
    days = days.assign(date=pd.to_datetime(days.local_date), event=days.event.astype("object"))
    cells = events.get("makeup_workdays", pd.Series(dtype=object)).dropna().astype(str)
    makeup = {pd.Timestamp(d.strip()) for cell in cells for d in cell.split(";") if d.strip()}
    rows = []
    for name, share in wanted.items():
        event = events[events.event == name].iloc[0]
        window = window_of(days, event)
        stations = panel(window, event, share)
        for source in ("hanoi_network", "us_embassy"):
            w = window[window.location_id.isin(stations) & (window.source == source)]
            if w.empty:
                continue
            target = w[(w.event == name) & (w.pm25_hours >= VALID_HOURS)]
            pool = controls(w, event, makeup)
            for scheme, keys in SCHEMES.items():
                n = count_controls(target, pool, keys)
                ok = target[n >= MIN_CONTROLS]
                rows.append({"event": name, "source": source, "scheme": scheme, "keys": "+".join(keys),
                             "panel_stations": w.location_id.nunique(), "event_station_days": len(target),
                             "matched_station_days": len(ok), "event_dates": target.date.nunique(),
                             "matched_dates": ok.date.nunique(), "matched_stations": ok.location_id.nunique(),
                             "median_controls": n[n >= MIN_CONTROLS].median()})
    return pd.DataFrame(rows)


def run(root: Path) -> None:
    days = pd.read_parquet(root / "processed" / "features_daily.parquet", columns=COLUMNS)
    events = pd.read_csv(root / "external" / "events.csv", parse_dates=["date_start", "date_end"])
    out = matchability(days, events)
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    out.to_csv(REPORTS_DIR / "q4_matchability.csv", index=False, lineterminator="\n")
    print(out.drop(columns=["keys"]).to_string(index=False))
