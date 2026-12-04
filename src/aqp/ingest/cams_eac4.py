"""Download CAMS global reanalysis EAC4 surface PM2.5 at the grid point nearest the US embassy, for fixed windows.

Used only as an independent check of suspicious embassy days (data card 5.29, docs/problem.md 2.1 "CK"); never as
data for an analysis. EAC4 is a model, so it is a reference, not ground truth.

Needs   CDSAPI_KEY (environment or .env, never printed): the ECMWF personal access token works on the ADS too.
        ADSAPI_URL optional, default ADS_URL. The EAC4 licence must have been accepted on the ADS website once.
Writes  <data>/raw/cams_eac4/eac4_pm25_<first day>_<last day>.nc   one file per window, never overwritten
CLI     aqp ingest cams-eac4
"""
import os
from pathlib import Path

from aqp.config import secret

ADS_URL = "https://ads.atmosphere.copernicus.eu/api"
POINT = (21.0, 105.75)  # the grid point of the earlier files (data card 5.29)
# (first, last) day of each window; the "CK" windows: each clean day +- 21 days, overlapping windows merged
WINDOWS = (("2017-06-15", "2017-11-08"), ("2018-12-19", "2019-01-30"))
TIMES = [f"{h:02d}:00" for h in range(0, 24, 3)]


def request(first: str, last: str) -> dict:
    lat, lon = POINT
    return {"variable": ["particulate_matter_2.5um"], "date": [f"{first}/{last}"], "time": TIMES,
            "area": [lat, lon, lat, lon], "data_format": "netcdf"}


def target(root: Path, first: str, last: str) -> Path:
    return root / "raw" / "cams_eac4" / f"eac4_pm25_{first}_{last}.nc"


def run(root: Path) -> None:
    import cdsapi

    todo = [(a, b) for a, b in WINDOWS if not target(root, a, b).exists()]
    if not todo:
        print("every EAC4 window is on disk")
        return
    client = cdsapi.Client(url=os.environ.get("ADSAPI_URL", ADS_URL), key=secret("CDSAPI_KEY"), quiet=True)
    for first, last in todo:
        dest = target(root, first, last)
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_suffix(".part")
        client.retrieve("cams-global-reanalysis-eac4", request(first, last), str(tmp))
        if tmp.read_bytes()[:2] == b"PK":
            raise SystemExit(f"{tmp.name} is a zip archive, expected one NetCDF file; kept for inspection")
        tmp.replace(dest)
        print(f"{dest.name}: {dest.stat().st_size / 1e3:.1f} kB")
