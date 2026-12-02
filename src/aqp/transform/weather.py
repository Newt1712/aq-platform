"""Stage 3b: raw ERA5 weather (Open-Meteo, one file per station) + CDS boundary layer -> one hourly table.

Reads   <data>/raw/weather/era5_<location_id>.json   Open-Meteo archive API, ERA5, times in UTC
        <data>/raw/weather/manifest.csv              station -> its ERA5 grid cell (grid_lat, grid_lon)
        <data>/raw/weather/cds/era5_blh_2024-*.nc    ERA5 boundary_layer_height from Copernicus CDS
Writes  <data>/processed/weather_hourly.parquet      one row = station x UTC hour of the study window

Rules
  W1 window   config.STUDY_START..STUDY_END (local) in UTC: 35,064 hours per station, the hours that
              hourly_qc.parquet can hold. The extra day downloaded before the window is dropped.
  W2 units    kept as downloaded and checked against VARIABLES. Wind is already m/s (weather.py asks
              Open-Meteo for wind_speed_unit=ms); a re-download in other units stops the build.
  W3 BLH      Open-Meteo is the primary source. Where its boundary_layer_height is empty (2024-01-01 to
              2024-06-30 UTC, in every Open-Meteo model), the CDS value of the station's own ERA5 cell
              fills it; blh_source says which ("open-meteo" | "cds"). Check 2026-11-27 on Jul-Dec 2024,
              4,416 h x 6 cells (`aqp ingest era5-blh --check`): r = 0.99999, mean |diff| 1.24 m, max 2.5 m
              (Open-Meteo rounds to 5 m), bias about 0. So both are the same ERA5 data.
  W4 nothing else is filled or interpolated: any other empty value stays NaN.
  W5 hour label  utc is the START of the hour, as in hourly_qc (build_hourly B6). ERA5 instantaneous
              variables keep their label. ACCUMULATED variables are given for the hour that ENDS at
              their label, so the value of [t, t+1) is the raw value at t+1.

ERA5 is a 0.25 deg grid: the 38 stations fall in 6 cells (28 in cell 21.0, 105.75). Within a cell, stations
differ only by Open-Meteo's elevation correction (2026-11-27: <= 0.1 degC, <= 1 % humidity, <= 0.9 hPa);
wind, rain, BLH, radiation and cloud are identical. grid_lat/grid_lon are kept so analysis can treat
weather per cell. Daily aggregates for docs/problem.md 2.3 (daily wind, rain >= 1 mm, BLH mean 09-17
local) are built in analysis from this table, by the local date of rule D1 (transform/daily.py).

CLI: aqp transform weather
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd

from aqp.config import STUDY_END, STUDY_START

VARIABLES = {  # Open-Meteo hourly variable -> unit as downloaded (hourly_units)
    "temperature_2m": "°C", "relative_humidity_2m": "%", "dew_point_2m": "°C", "precipitation": "mm",
    "wind_speed_10m": "m/s", "wind_direction_10m": "°", "surface_pressure": "hPa",
    "boundary_layer_height": "m", "shortwave_radiation": "W/m²", "cloud_cover": "%",
}
BLH = "boundary_layer_height"
ACCUMULATED = ("precipitation", "shortwave_radiation")  # W5


def parse_station(doc: dict, name: str = "?") -> pd.DataFrame:
    """One Open-Meteo response -> utc + VARIABLES, after checking units and the UTC offset (W2)."""
    if doc.get("utc_offset_seconds", 0) != 0:
        raise SystemExit(f"{name}: times are not UTC (utc_offset_seconds={doc['utc_offset_seconds']})")
    units = doc.get("hourly_units", {})
    wrong = {k: units.get(k) for k, u in VARIABLES.items() if units.get(k) != u}
    if wrong:
        raise SystemExit(f"{name}: unexpected units {wrong}; expected {VARIABLES}")
    h = doc["hourly"]
    df = pd.DataFrame({k: h[k] for k in VARIABLES}, dtype="float64")  # None -> NaN
    df.insert(0, "utc", pd.to_datetime(h["time"]).tz_localize("UTC"))
    return df


def start_labelled(w: pd.DataFrame) -> pd.DataFrame:
    """W5: one station, sorted by utc. An accumulated value moves from label t+1 to label t; where the
    next hour is not in the file it becomes NaN."""
    next_utc = w.utc.shift(-1)
    out = w.copy()
    for c in ACCUMULATED:
        out[c] = w[c].shift(-1).where(next_utc - w.utc == pd.Timedelta(hours=1))
    return out


def in_window(w: pd.DataFrame) -> pd.DataFrame:
    """W1: keep the hours of the study window (local start inclusive, local end exclusive)."""
    start, end = STUDY_START.tz_convert("UTC"), STUDY_END.tz_convert("UTC")
    return w[(w.utc >= start) & (w.utc < end)]


def cds_table(cds_dir: Path) -> pd.DataFrame:
    """CDS boundary layer as utc, grid_lat, grid_lon, blh_cds; empty if nothing was downloaded."""
    cols = ["utc", "grid_lat", "grid_lon", "blh_cds"]
    if not any(cds_dir.glob("era5_blh_*.nc")):
        print(f"WARNING no CDS files in {cds_dir}: the 2024-01..06 BLH gap stays empty "
              "(run `aqp ingest era5-blh`)")
        return pd.DataFrame(columns=cols)
    from aqp.ingest.era5_blh_cds import open_cds  # needs xarray: pip install -e ".[cds]"

    da = open_cds(cds_dir)["blh"]
    c = (da.to_series().rename("blh_cds").reset_index()
         .rename(columns={da.dims[0]: "utc", "latitude": "grid_lat", "longitude": "grid_lon"}))
    c["utc"] = pd.to_datetime(c.utc).dt.tz_localize("UTC")
    return c[cols]


def fill_blh(w: pd.DataFrame, cds: pd.DataFrame) -> pd.DataFrame:
    """W3: fill empty Open-Meteo BLH from the station's own CDS cell and record the source."""
    w, cds = w.copy(), cds.copy()
    if cds.empty:
        w["blh_source"] = np.where(w[BLH].notna(), "open-meteo", None)
        return w
    key = ["utc", "grid_lat", "grid_lon"]
    for df in (w, cds):  # 0.25 deg steps are exact in binary, rounding only guards against text parsing
        df["grid_lat"] = df.grid_lat.astype("float64").round(4)
        df["grid_lon"] = df.grid_lon.astype("float64").round(4)
    m = w.merge(cds[key + ["blh_cds"]], on=key, how="left", validate="many_to_one")
    from_cds = m[BLH].isna() & m.blh_cds.notna()
    m["blh_source"] = np.where(m[BLH].notna(), "open-meteo", np.where(from_cds, "cds", None))
    m[BLH] = m[BLH].fillna(m.blh_cds)
    return m.drop(columns="blh_cds")


