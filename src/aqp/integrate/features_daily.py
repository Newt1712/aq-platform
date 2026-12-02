"""Stage 4b: one row per station x local day for the day-level analyses (Q4 matching, Q6, weather groups).

Reads   <data>/processed/daily.parquet           PM2.5 daily means (transform/daily.py, rules D1-D4)
        <data>/processed/weather_hourly.parquet  ERA5 per station x UTC hour, complete (transform/weather.py)
        <data>/processed/features_hourly.parquet calendar, zone, source (integrate/features.py, rule I6)
        the fire inputs of integrate/features.py  fire_points, fire_days, the city wind (rules I4, I5)
Writes  <data>/processed/features_daily.parquet  one row = station x local date with >= 1 PM2.5 hour
        reports/weather_groups.csv               the cut points of the weather groups (committed for review)
        reports/fire_groups.csv                  the cut points of the fire level (committed for review)

Rules (docs/problem.md 2.3, 3.2)
  DF1 spine     one row per (location_id, local date) that has a PM2.5 row in daily.parquet. pm25 is its
                value (D3: NaN below 18 usable hours; the row stays so coverage can be counted), pm25_ok the
                mean of qc == ok hours (sensitivity), pm25_hours the usable hours. No other day is added.
  DF2 weather   from weather_hourly (the station's own ERA5 cell), all 24 hour labels of the local date
                (rule D1). Not from features_hourly: it only has measured hours, so a day that lost its night
                hours would get a daytime mean.
                wind_speed       mean of the hourly speeds (m/s)
                wind_dir         direction of the mean wind vector, weighted by speed: where the air came
                                 from (meteorological degrees). A plain mean of 350 and 10 degrees gives 180
                wind_steadiness  |mean vector| / mean speed: 1 = one direction all day, near 0 = variable,
                                 and then wind_dir says little
                rain             sum of the hourly precipitation, rounded to 0.1 mm, the data's resolution:
                                 unrounded, 11 station-days of the window sum to 0.9999999999999999 and would
                                 miss the 1 mm group. weather_hourly labels are hour starts (rule W5), so the
                                 sum covers 00:00-24:00 local
                blh_day          mean boundary-layer height over local hours 9 to 17, both included (9 values)
  DF3 groups    cut points from every station-day of the main period (config.MAIN_START .. MAIN_END), every
                station in weather_hourly whether it measured PM2.5 or not, so they describe the weather only;
                separately per season, rounded to 0.01; applied to every day of the window by its season.
                wind_t3, blh_t3  1 = at or below the first tercile, 2, 3 = above the second
                wind_m2, blh_m2  1 = at or below the median, 2 = above (sensitivity)
                rain_1mm         rain >= 1 mm; rain_01mm: rain >= 0.1 mm (sensitivity)
                wd_q4            NE [0, 90), SE [90, 180), SW [180, 270), NW [270, 360) degrees
                wd_8             N, NE, ..., NW, 45-degree sectors centred on each (sensitivity)
                The quadrant edges were fixed on the weather alone, before any PM2.5 was looked at. Over
                2022-11 .. 2026-10 they leave the fewest station-days within 10 degrees of an edge of all
                rotations in 5-degree steps (8,815). Quadrants centred on N, E, S, W leave about 17,000,
                because their 135-degree edge cuts the south-east peak (130-150 degrees, the most common
                daily direction). The cost: northerly winter days are split between NE and NW; wd_8 keeps
                them together in N.
  DF4 fires     the 24-hour window of rule I4 read at local 23:00, i.e. detections from 00:00 to 23:59 local
                time: the same points, regions and upwind rule as features_hourly. NULL, with
                fire_missing = True, when the day touches a VIIRS S-NPP outage day (rule I5).
  DF6 fire level (docs/problem.md Q4) fires_up_day = upwind fires of the day in rrd + north_mountains (the
                two Q3 regions, disjoint). fire_m2: 1 = at or below the season's median, 2 = above. The medians
                come from the calendar days of the main period (the counts are city-wide, so one value per
                day, not per station-day), outage days excluded; not rounded. NULL when fire_missing.
                Chosen on fire counts, weather, calendar and valid-day flags only, before PM2.5 was read.
  DF5 calendar  source, zone, dow, season, season2, event, workday come from features_hourly (rule I6), where
                they are constant within a station's local day. season is also computed here for the cut
                points; if the two disagree the build stops.

CLI: aqp integrate features-daily
"""
from pathlib import Path

import numpy as np
import pandas as pd

