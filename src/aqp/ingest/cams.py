"""Download CAMS global model air quality for central Hanoi from Open-Meteo (no API key).

COMPARISON ONLY: never used to fill gaps in measured data (model emissions do not follow real
day-to-day activity, e.g. Tet; see the plan, section 2).
Writes  <data>/raw/cams/cams_hanoi.json   raw API response, immutable once written
CLI: aqp ingest cams
"""
import json
import urllib.parse
from pathlib import Path

from aqp.config import DOWNLOAD_END, DOWNLOAD_START, HANOI_CENTER
from aqp.http import get

URL = "https://air-quality-api.open-meteo.com/v1/air-quality"


def run(root: Path) -> None:
    out = root / "raw" / "cams" / "cams_hanoi.json"
    if out.exists():
        print(f"exists, not overwritten: {out}")
        return
    q = urllib.parse.urlencode({"latitude": HANOI_CENTER[0], "longitude": HANOI_CENTER[1],
                                "start_date": DOWNLOAD_START.isoformat(), "end_date": DOWNLOAD_END.isoformat(),
                                "timezone": "GMT", "domains": "cams_global",
                                "hourly": "pm2_5,pm10,nitrogen_dioxide,carbon_monoxide"})
    data = json.loads(get(f"{URL}?{q}", timeout=180, attempts=1))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data), encoding="utf-8", newline="\n")
    print(f"{len(data['hourly']['time'])} hours, grid {data['latitude']},{data['longitude']} -> {out}")
