"""Weather and fire join for the embassy days before the study window: one row per local day.

Every rule is the one of the study window, applied with the same functions: ERA5 parsing and hour labels
(transform/weather.py W2, W5), fire points (transform/fires.py F1-F6), upwind fires (features.py I4, I5),
daily aggregates, groups and the fire level (features_daily.py DF2-DF4, DF6). Nothing here
prints or reports a PM2.5 level; the value columns are carried along unread.

Reads   <data>/extension/raw/weather/era5_7441.json              (aqp ingest history)
        <data>/extension/raw/firms_area/<sensor>/*.csv           (aqp ingest history)
        <data>/extension/processed/daily.parquet                 (aqp transform history-qc)
        reports/weather_groups.csv, reports/fire_groups.csv      cut points of the MAIN period, not refitted
Writes  <data>/extension/processed/{weather_hourly, fire_points, fire_days, features_daily}.parquet
        reports/history/{weather_by_year, fires_by_year, tet_weather_matches}.csv   weather, fires, counts only

Rules
  HF1 days     local days FIRST .. LAST: the days whose 24 hours are all in the history download. A PM2.5
               day outside them is dropped and counted.
  HF2 groups   cut points read from reports/weather_groups.csv, by season; never computed on old years
  HF3 counts   for every lunar new year: how many event days have >= MIN_CONTROLS control days with the same
               WEATHER keys, and with all keys of the main scheme (rules M1, M3, M4 of
               profiling/matchability.py; valid = a daily PM2.5 value exists, only that flag is read).
  HF4 fires    the fire level uses the main-period medians of reports/fire_groups.csv; the wind of the upwind
               test is the history weather of the embassy cell, which must be the city cell of features.py.

CLI: aqp integrate history-features
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd

from aqp.config import HANOI_CENTER, REPORTS_DIR, STUDY_START, TZ
from aqp.ingest.history import EMBASSY_IDS, extension_root
from aqp.integrate.features import connect
from aqp.integrate.features_daily import daily_fires, daily_weather, fire_level, groups, season_of
from aqp.profiling.matchability import MIN_CONTROLS, SCHEMES, TET_GAP_DAYS, WINDOW_DAYS, count_controls
from aqp.transform import fires as fire_build, weather

STATION = EMBASSY_IDS[0]
FIRST = pd.Timestamp("2016-01-01")
LAST = pd.Timestamp(STUDY_START.date()) - pd.Timedelta(days=2)  # the download ends the day before
LUNAR_NEW_YEAR = {2016: "2016-02-08", 2017: "2017-01-28", 2018: "2018-02-16", 2019: "2019-02-05",
                  2020: "2020-01-25", 2021: "2021-02-12", 2022: "2022-02-01", 2023: "2023-01-22",
                  2024: "2024-02-10", 2025: "2025-01-29"}
PRIMARY_YEARS = (2017, 2019, 2020, 2024, 2025)  # docs/problem.md 2.1, "Q4M"
HALF_WIDTH = 4  # the event is lunar new year day -4 .. +4; the day itself is left out
WEATHER_KEYS = ("wind_m2", "rain_1mm", "blh_m2")  # SCHEMES["main"] without fire_m2


def weather_hourly(doc: dict) -> pd.DataFrame:
    w = weather.start_labelled(weather.parse_station(doc, "history"))
    w.insert(0, "location_id", STATION)
    w["grid_lat"], w["grid_lon"] = doc["latitude"], doc["longitude"]
    return w


def local_days(w: pd.DataFrame, cuts: pd.DataFrame, first=FIRST, last=LAST) -> pd.DataFrame:
    """HF1 + DF2 + DF3/HF2 -> one row per local day with weather and groups."""
    local = w.utc.dt.tz_convert("Asia/Ho_Chi_Minh").dt.tz_localize(None).dt.normalize()
    days = daily_weather(w[local.between(first, last)])
    days["season"] = season_of(days.local_date).to_numpy()
    expected = (last - first).days + 1
    if len(days) != expected:
        raise SystemExit(f"{len(days)} weather days, expected {expected}")
    return groups(days, cuts)


def join_pm25(daily: pd.DataFrame, days: pd.DataFrame, first=FIRST, last=LAST) -> tuple:
    """-> (table with one row per PM2.5 day inside [first, last], number of PM2.5 days dropped)."""
    pm = daily[daily.parameter == "pm25"]
    inside = pm.date.between(first, last)
    out = pd.DataFrame({"location_id": pm.location_id[inside].to_numpy(),
                        "local_date": pm.date[inside].dt.date.to_numpy(), "pm25": pm.value[inside].to_numpy(),
                        "pm25_ok": pm.value_ok[inside].to_numpy(), "pm25_hours": pm.n_usable[inside].to_numpy()})
    out = out.merge(days, on=["location_id", "local_date"], how="left", validate="one_to_one")
    if out.wind_speed.isna().any():
        raise SystemExit("a PM2.5 day has no weather")
    out["source"] = "us_embassy"
    return out, int((~inside).sum())


def city_cell_check(doc: dict) -> None:
    """HF4: the history weather must be the ERA5 cell nearest HANOI_CENTER, the cell features.py uses."""
    cell = (doc["latitude"], doc["longitude"])
    nearest = (round(HANOI_CENTER[0] * 4) / 4, round(HANOI_CENTER[1] * 4) / 4)
    if cell != nearest:
        raise SystemExit(f"history weather is cell {cell}, the city cell is {nearest}")


def fire_days_table(root: Path, w: pd.DataFrame, first=FIRST, last=LAST) -> tuple:
    """F1-F6, I4, I5, DF4, DF6 -> (daily fire table with fires_up_day and fire_m2, points, outage days, dups)."""
    ext = extension_root(root)
    pts, outages, dropped = fire_build.build(ext / "raw" / "firms_area")
    out = ext / "processed"
    out.mkdir(parents=True, exist_ok=True)
    pts.to_parquet(out / "fire_points.parquet", index=False)
    outages.to_parquet(out / "fire_days.parquet", index=False)
    con = connect()
    con.register("weather_hourly", w[["location_id", "utc", "grid_lat", "grid_lon", "wind_direction_10m"]])
    con.register("fire_points", pts)
    con.register("fire_days", outages)
    start = pd.Timestamp(first.date(), tz=TZ)
    end = pd.Timestamp((last + pd.Timedelta(days=1)).date(), tz=TZ)
    daily = daily_fires(con, start, end)
    cuts = pd.read_csv(REPORTS_DIR / "fire_groups.csv")
    return fire_level(daily, cuts), pts, outages, dropped


def fires_by_year(days: pd.DataFrame) -> pd.DataFrame:
    """Upwind fire counts and the share of high-fire days per year, on the main-period medians."""
    year = pd.to_datetime(days.local_date).dt.year.to_numpy()
    g = days.groupby(year)
    return pd.DataFrame({"days": g.size(), "fire_missing_days": g.fire_missing.sum(),
                         "upwind_fires_median": g.fires_up_day.median(),
                         "share_fire_high": g.fire_m2.apply(lambda s: (s.dropna() == 2).mean())}
                        ).rename_axis("year").reset_index()


def by_year(days: pd.DataFrame) -> pd.DataFrame:
    """Share of days per weather group and year, to see how old years sit on the main-period cut points."""
    year = pd.to_datetime(days.local_date).dt.year
    g = days.groupby(year.to_numpy())
    return pd.DataFrame({"days": g.size(), "wind_speed_mean": g.wind_speed.mean(),
                         "blh_day_mean": g.blh_day.mean(),
                         "share_wind_low": g.wind_m2.apply(lambda s: (s == 1).mean()),
                         "share_blh_low": g.blh_m2.apply(lambda s: (s == 1).mean()),
                         "share_rain_1mm": g.rain_1mm.mean()}).rename_axis("year").reset_index()


def day_flags(table: pd.DataFrame) -> pd.DataFrame:
    """The columns HF3 needs: station, day, matching keys and whether a daily PM2.5 value exists."""
    keys = [k for k in SCHEMES["main"] if k in table.columns]
    return table.assign(valid=table.pm25.notna())[["location_id", "local_date", *keys, "valid"]]


def tet_matches(table: pd.DataFrame, new_years: dict = LUNAR_NEW_YEAR) -> pd.DataFrame:
    """HF3. `table`: embassy days with local_date, pm25_hours-independent `valid` flag and the weather keys."""
    d = table.assign(date=pd.to_datetime(table.local_date))
    rows = []
    for year, text in new_years.items():
        new_year = pd.Timestamp(text)
        start, end = new_year - pd.Timedelta(days=HALF_WIDTH), new_year + pd.Timedelta(days=HALF_WIDTH)
        pad = pd.Timedelta(days=WINDOW_DAYS)
        window = d[d.date.between(start - pad, end + pad) & d.valid]
        target = window[window.date.between(start, end) & (window.date != new_year)]
        gap = window.date.between(start - pd.Timedelta(days=TET_GAP_DAYS), start - pd.Timedelta(days=1))
        jan1 = (window.date.dt.month == 1) & (window.date.dt.day == 1)
        pool = window[~window.date.between(start, end) & ~gap & ~jan1]
        n = count_controls(target, pool, WEATHER_KEYS) if len(target) else pd.Series(dtype=int)
        matched = n[n >= MIN_CONTROLS]
        full = np.nan
        if all(k in table.columns for k in SCHEMES["main"]) and len(target):
            full = int((count_controls(target, pool, SCHEMES["main"]) >= MIN_CONTROLS).sum())
        rows.append({"year": year, "primary": year in PRIMARY_YEARS, "tet_days_valid": len(target),
                     "matched_weather_only": len(matched), "matched_all_keys": full,
                     "control_days_valid": len(pool), "median_controls": matched.median()})
    return pd.DataFrame(rows)


def run(root: Path) -> None:
    ext = extension_root(root)
    doc = json.loads((ext / "raw" / "weather" / f"era5_{STATION}.json").read_text(encoding="utf-8"))
    city_cell_check(doc)
    w = weather_hourly(doc)
    cuts = pd.read_csv(REPORTS_DIR / "weather_groups.csv")
    days = local_days(w, cuts)
    fires, pts, outages, duplicates = fire_days_table(root, w)
    days = days.merge(fires, on="local_date", how="left", validate="one_to_one")
    if days.fire_missing.isna().any():
        raise SystemExit("a weather day has no row in the daily fire table")
    days["fire_missing"] = days.fire_missing.astype(bool)
    table, dropped = join_pm25(pd.read_parquet(ext / "processed" / "daily.parquet"), days)

    out = ext / "processed"
    local = w.utc.dt.tz_convert("Asia/Ho_Chi_Minh").dt.tz_localize(None)
    w[local.between(FIRST, LAST + pd.Timedelta(hours=23))].to_parquet(out / "weather_hourly.parquet", index=False)
    table.to_parquet(out / "features_daily.parquet", index=False)

    main = pd.read_parquet(root / "processed" / "features_daily.parquet")
    main = main[main.source.astype(str) == "us_embassy"]
    both = pd.concat([day_flags(table), day_flags(main)], ignore_index=True)
    if both.location_id.nunique() != 1:
        raise SystemExit(f"expected the embassy station only, got {sorted(both.location_id.unique())}")
    if pd.to_datetime(both.local_date).duplicated().any():
        raise SystemExit("a day is in both the history table and the study-window table")
    matches = tet_matches(both)
    years = by_year(days)
    reports = REPORTS_DIR / "history"
    reports.mkdir(parents=True, exist_ok=True)
    years.round(3).to_csv(reports / "weather_by_year.csv", index=False, lineterminator="\n")
    fire_years = fires_by_year(days)
    fire_years.round(3).to_csv(reports / "fires_by_year.csv", index=False, lineterminator="\n")
    matches.to_csv(reports / "tet_weather_matches.csv", index=False, lineterminator="\n")

    print(f"{len(days):,} weather days {FIRST:%Y-%m-%d}..{LAST:%Y-%m-%d}; {len(table):,} PM2.5 days joined "
          f"({int(table.pm25.notna().sum()):,} valid), {dropped} outside the weather days")
    v = pts[pts.sensor == "viirs-snpp"]
    print(f"fire points {len(pts):,} ({duplicates:,} exact duplicates dropped), VIIRS S-NPP usable "
          f"{int(v.usable.sum()):,}; outage days {int(outages.snpp_missing.sum())}: "
          f"{[str(d) for d in outages.date[outages.snpp_missing]]}")
    print(years.round(2).to_string(index=False))
    print(fire_years.round(2).to_string(index=False))
    print(matches.to_string(index=False))