from aqp.config import MAIN_END, MAIN_START, REPORTS_DIR, STUDY_END, STUDY_START, TZ
from aqp.integrate.features import FIRE_AREAS, connect, fire_hourly, load

SEASON = {12: "winter", 1: "winter", 2: "winter", 3: "spring", 4: "spring", 5: "summer", 6: "summer",
          7: "summer", 8: "summer", 9: "autumn", 10: "autumn", 11: "autumn"}  # problem.md 3.2, rule I6
BLH_HOURS = tuple(range(9, 18))  # local hours 9..17
RAIN_MM, RAIN_MM_SENS = 1.0, 0.1
GROUPED = {"wind_speed": "wind", "blh_day": "blh"}  # variable -> prefix of its group columns
QUADRANTS = ("NE", "SE", "SW", "NW")
SECTORS = ("N", "NE", "E", "SE", "S", "SW", "W", "NW")
KEYS = ["location_id", "local_date"]
CALENDAR = ("source", "zone", "dow", "season", "season2", "event", "workday")
FIRE_COLS = tuple(f"fires_{a}{up}_day" for a in FIRE_AREAS for up in ("", "_up"))
COLUMNS = ["location_id", "source", "zone", "local_date", "dow", "season", "season2", "event", "workday",
           "pm25", "pm25_ok", "pm25_hours",
           "wind_speed", "wind_dir", "wind_steadiness", "rain", "blh_day",
           "wind_t3", "wind_m2", "blh_t3", "blh_m2", "rain_1mm", "rain_01mm", "wd_q4", "wd_8",
           *FIRE_COLS, "fires_up_day", "fire_m2", "fire_missing"]
UPWIND_PARTS = ("fires_rrd_up_day", "fires_north_mountains_up_day")  # DF6


def season_of(dates: pd.Series) -> pd.Series:
    return pd.to_datetime(pd.Series(dates)).dt.month.map(SEASON)


def daily_weather(w: pd.DataFrame) -> pd.DataFrame:
    """DF2: weather_hourly -> location_id, local_date, wind_speed, wind_dir, wind_steadiness, rain, blh_day."""
    local = w.utc.dt.tz_convert(TZ)
    rad = np.deg2rad(w.wind_direction_10m)
    x = pd.DataFrame({"location_id": w.location_id, "local_date": local.dt.tz_localize(None).dt.normalize(),
                      "ws": w.wind_speed_10m, "u": -w.wind_speed_10m * np.sin(rad),
                      "v": -w.wind_speed_10m * np.cos(rad), "rain": w.precipitation,
                      "blh": w.boundary_layer_height.where(local.dt.hour.isin(BLH_HOURS))})
    if x[["ws", "u", "v", "rain"]].isna().any().any():
        raise SystemExit("weather_hourly has empty values: daily means would leave those hours out")
    d = (x.groupby(KEYS, sort=True)
          .agg(hours=("ws", "size"), wind_speed=("ws", "mean"), u=("u", "mean"), v=("v", "mean"),
               rain=("rain", "sum"), blh_day=("blh", "mean"), blh_hours=("blh", "count"))
          .reset_index())
    short = d[(d.hours != 24) | (d.blh_hours != len(BLH_HOURS))]
    if len(short):
        r = short.iloc[0]
        raise SystemExit(f"{len(short)} station-days without 24 weather hours or {len(BLH_HOURS)} BLH hours, "
                         f"e.g. station {r.location_id} on {r.local_date:%Y-%m-%d}")
    d["wind_dir"] = (np.degrees(np.arctan2(-d.u, -d.v)) + 360) % 360
    d["wind_steadiness"] = np.hypot(d.u, d.v) / d.wind_speed.where(d.wind_speed > 0)
    d["rain"] = d.rain.round(1)
    d["local_date"] = d.local_date.dt.date
    return d[[*KEYS, "wind_speed", "wind_dir", "wind_steadiness", "rain", "blh_day"]]


def cut_points(days: pd.DataFrame, start: pd.Timestamp = MAIN_START, end: pd.Timestamp = MAIN_END) -> pd.DataFrame:
    """DF3: per season, the terciles and the median of wind_speed and blh_day over station-days in [start, end)."""
    m = days[(days.local_date >= start.date()) & (days.local_date < end.date())]
    rows = []
    for season, s in m.groupby("season", sort=True):
        for var in GROUPED:
            t1, med, t2 = s[var].quantile([1 / 3, 1 / 2, 2 / 3]).round(2).to_numpy()
            rows.append({"variable": var, "season": season, "t1": t1, "median": med, "t2": t2,
                         "station_days": len(s), "from": f"{start:%Y-%m-%d}", "to_excl": f"{end:%Y-%m-%d}"})
    cuts = pd.DataFrame(rows)
    missing = sorted(set(SEASON.values()) - set(cuts.get("season", [])))
    if missing:
        raise SystemExit(f"the period {start:%Y-%m-%d} .. {end:%Y-%m-%d} has no day in season(s) {missing}")
    return cuts


