"""Stage 4: integrate measurements, weather, fires, CAMS and calendar into one station-hour table (DuckDB).

Reads   <data>/processed/hourly_qc.parquet      measurements (long: station x parameter x UTC hour)
        <data>/processed/weather_hourly.parquet ERA5 per station x UTC hour (transform/weather.py)
        <data>/processed/fire_points.parquet    clean fire points (transform/fires.py)
        <data>/processed/fire_days.parquet      VIIRS S-NPP outage days (transform/fires.py, rule F4)
        <data>/raw/cams/cams_hanoi.json          CAMS model PM2.5, one grid point, UTC (comparison only)
        <data>/external/station_zone.csv         urban / suburban per station
        <data>/external/events.csv               holiday periods (local dates)
Writes  <data>/processed/features_hourly.parquet one row = station x UTC hour with >= 1 measurement
                                                 (docs/problem.md 2.4, shared by Q2-Q5 and deweathering)

Rules
  I1 spine      the measurement table is the base: one row per (location_id, utc) present in hourly_qc,
                nothing is added for hours without a measurement and nothing is removed. Each parameter
                becomes two columns, <p> (value) and <p>_qc (qc_level); invalid values are kept with their
                flag, analysis filters them (docs/problem.md 3.2: usable = qc != invalid).
  I2 weather    left join on (location_id, utc): the station's own ERA5 cell, same UTC hour label.
  I3 CAMS       pm25_cams is its own column and never fills or overwrites pm25 (data card: CAMS misses
                human-activity changes such as Tet, so filling would bias Q4 toward weather).
  I4 fires      VIIRS S-NPP usable points only (rule F3). Upwind: the angle between the bearing Hanoi ->
                fire and the wind direction (meteorological, the direction the wind blows FROM) at the
                fire's detection hour is <= UPWIND_DEG; the wind is the ERA5 cell nearest
                config.HANOI_CENTER (the fires are 10-500 km away, so one city-wide wind is enough).
                fires_<area>_24h counts detections in the 24 hours ending at the row's hour (hour t-23 .. t),
                for area = rrd, north_mountains (rule F6) and r300 (within 300 km, sensitivity).
                Lags of 0-72 h (Q3) are taken in analysis from these hourly series.
  I5 fire gaps  fire_missing = True when the 24-hour window touches a VIIRS S-NPP outage day (F4) or
                starts before the first hour that has wind (the first 23 hours of the study window).
                The counts are NULL there, never 0: an outage is not a day without fires.
  I6 calendar   local time = Asia/Ho_Chi_Minh (UTC+7, no DST). season: winter 12-2, spring 3-4,
                summer 5-8, autumn 9-11; season2: dry 11-4 / wet 5-10. event = the events.csv period that
                contains the local date. workday = (Monday-Friday or a make-up working day listed in
                events.csv `makeup_workdays`, if that column exists) and not in an event.
                rush_hour = workday and local hour in RUSH_HOURS (7-9 h and 17-19 h read as the hours that
                start at 7, 8, 17, 18; whether OpenAQ labels the start or end of the hour is still open,
                data card 5.12, so this can be off by one hour).

CLI: aqp integrate features
"""
import json
from pathlib import Path

import duckdb
import pandas as pd

from aqp.config import HANOI_CENTER, STUDY_END, STUDY_START, TZ

PARAMS = ("pm25", "pm10", "no2", "co", "o3", "so2")
UPWIND_DEG = 45
RUSH_HOURS = (7, 8, 17, 18)
WINDOW_H = 24
FIRE_AREAS = {"rrd": "region = 'rrd'", "north_mountains": "region = 'north_mountains'", "r300": "within_300km"}
WEATHER_COLS = ("temperature_2m", "relative_humidity_2m", "dew_point_2m", "precipitation", "wind_speed_10m",
                "wind_direction_10m", "surface_pressure", "boundary_layer_height", "shortwave_radiation",
                "cloud_cover", "blh_source")


def connect() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    con.sql("SET enable_progress_bar = false")
    con.sql("SET TimeZone = 'UTC'")  # TIMESTAMPTZ in and out of DuckDB stays UTC
    return con


def cams_table(path: Path) -> pd.DataFrame:
    doc = json.loads(path.read_text(encoding="utf-8"))
    if doc.get("utc_offset_seconds", 0) != 0:
        raise SystemExit(f"{path.name}: CAMS times are not UTC")
    h = doc["hourly"]
    return pd.DataFrame({"utc": pd.to_datetime(h["time"]).tz_localize("UTC"),
                         "pm25_cams": pd.Series(h["pm2_5"], dtype="float64")})


