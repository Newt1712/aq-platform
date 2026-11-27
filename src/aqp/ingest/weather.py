"""Download hourly ERA5 weather from Open-Meteo for every OpenAQ station in Hanoi (no API key).

Reads   <data>/interim/stations.csv                       (station coordinates, from build_hourly.py)
Writes  <data>/raw/weather/era5_<location_id>.json         raw API response, immutable once written
        <data>/raw/weather/manifest.csv                    station -> ERA5 grid point, download time (UTC)

Known limitation (checked 2026-11-24): boundary_layer_height is empty for 2024-01..2024-06 in every
Open-Meteo model (era5, era5_seamless, ecmwf_ifs). Fill it from Copernicus CDS (era5_blh_cds.py).
CLI: aqp ingest weather
"""
import csv
import json
import time
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from aqp.config import DOWNLOAD_END, DOWNLOAD_START
from aqp.http import get

URL = "https://archive-api.open-meteo.com/v1/archive"
HOURLY = ["temperature_2m", "relative_humidity_2m", "dew_point_2m", "precipitation", "wind_speed_10m",
          "wind_direction_10m", "surface_pressure", "boundary_layer_height", "shortwave_radiation", "cloud_cover"]


def fetch(lat: float, lon: float) -> dict:
    q = urllib.parse.urlencode({"latitude": lat, "longitude": lon, "start_date": DOWNLOAD_START.isoformat(),
                                "end_date": DOWNLOAD_END.isoformat(), "hourly": ",".join(HOURLY),
                                "timezone": "GMT", "models": "era5", "wind_speed_unit": "ms"})
    return json.loads(get(f"{URL}?{q}", timeout=180, backoff=30))  # free tier: back off on 429


def run(root: Path) -> None:
    out_dir = root / "raw" / "weather"
    out_dir.mkdir(parents=True, exist_ok=True)
    stations = pd.read_csv(root / "interim" / "stations.csv").drop_duplicates("location_id")
    manifest = out_dir / "manifest.csv"
    rows = list(csv.DictReader(manifest.open(encoding="utf-8"))) if manifest.exists() else []
    done = {int(r["location_id"]) for r in rows}

    for s in stations.itertuples():
        if s.location_id in done:
            continue
        data = fetch(round(s.lat, 4), round(s.lon, 4))
        (out_dir / f"era5_{s.location_id}.json").write_text(json.dumps(data), encoding="utf-8", newline="\n")
        rows.append({"location_id": s.location_id, "station_lat": s.lat, "station_lon": s.lon,
                     "grid_lat": data["latitude"], "grid_lon": data["longitude"],
                     "hours": len(data["hourly"]["time"]),
                     "downloaded_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")})
        print(f"{s.location_id}: grid {data['latitude']},{data['longitude']}", flush=True)
        time.sleep(5)

    with manifest.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    grids = {(float(r["grid_lat"]), float(r["grid_lon"])) for r in rows}  # csv rows are str, new rows float
    print(f"{len(rows)} stations -> {len(grids)} distinct ERA5 grid points")