def groups(days: pd.DataFrame, cuts: pd.DataFrame) -> pd.DataFrame:
    """DF3: the weather groups of every station-day, from the cut points of its season."""
    d = days.copy()
    for var, prefix in GROUPED.items():
        c = cuts[cuts.variable == var].set_index("season")
        t1, med, t2 = (d.season.map(c[k]) for k in ("t1", "median", "t2"))
        if t1.isna().any():
            raise SystemExit(f"{var}: no cut points for season(s) {sorted(d.season[t1.isna()].unique())}")
        d[f"{prefix}_t3"] = (1 + (d[var] > t1).astype("int8") + (d[var] > t2).astype("int8")).astype("int8")
        d[f"{prefix}_m2"] = (1 + (d[var] > med).astype("int8")).astype("int8")
    d["rain_1mm"] = d.rain >= RAIN_MM
    d["rain_01mm"] = d.rain >= RAIN_MM_SENS
    wd = d.wind_dir.to_numpy()
    ok = ~np.isnan(wd)
    q4 = np.where(ok, np.floor_divide(np.nan_to_num(wd), 90).astype(int) % 4, -1)
    s8 = np.where(ok, np.floor_divide(np.nan_to_num(wd) + 22.5, 45).astype(int) % 8, -1)
    d["wd_q4"] = pd.Categorical.from_codes(q4, QUADRANTS)
    d["wd_8"] = pd.Categorical.from_codes(s8, SECTORS)
    return d


def daily_fires(con, start: pd.Timestamp = STUDY_START, end: pd.Timestamp = STUDY_END) -> pd.DataFrame:
    """DF4: rule I4's 24-hour window read at local 23:00, i.e. the fires of the whole local day."""
    fire_hourly(con, start.tz_convert("UTC"), end.tz_convert("UTC"))
    f = con.sql("SELECT * FROM fire_24h").df()
    utc = f.utc.dt.tz_localize("UTC") if f.utc.dt.tz is None else f.utc.dt.tz_convert("UTC")
    local = utc.dt.tz_convert(TZ)
    last = (local.dt.hour == 23).to_numpy()
    f = f[last].rename(columns=lambda c: c[:-len("_24h")] + "_day" if c.endswith("_24h") else c)
    f.insert(0, "local_date", local[last].dt.date.to_numpy())
    out = f[["local_date", *FIRE_COLS, "fire_missing"]].astype({c: "Int32" for c in FIRE_COLS})
    return out.astype({"fire_missing": bool}).reset_index(drop=True)


def fire_cut_points(fires: pd.DataFrame, start: pd.Timestamp = MAIN_START,
                    end: pd.Timestamp = MAIN_END) -> pd.DataFrame:
    """DF6: per season, the median of the upwind count over the calendar days of [start, end) without an outage."""
    d = fires[(fires.local_date >= start.date()) & (fires.local_date < end.date()) & ~fires.fire_missing]
    total = (d[UPWIND_PARTS[0]] + d[UPWIND_PARTS[1]]).astype(float)
    g = total.groupby(season_of(d.local_date).to_numpy())
    cuts = pd.DataFrame({"season": list(g.groups), "median": g.median().to_numpy(), "days": g.size().to_numpy()})
    cuts["from"], cuts["to_excl"] = f"{start:%Y-%m-%d}", f"{end:%Y-%m-%d}"
    missing = sorted(set(SEASON.values()) - set(cuts.season))
    if missing:
        raise SystemExit(f"fire level: no day without an outage in season(s) {missing}")
    return cuts


def fire_level(fires: pd.DataFrame, cuts: pd.DataFrame) -> pd.DataFrame:
    """DF6: add fires_up_day and fire_m2 to the daily fire table; both NULL on outage days."""
    out = fires.copy()
    total = (out[UPWIND_PARTS[0]] + out[UPWIND_PARTS[1]]).astype("Int32").mask(out.fire_missing)
    median = season_of(out.local_date).map(cuts.set_index("season")["median"]).to_numpy(dtype=float)
    above = total.to_numpy(dtype=float, na_value=float("nan")) > median
    level = pd.Series(1 + above.astype("int8"), index=out.index, dtype="Int8")
    out["fires_up_day"] = total
    out["fire_m2"] = level.mask(total.isna())
    return out