def load(con: duckdb.DuckDBPyConnection, root: Path) -> None:
    """Expose every input as a view with a fixed name; features() only knows these names."""
    p = root / "processed"
    for name in ("hourly_qc", "weather_hourly", "fire_points", "fire_days"):
        con.sql(f"CREATE OR REPLACE VIEW {name} AS SELECT * FROM read_parquet('{(p / f'{name}.parquet').as_posix()}')")
    ext = root / "external"
    con.register("station_zone", pd.read_csv(ext / "station_zone.csv")[["location_id", "zone"]])
    raw_ev = pd.read_csv(ext / "events.csv")
    ev = raw_ev[["event", "date_start", "date_end"]].copy()
    ev["date_start"], ev["date_end"] = pd.to_datetime(ev.date_start).dt.date, pd.to_datetime(ev.date_end).dt.date
    con.register("events", ev)
    con.register("makeup_days", makeup_days(raw_ev))
    con.register("cams", cams_table(root / "raw" / "cams" / "cams_hanoi.json"))


def makeup_days(events: pd.DataFrame) -> pd.DataFrame:
    """I6: weekend dates worked to make up for a holiday (events.csv `makeup_workdays`, ';'-separated)."""
    col = events.get("makeup_workdays", pd.Series(dtype="object")).dropna().astype(str)
    days = [d.strip() for cell in col for d in cell.split(";") if d.strip()]
    return pd.DataFrame({"date": pd.to_datetime(pd.Series(days, dtype="object")).dt.date})


def city_cell(con: duckdb.DuckDBPyConnection) -> tuple[float, float]:
    cells = con.sql("SELECT DISTINCT grid_lat, grid_lon FROM weather_hourly").fetchall()
    return min(cells, key=lambda c: (c[0] - HANOI_CENTER[0]) ** 2 + (c[1] - HANOI_CENTER[1]) ** 2)


def fire_hourly(con: duckdb.DuckDBPyConnection, start: pd.Timestamp, end: pd.Timestamp) -> None:
    """I4 + I5 -> temp table fire_24h(utc, fires_<area>_24h, fires_<area>_up_24h, fire_missing)."""
    lat, lon = city_cell(con)
    con.sql(f"""CREATE OR REPLACE TEMP TABLE wind AS
        SELECT utc, any_value(wind_direction_10m) AS wd FROM weather_hourly
        WHERE grid_lat = {lat} AND grid_lon = {lon} GROUP BY utc""")
    counts = ",\n".join(
        f"count(*) FILTER (WHERE {cond}) AS {a}, count(*) FILTER (WHERE {cond} AND up) AS {a}_up"
        for a, cond in FIRE_AREAS.items())
    con.sql(f"""CREATE OR REPLACE TEMP TABLE fire_h AS
        SELECT hour, {counts}
        FROM (SELECT f.*, date_trunc('hour', f.utc) AS hour,
                     abs(((f.bearing_deg - w.wd + 540) % 360) - 180) <= {UPWIND_DEG} AS up
              FROM fire_points f JOIN wind w ON w.utc = date_trunc('hour', f.utc)
              WHERE f.sensor = 'viirs-snpp' AND f.usable)
        GROUP BY hour""")
    cols = [c for a in FIRE_AREAS for c in (a, f"{a}_up")]
    rolled = ",\n".join(f"sum(coalesce(fh.{c}, 0)) OVER w AS {c}" for c in cols)
    final = ",\n".join(f"CASE WHEN fire_missing THEN NULL ELSE {c} END::INTEGER AS fires_{c.replace('_up', '')}"
                       f"{'_up' if c.endswith('_up') else ''}_24h" for c in cols)
    con.sql(f"""CREATE OR REPLACE TEMP TABLE fire_24h AS
        WITH hours AS (
            SELECT unnest(generate_series(TIMESTAMPTZ '{start.isoformat()}', TIMESTAMPTZ '{end.isoformat()}'
                                          - INTERVAL 1 HOUR, INTERVAL 1 HOUR)) AS utc),
        r AS (
            SELECT h.utc, {rolled},
                   coalesce(bool_or(coalesce(d.snpp_missing, true)) OVER w, true)
                     OR row_number() OVER (ORDER BY h.utc) < {WINDOW_H} AS fire_missing
            FROM hours h
            LEFT JOIN fire_h fh ON fh.hour = h.utc
            LEFT JOIN fire_days d ON d.date = h.utc::DATE
            WINDOW w AS (ORDER BY h.utc ROWS BETWEEN {WINDOW_H - 1} PRECEDING AND CURRENT ROW))
        SELECT utc, {final}, fire_missing FROM r""")


