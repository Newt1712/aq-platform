"""Download ERA5 boundary_layer_height from Copernicus CDS to fill the Open-Meteo gap (2024-01..2024-06).

Why: Open-Meteo returns empty BLH for 2024-01..06 in every model (see weather.py). The CDS is the
original ERA5 source. All of 2024 is downloaded: Jul-Dec overlaps Open-Meteo and is used to check
that the two copies agree before any gap is filled (check() below).

Needs   CDSAPI_URL, CDSAPI_KEY (environment or .env, never printed), the optional dependencies
        `pip install -e ".[cds]"`, and the ERA5 single-levels licence accepted once on the CDS website.
Writes  <data>/raw/weather/cds/era5_blh_2024-<MM>[-<MM>...].nc   raw, immutable once written.
        The file name lists the months it holds: era5_blh_2024-01.nc, era5_blh_2024-06-07-08-09-10-11-12.nc
CLI     aqp ingest era5-blh            download every missing month in ONE request
        aqp ingest era5-blh --check    compare with Open-Meteo

Why one request (changed 2026-11-26): every CDS request waits in the server queue (5-13 h each in
Nov 2026), so one request per month meant 12 waits, about 2 days for 4 months. The data is tiny
(about 110 kB per month), so all missing months go into a single request and wait once.
Why a lock file: two copies of this job once ran at the same time, queued the same months twice and
the slower one overwrote a finished raw file (2024-04). Now a second run stops at once, and a finished
file is never replaced.
"""
import json
import os
import re
from pathlib import Path

from aqp.config import secret

YEAR = 2024
AREA = [21.5, 105.5, 20.5, 106.25]  # N, W, S, E: covers the 6 ERA5 grid points used by the 38 stations
NAME_RE = re.compile(rf"^era5_blh_{YEAR}-(\d\d(?:-\d\d)*)\.nc$")
LOCK = ".download.lock"


def covered_months(out_dir: Path) -> set[int]:
    """Months already on disk, read from the file names."""
    months = set()
    for p in out_dir.glob(f"era5_blh_{YEAR}-*.nc"):
        m = NAME_RE.match(p.name)
        if m:
            months |= {int(x) for x in m.group(1).split("-")}
    return months


def batch_name(months: list[int]) -> str:
    return f"era5_blh_{YEAR}-" + "-".join(f"{m:02d}" for m in sorted(months)) + ".nc"


def request(months: list[int]) -> dict:
    return {"product_type": ["reanalysis"], "variable": ["boundary_layer_height"],
            "year": [str(YEAR)], "month": [f"{m:02d}" for m in sorted(months)],
            "day": [f"{d:02d}" for d in range(1, 32)], "time": [f"{h:02d}:00" for h in range(24)],
            "area": AREA, "data_format": "netcdf", "download_format": "unarchived"}


def acquire_lock(out_dir: Path) -> Path:
    lock = out_dir / LOCK
    try:
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        raise SystemExit(f"another era5-blh download is running ({lock} exists). "
                         "If no download is running, delete the lock file and retry.") from None
    os.write(fd, str(os.getpid()).encode())
    os.close(fd)
    return lock


def download(out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    missing = sorted(set(range(1, 13)) - covered_months(out_dir))
    if not missing:
        print("all 12 months on disk", flush=True)
        return
    import cdsapi

    lock = acquire_lock(out_dir)
    try:
        client = cdsapi.Client(url=secret("CDSAPI_URL"), key=secret("CDSAPI_KEY"), quiet=True)
        dest = out_dir / batch_name(missing)
        tmp = dest.with_suffix(".part")
        print(f"one CDS request for months {missing}; the queue wait can take many hours", flush=True)
        client.retrieve("reanalysis-era5-single-levels", request(missing), str(tmp))
        if tmp.read_bytes()[:2] == b"PK":  # CDS sometimes zips multi-month results despite "unarchived"
            dest = dest.with_suffix(".zip")
        if dest.exists():
            raise SystemExit(f"{dest.name} already exists; raw files are never overwritten ({tmp.name} kept)")
        tmp.replace(dest)
        print(f"{dest.name}: {dest.stat().st_size / 1e3:.0f} kB", flush=True)
    finally:
        lock.unlink(missing_ok=True)


def open_cds(cds_dir: Path):
    """Every CDS file (one-month and batch) as one dataset with `blh`, sorted by time.

    Why xr.concat and not xr.open_mfdataset (2026-11-27): open_mfdataset needs dask, which is not installed,
    so --check failed with "chunk manager 'dask' is not available". Files are loaded and closed at once
    (about 110 kB per month), so no file handle stays open. Two files holding the same hour are refused.
    """
    import xarray as xr

    files = sorted(cds_dir.glob(f"era5_blh_{YEAR}-*.nc"))
    if not files:
        raise SystemExit(f"no CDS files in {cds_dir}")
    parts = []
    for f in files:
        with xr.open_dataset(f) as d:
            parts.append(d["blh"].reset_coords(drop=True).load())  # drop scalar coords such as `number`
    tdim = "valid_time" if "valid_time" in parts[0].dims else "time"
    blh = xr.concat(parts, dim=tdim).sortby(tdim)
    times = blh.indexes[tdim]
    if times.has_duplicates:
        raise SystemExit(f"CDS files overlap in time (first repeated hour {times[times.duplicated()][0]}); "
                         "each month must be in exactly one file")
    return blh.to_dataset(name="blh")


def check(root: Path) -> None:
    """Max |CDS - Open-Meteo| BLH per grid point on hours where Open-Meteo has a value."""
    import pandas as pd

    ds = open_cds(root / "raw" / "weather" / "cds")
    manifest = pd.read_csv(root / "raw" / "weather" / "manifest.csv")
    for (glat, glon), grp in manifest.groupby(["grid_lat", "grid_lon"]):
        om = json.loads((root / "raw" / "weather" / f"era5_{grp.location_id.iloc[0]}.json").read_text())["hourly"]
        om = pd.Series(om["boundary_layer_height"], index=pd.to_datetime(om["time"]), dtype="float")
        cds = ds["blh"].sel(latitude=glat, longitude=glon).to_series()
        cds.index = pd.to_datetime(cds.index)
        both = pd.concat({"om": om, "cds": cds}, axis=1).loc[str(YEAR)]
        gap = both.om.isna() & both.cds.notna()
        diff = (both.cds - both.om).abs().dropna()
        print(f"grid {glat},{glon}: overlap {len(diff)} h, max|diff| {diff.max():.2f} m, "
              f"mean|diff| {diff.mean():.2f} m, CDS fills {gap.sum()} h")


def run(root: Path, check_only: bool = False) -> None:
    if check_only:
        check(root)
    else:
        download(root / "raw" / "weather" / "cds")
