"""CROSS-CHECK ONLY since 2026-11-24: the analysis uses firms_area.py (one bounding box, all years).

Download NASA FIRMS active-fire archives (yearly country CSVs, no key) for the region around Hanoi.

Countries: Vietnam, Laos ("Lao_PDR" in FIRMS file names), China (Yunnan/Guangxi border is within 300 km).
Sensors:   VIIRS S-NPP (375 m) and MODIS (1 km). VIIRS NOAA-20 has no yearly country files.
Writes     <data>/raw/firms/<sensor>/<year>/<sensor>_<year>_<country>.csv   raw, immutable once written
           <data>/raw/firms/manifest.csv                                     file, bytes, download time (UTC)

Known limitation (checked 2026-11-24): yearly files exist for 2022-2025 only (2026: firms_area.py).
`acq_time` is HHMM in UTC.
CLI: aqp ingest firms-country
"""
import csv
from datetime import datetime, timezone
from pathlib import Path

from aqp.http import get

BASE = "https://firms.modaps.eosdis.nasa.gov/data/country"
SENSORS = ["viirs-snpp", "modis"]
YEARS = [2022, 2023, 2024, 2025]
COUNTRIES = ["Vietnam", "Lao_PDR", "China"]


def run(root: Path) -> None:
    base = root / "raw" / "firms"
    manifest = base / "manifest.csv"
    rows = list(csv.DictReader(manifest.open(encoding="utf-8"))) if manifest.exists() else []
    for sensor in SENSORS:
        for year in YEARS:
            for country in COUNTRIES:
                name = f"{sensor}_{year}_{country}.csv"
                dest = base / sensor / str(year) / name
                if dest.exists():
                    continue
                data = get(f"{BASE}/{sensor}/{year}/{name}", timeout=300, attempts=1)
                dest.parent.mkdir(parents=True, exist_ok=True)
                tmp = dest.with_suffix(".part")
                tmp.write_bytes(data)
                tmp.replace(dest)
                rows.append({"file": dest.relative_to(root).as_posix(), "bytes": len(data),
                             "downloaded_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")})
                print(f"{name}: {len(data) / 1e6:.1f} MB", flush=True)
    base.mkdir(parents=True, exist_ok=True)
    with manifest.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["file", "bytes", "downloaded_utc"])
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} files in manifest")
