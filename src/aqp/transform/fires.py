"""Stage 3c: raw FIRMS area files -> one clean table of fire points + one table of satellite coverage per day.

Reads   <data>/raw/firms_area/<sensor>/<PRODUCT>_<start>.csv   (ingest/firms_area.py; SP and NRT products)
Writes  <data>/processed/fire_points.parquet   one row = one detection, both sensors
        <data>/processed/fire_days.parquet     one row = one UTC date downloaded: counts per sensor and
                                               whether VIIRS S-NPP was missing that day (rule F4)

Rules
  F1 time       utc = acq_date + acq_time. acq_time is HHMM UTC and NOT zero-padded in the area API
                ("516" = 05:16), so it is left-padded to 4 digits before parsing.
  F2 duplicates exact duplicate detections (same sensor, product, time, position) are dropped and counted.
  F3 usable     a VIIRS point counts as a fire if confidence is nominal or high ('n', 'h') and it is not a
                known static source or offshore point (FIRMS `type` 2 = static land source such as industry,
                3 = offshore; `type` exists only in SP files, so NRT points after the SP end are kept).
                MODIS confidence 0-100 is mapped to l/n/h with the FIRMS bands (< 30 l, 30-79 n, >= 80 h).
                Counts in analysis use VIIRS S-NPP only (375 m, about 4x the points of MODIS 1 km); MODIS is
                kept for rule F4 and as a cross-check, never added to the VIIRS count (same fire seen twice).
  F4 outage     a UTC date where VIIRS S-NPP has 0 points in the whole box while MODIS has > 0 is a
                satellite outage, not a day without fires: fire_days.snpp_missing = True. Checked
                2026-11-24 on 2024-11-03..05, 2026-03-10..12, 2026-04-28..30 (data card 5.7).
  F5 geometry   dist_km and bearing_deg (initial great-circle bearing, 0 = north, clockwise) from
                config.HANOI_CENTER; within_300km for the sensitivity radius (docs/problem.md 3.2).
  F6 region     'rrd'  inside RRD_POLYGON, an approximation of the Red River Delta lowland (Hanoi and the
                       9 delta provinces), drawn by hand from province boundaries, error about 10-20 km
                'north_mountains'  not rrd and latitude >= 20.0 N: the northern uplands of Vietnam plus
                       northern Laos and southern Yunnan/Guangxi that the box contains
                'other'  south of 20.0 N (central Vietnam, central Laos, Thailand)
                The boundary was not fixed before this stage (docs/problem.md 3.2 left it open); the
                300 km radius is the sensitivity check for this choice.

CLI: aqp transform fires
"""
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

from aqp.config import HANOI_CENTER

SENSORS = ("viirs-snpp", "modis")
NORTH_MOUNTAINS_MIN_LAT = 20.0
RADIUS_KM = 300.0
EARTH_KM = 6371.0
# (lat, lon) clockwise from the north-west corner: Ba Vi -> Soc Son -> Bac Ninh -> Chi Linh -> Hai Phong
# coast -> Thai Binh coast -> Nam Dinh coast -> Kim Son -> Ninh Binh west -> My Duc -> back to Ba Vi
RRD_POLYGON = [
    (21.45, 105.30), (21.45, 105.80), (21.30, 106.10), (21.15, 106.60), (20.95, 106.85),
    (20.55, 106.75), (20.15, 106.30), (19.95, 106.05), (20.15, 105.75), (20.55, 105.55), (21.00, 105.30),
]


def in_polygon(lat: np.ndarray, lon: np.ndarray, poly: list[tuple[float, float]]) -> np.ndarray:
    """Even-odd ray casting; the polygon is small enough to treat lat/lon as plane coordinates."""
    lat, lon = np.asarray(lat, float), np.asarray(lon, float)
    inside = np.zeros(lat.shape, bool)
    for (y1, x1), (y2, x2) in zip(poly, poly[1:] + poly[:1]):
        crosses = (y1 > lat) != (y2 > lat)
        with np.errstate(divide="ignore", invalid="ignore"):
            x_at = x1 + (lat - y1) * (x2 - x1) / (y2 - y1)
        inside ^= crosses & (lon < x_at)
    return inside