def features(con: duckdb.DuckDBPyConnection, start: pd.Timestamp = STUDY_START,
             end: pd.Timestamp = STUDY_END) -> pd.DataFrame:
    """I1-I6 on the views created by load(); returns the station-hour table sorted by station, utc."""
    fire_hourly(con, start.tz_convert("UTC"), end.tz_convert("UTC"))
    wide = ",\n".join(f"max(value) FILTER (WHERE parameter = '{p}') AS {p}, "
                      f"any_value(qc_level::VARCHAR) FILTER (WHERE parameter = '{p}') AS {p}_qc" for p in PARAMS)
    fire_cols = ", ".join(f"f.fires_{a}_24h, f.fires_{a}_up_24h" for a in FIRE_AREAS)
    wx = ", ".join(f"w.{c}" for c in WEATHER_COLS)
    df = con.sql(f"""
        WITH m AS (
            SELECT location_id, any_value(source::VARCHAR) AS source, utc, {wide}
            FROM hourly_qc GROUP BY location_id, utc),
        t AS (SELECT *, timezone('{TZ}', utc) AS local_time FROM m)
        SELECT t.location_id, t.source, z.zone, t.utc, t.local_time,
               t.local_time::DATE AS local_date, hour(t.local_time)::TINYINT AS local_hour,
               isodow(t.local_time)::TINYINT AS dow,
               {", ".join(f"t.{p}, t.{p}_qc" for p in PARAMS)},
               c.pm25_cams, {wx}, {fire_cols}, f.fire_missing,
               CASE WHEN month(t.local_time) IN (12, 1, 2) THEN 'winter'
                    WHEN month(t.local_time) IN (3, 4) THEN 'spring'
                    WHEN month(t.local_time) BETWEEN 5 AND 8 THEN 'summer' ELSE 'autumn' END AS season,
               CASE WHEN month(t.local_time) IN (11, 12, 1, 2, 3, 4) THEN 'dry' ELSE 'wet' END AS season2,
               e.event,
               (isodow(t.local_time) <= 5 OR t.local_time::DATE IN (SELECT date FROM makeup_days))
                 AND e.event IS NULL AS workday,
               (isodow(t.local_time) <= 5 OR t.local_time::DATE IN (SELECT date FROM makeup_days))
                 AND e.event IS NULL AND hour(t.local_time) IN ({", ".join(map(str, RUSH_HOURS))}) AS rush_hour
        FROM t
        LEFT JOIN weather_hourly w ON w.location_id = t.location_id AND w.utc = t.utc
        LEFT JOIN station_zone z ON z.location_id = t.location_id
        LEFT JOIN cams c ON c.utc = t.utc
        LEFT JOIN fire_24h f ON f.utc = t.utc
        LEFT JOIN events e ON t.local_time::DATE BETWEEN e.date_start AND e.date_end
        ORDER BY t.location_id, t.utc""").df()
    # DuckDB 2.0 hands TIMESTAMPTZ to pandas as naive UTC; every other table in data/processed keeps
    # tz-aware UTC, and a naive key silently fails to join with them (found 2026-11-27)
    if df.utc.dt.tz is None:
        df["utc"] = df.utc.dt.tz_localize("UTC")
    df["local_date"] = df.local_date.dt.date  # same type as daily.parquet `date`
    for c in ("source", "zone", "season", "season2", "event", "blh_source", *(f"{p}_qc" for p in PARAMS)):
        df[c] = df[c].astype("category")
    return df


def run(root: Path) -> None:
    con = connect()
    load(con, root)
    df = features(con)
    out = root / "processed" / "features_hourly.parquet"
    df.to_parquet(out, index=False)
    n_long = con.sql("SELECT count(DISTINCT (location_id, utc)) FROM hourly_qc").fetchall()[0][0]
    print(f"{len(df):,} station-hours (hourly_qc has {n_long:,}), {df.location_id.nunique()} stations, "
          f"{df.shape[1]} columns -> {out}")
    print("rows without weather:", int(df.temperature_2m.isna().sum()),
          "| without zone:", int(df.zone.isna().sum()),
          "| without CAMS:", int(df.pm25_cams.isna().sum()),
          "| fire_missing:", int(df.fire_missing.sum()))
    print("rows per event:", df.event.value_counts().to_dict())
