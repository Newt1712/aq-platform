"""Download weather and fire data for the years BEFORE the study window, for the US embassy station.

Why a separate root: transform/fires.py and transform/weather.py read every file of their raw folders, so
older files in <data>/raw would silently change the tables that the finished analyses use. Everything here
goes to <data>/extension/raw, laid out like <data>/raw. PM2.5 of these years is not downloaded again: the
OpenAQ files of the embassy (ids EMBASSY_IDS) are already in <data>/raw/openaq.

Reads   <data>/interim/stations.csv                              (embassy coordinates)
Writes  <data>/extension/raw/weather/era5_7441.json              one Open-Meteo ERA5 answer, immutable
        <data>/extension/raw/firms_area/<sensor>/<SOURCE>_<start>.csv   same layout as ingest/firms_area.py
Needs   FIRMS_MAP_KEY (environment or .env, never printed).
CLI: aqp ingest history
"""
import json
import time
import urllib.parse
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

from aqp.config import DOWNLOAD_START, secret
from aqp.http import get
from aqp.ingest import firms_area, weather

EMBASSY_IDS = (7441, 2539)  # the same site; 2539 holds most of 2016
HISTORY_START = date(2015, 12, 31)  # one day early so UTC covers local midnight (UTC+7)
HISTORY_END = DOWNLOAD_START - timedelta(days=1)  # the study-window downloads begin the next day


def extension_root(root: Path) -> Path:
    return root / "extension"


def download_weather(root: Path) -> None:
    dest = extension_root(root) / "raw" / "weather" / f"era5_{EMBASSY_IDS[0]}.json"
    if dest.exists():
        print(f"weather: {dest.name} already on disk", flush=True)
        return
    stations = pd.read_csv(root / "interim" / "stations.csv").drop_duplicates("location_id")
    s = stations[stations.location_id == EMBASSY_IDS[0]].iloc[0]
    q = urllib.parse.urlencode({"latitude": round(s.lat, 4), "longitude": round(s.lon, 4),
                                "start_date": HISTORY_START.isoformat(), "end_date": HISTORY_END.isoformat(),
                                "hourly": ",".join(weather.HOURLY), "timezone": "GMT", "models": "era5",
                                "wind_speed_unit": "ms"})
    data = json.loads(get(f"{weather.URL}?{q}", timeout=300, backoff=30))
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(".part")
    tmp.write_text(json.dumps(data), encoding="utf-8", newline="\n")
    tmp.replace(dest)
    hours = data["hourly"]
    filled = {k: sum(v is not None for v in hours[k]) for k in weather.HOURLY}
    print(f"weather: grid {data['latitude']},{data['longitude']}, {len(hours['time'])} hours; filled {filled}",
          flush=True)


def download_fires(root: Path) -> None:
    key = secret("FIRMS_MAP_KEY")
    available = firms_area.availability(key)
    for sensor, code in firms_area.SENSORS.items():
        sp_end = available[f"{code}_SP"][1]
        if sp_end < HISTORY_END:
            raise SystemExit(f"{code}_SP ends {sp_end}, before {HISTORY_END}")
        out = extension_root(root) / "raw" / "firms_area" / sensor
        out.mkdir(parents=True, exist_ok=True)
        new = 0
        for day, days, kind in firms_area.chunks(sp_end, HISTORY_START, HISTORY_END):
            source = f"{code}_{kind}"
            dest = out / f"{source}_{day.isoformat()}.csv"
            if dest.exists():
                continue
            text = firms_area.fetch_text(f"{firms_area.API}/area/csv/{key}/{source}/{firms_area.BBOX}/{days}/"
                                         f"{day.isoformat()}")
            if not text.startswith("latitude"):
                raise SystemExit(f"{source} {day}: unexpected answer: {text[:120]}")
            tmp = dest.with_suffix(".part")
            tmp.write_text(text, encoding="utf-8", newline="\n")
            tmp.replace(dest)
            new += 1
            if new % 50 == 0:
                print(f"{sensor}: {new} new files, at {day}", flush=True)
            time.sleep(1)
        print(f"{sensor}: {new} new, {len(list(out.glob('*.csv')))} files", flush=True)


def run(root: Path) -> None:
    download_weather(root)
    download_fires(root)