def build(raw_weather: Path) -> pd.DataFrame:
    manifest = pd.read_csv(raw_weather / "manifest.csv")
    frames = []
    for row in manifest.itertuples(index=False):
        path = raw_weather / f"era5_{row.location_id}.json"
        df = in_window(start_labelled(parse_station(json.loads(path.read_text(encoding="utf-8")), path.name)))
        df.insert(0, "location_id", int(row.location_id))
        df["grid_lat"], df["grid_lon"] = row.grid_lat, row.grid_lon
        frames.append(df)
    w = fill_blh(pd.concat(frames, ignore_index=True), cds_table(raw_weather / "cds"))
    w["blh_source"] = w.blh_source.astype("category")
    cols = ["location_id", "utc", "grid_lat", "grid_lon", *VARIABLES, "blh_source"]
    return w[cols].sort_values(["location_id", "utc"]).reset_index(drop=True)


def run(root: Path) -> None:
    w = build(root / "raw" / "weather")
    out = root / "processed" / "weather_hourly.parquet"
    w.to_parquet(out, index=False)

    hours = w.groupby("location_id").size()
    print(f"{len(w):,} station-hours, {w.location_id.nunique()} stations in "
          f"{len(w[['grid_lat', 'grid_lon']].drop_duplicates())} ERA5 cells, "
          f"{hours.min():,}-{hours.max():,} hours per station -> {out}")
    print("BLH source:", w.blh_source.value_counts(dropna=False).to_dict())
    empty = w[list(VARIABLES)].isna().sum()
    print("empty values:", empty[empty > 0].to_dict() or "none")