def calendar(fh: pd.DataFrame) -> pd.DataFrame:
    """DF5: one calendar row per station-day of features_hourly; refuses a value that changes within a day."""
    c = fh[[*KEYS, *CALENDAR]].drop_duplicates()
    dup = c.duplicated(KEYS)
    if dup.any():
        r = c[dup].iloc[0]
        raise SystemExit(f"calendar columns change within station {r.location_id}'s day {r.local_date}")
    return c.reset_index(drop=True)


def _require(found: pd.Series, source: str, df: pd.DataFrame) -> None:
    if not found.all():
        r = df[~found.to_numpy()].iloc[0]
        raise SystemExit(f"{int((~found).sum())} PM2.5 station-days are missing from {source}, "
                         f"e.g. station {r.location_id} on {r.local_date}")


def build(daily: pd.DataFrame, cal: pd.DataFrame, days: pd.DataFrame, fires: pd.DataFrame) -> pd.DataFrame:
    """DF1 spine, then DF5 calendar, DF2/DF3 weather and groups and DF4 fires; every join must find its row."""
    pm = daily[daily.parameter == "pm25"]
    out = pd.DataFrame({"location_id": pm.location_id.to_numpy(),
                        "local_date": pd.to_datetime(pm.date).dt.date.to_numpy(),
                        "pm25": pm.value.to_numpy(), "pm25_ok": pm.value_ok.to_numpy(),
                        "pm25_hours": pm.n_usable.to_numpy()})
    if out.duplicated(KEYS).any():
        raise SystemExit("daily.parquet has a PM2.5 station-day twice")
    out = out.merge(cal, on=KEYS, how="left", validate="one_to_one")
    _require(out.dow.notna(), "features_hourly", out)
    out = out.merge(days.rename(columns={"season": "season_wx"}), on=KEYS, how="left", validate="one_to_one")
    _require(out.wind_speed.notna(), "weather_hourly", out)
    differ = out.season.astype(str) != out.season_wx.astype(str)
    if differ.any():
        r = out[differ].iloc[0]
        raise SystemExit(f"season of {r.local_date} is {r.season} in features_hourly but {r.season_wx} here")
    out = out.merge(fires, on="local_date", how="left", validate="many_to_one")
    _require(out.fire_missing.notna(), "the fire tables", out)
    out = out[COLUMNS].astype({"fire_missing": bool, "pm25_hours": "int16", "dow": "int8"})
    for c in ("source", "zone", "season", "season2", "event"):
        out[c] = out[c].astype("category")
    return out.sort_values(KEYS).reset_index(drop=True)


def run(root: Path) -> None:
    p = root / "processed"
    days = daily_weather(pd.read_parquet(p / "weather_hourly.parquet"))
    days["season"] = season_of(days.local_date).to_numpy()
    cuts = cut_points(days)
    days = groups(days, cuts)
    con = connect()
    load(con, root)
    fires = daily_fires(con)
    fire_cuts = fire_cut_points(fires)
    fires = fire_level(fires, fire_cuts)
    fh = pd.read_parquet(p / "features_hourly.parquet", columns=[*KEYS, *CALENDAR])
    out = build(pd.read_parquet(p / "daily.parquet"), calendar(fh), days, fires)
    dest = p / "features_daily.parquet"
    out.to_parquet(dest, index=False)
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    cuts.to_csv(REPORTS_DIR / "weather_groups.csv", index=False, lineterminator="\n")
    fire_cuts.to_csv(REPORTS_DIR / "fire_groups.csv", index=False, lineterminator="\n")

    print(f"{len(out):,} station-days with PM2.5 ({int(out.pm25.notna().sum()):,} valid), "
          f"{out.location_id.nunique()} stations, {out.shape[1]} columns -> {dest}")
    print(f"cut points ({len(days):,} station-days of weather, main period "
          f"{MAIN_START:%Y-%m-%d} .. {MAIN_END:%Y-%m-%d}) -> {REPORTS_DIR / 'weather_groups.csv'}")
    print(cuts.drop(columns=["from", "to_excl"]).to_string(index=False))
    print(f"fire level cut points -> {REPORTS_DIR / 'fire_groups.csv'}")
    print(fire_cuts.drop(columns=["from", "to_excl"]).to_string(index=False))
    print("days with fire_missing:", int(fires.fire_missing.sum()), "of", len(fires))