def distance_bearing(lat: np.ndarray, lon: np.ndarray, origin=HANOI_CENTER) -> tuple[np.ndarray, np.ndarray]:
    """Haversine distance (km) and initial bearing (deg, 0 = north, clockwise) from origin to each point."""
    p1, l1 = np.radians(origin[0]), np.radians(origin[1])
    p2, l2 = np.radians(np.asarray(lat, float)), np.radians(np.asarray(lon, float))
    a = np.sin((p2 - p1) / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin((l2 - l1) / 2) ** 2
    dist = 2 * EARTH_KM * np.arcsin(np.sqrt(a))
    y = np.sin(l2 - l1) * np.cos(p2)
    x = np.cos(p1) * np.sin(p2) - np.sin(p1) * np.cos(p2) * np.cos(l2 - l1)
    return dist, (np.degrees(np.arctan2(y, x)) + 360) % 360


def region(lat: np.ndarray, lon: np.ndarray) -> np.ndarray:
    rrd = in_polygon(lat, lon, RRD_POLYGON)
    return np.where(rrd, "rrd", np.where(np.asarray(lat) >= NORTH_MOUNTAINS_MIN_LAT, "north_mountains", "other"))


def read_sensor(con: duckdb.DuckDBPyConnection, folder: Path, sensor: str) -> pd.DataFrame:
    """F1 + confidence mapping for one sensor; every column read as text, then cast explicitly."""
    pattern = (folder / "*.csv").as_posix()
    conf = ("confidence" if sensor == "viirs-snpp" else
            "CASE WHEN TRY_CAST(confidence AS INTEGER) >= 80 THEN 'h' "
            "WHEN TRY_CAST(confidence AS INTEGER) >= 30 THEN 'n' ELSE 'l' END")
    return con.sql(f"""
        SELECT '{sensor}' AS sensor,
               CASE WHEN filename LIKE '%\\_NRT\\_%' ESCAPE '\\' THEN 'NRT' ELSE 'SP' END AS product,
               strptime(acq_date || ' ' || lpad(acq_time, 4, '0'), '%Y-%m-%d %H%M')::TIMESTAMP AS utc_naive,
               CAST(latitude AS DOUBLE) AS lat, CAST(longitude AS DOUBLE) AS lon,
               {conf} AS confidence, CAST(frp AS DOUBLE) AS frp, daynight,
               TRY_CAST("type" AS INTEGER) AS fire_type
        FROM read_csv('{pattern}', all_varchar = true, union_by_name = true, filename = true, header = true)
    """).df()


def build(raw: Path) -> tuple[pd.DataFrame, pd.DataFrame, int]:
    con = duckdb.connect()
    con.sql("SET enable_progress_bar = false")
    pts = pd.concat([read_sensor(con, raw / s, s) for s in SENSORS], ignore_index=True)
    n0 = len(pts)
    pts = pts.drop_duplicates(["sensor", "product", "utc_naive", "lat", "lon"])  # F2
    dropped = n0 - len(pts)
    pts.insert(2, "utc", pd.to_datetime(pts.pop("utc_naive")).dt.tz_localize("UTC"))
    pts["fire_type"] = pts.fire_type.astype("Int8")
    pts["usable"] = pts.confidence.isin(["n", "h"]) & (pts.fire_type.isna() | (pts.fire_type == 0))  # F3
    pts["dist_km"], pts["bearing_deg"] = distance_bearing(pts.lat.to_numpy(), pts.lon.to_numpy())  # F5
    pts["within_300km"] = pts.dist_km <= RADIUS_KM
    pts["region"] = region(pts.lat.to_numpy(), pts.lon.to_numpy())  # F6
    for c in ("sensor", "product", "confidence", "daynight", "region"):
        pts[c] = pts[c].astype("category")
    pts = pts.sort_values(["sensor", "utc", "lat", "lon"]).reset_index(drop=True)
    return pts, days_table(pts), dropped


def days_table(pts: pd.DataFrame) -> pd.DataFrame:
    """F4 on every UTC date between the first and last downloaded date (a date with no point is still a row)."""
    d = pts.assign(date=pts.utc.dt.date)
    n = d.pivot_table(index="date", columns="sensor", values="lat", aggfunc="size", observed=True, fill_value=0)
    span = pd.date_range(d.date.min(), d.date.max(), freq="D").date
    n = n.reindex(span, fill_value=0).reindex(columns=list(SENSORS), fill_value=0)
    out = pd.DataFrame({"date": span, "n_viirs_snpp": n["viirs-snpp"].to_numpy(), "n_modis": n["modis"].to_numpy()})
    out["snpp_missing"] = (out.n_viirs_snpp == 0) & (out.n_modis > 0)
    return out


def run(root: Path) -> None:
    pts, days, dropped = build(root / "raw" / "firms_area")
    out = root / "processed"
    pts.to_parquet(out / "fire_points.parquet", index=False)
    days.to_parquet(out / "fire_days.parquet", index=False)
    v = pts[pts.sensor == "viirs-snpp"]
    print(f"{len(pts):,} points ({dropped:,} exact duplicates dropped), {days.date.min()}..{days.date.max()} UTC "
          f"-> {out / 'fire_points.parquet'}")
    print(f"VIIRS S-NPP usable: {v.usable.sum():,}/{len(v):,}; by region:",
          v[v.usable].region.value_counts().to_dict())
    miss = days[days.snpp_missing]
    print(f"S-NPP outage days (F4): {len(miss)} -> {[str(x) for x in miss.date]}")
