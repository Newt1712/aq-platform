"""Download NASA FIRMS active fires for one fixed bounding box over the whole study window (area API).

Why a box and not the yearly country files (firms_country.py): yearly files stop at 2025, and mixing
country cuts (VN+LA+CN) with a box adds Thailand/Myanmar points only in some years. Checked 2026-11-24
on 2025-03-01..05: all 8,191 country-file points inside the box are in the API result, and the API adds
2,485 more (23 %) from other countries. So every year comes from this module; firms_country.py stays as
a cross-check only.

Box      BBOX = 100-111 E, 16-26 N (about 500 km around Hanoi; includes parts of TH/MM by design)
Sources  *_SP (standard processing) where available, *_NRT after the SP end date; column `source`
         is not in the file, it is in the file name. Availability is read from the API at run time.
Writes   <data>/raw/firms_area/<sensor>/<SOURCE>_<start>.csv  one file per 5-day call (API maximum),
         raw, immutable once written; header-only day = no detection OR outage (see Gaps).
Needs    FIRMS_MAP_KEY (environment or .env, never printed). Limit 5000 transactions / 10 min.
Server   environment variable AQP_FIRMS_API picks one of APIS (default: the first). firms2 is NASA's second
         host; checked 2026-12-01 with four 5-day calls (both sensors, 2023 and 2024): rows, columns and
         values identical to the files on disk from the first host. The URL holds the key, so no other
         address is accepted.
Note     acq_time is HHMM UTC but NOT zero-padded here ("516" = 05:16), unlike the yearly files.
Gaps     (checked 2026-11-24) VIIRS S-NPP returns header-only for 2024-11-03..05, 2026-03-10..12,
         2026-04-28..30 while MODIS and VIIRS NOAA-20 have fires: satellite outage, NOT zero fires.
         The fire QC step must mark such days missing (rule: S-NPP 0 and MODIS > 0 -> missing).
CLI      aqp ingest firms-area
"""
import os
import time
from datetime import date, timedelta
from pathlib import Path

from aqp.config import DOWNLOAD_END, DOWNLOAD_START, secret
from aqp.http import get

APIS = ("https://firms.modaps.eosdis.nasa.gov/api", "https://firms2.modaps.eosdis.nasa.gov/api")


def api_base(choice: str | None) -> str:
    """The server to send the key to: the default, or one of APIS."""
    if not choice:
        return APIS[0]
    if choice.rstrip("/") not in APIS:
        raise SystemExit(f"AQP_FIRMS_API must be one of {APIS}: the request URL holds the key")
    return choice.rstrip("/")


API = api_base(os.environ.get("AQP_FIRMS_API"))
BBOX = "100,16,111,26"  # W,S,E,N
SENSORS = {"viirs-snpp": "VIIRS_SNPP", "modis": "MODIS"}
DAYS = 5


def fetch_text(url: str) -> str:
    return get(url, timeout=180, backoff=30, secret_in_url=True).decode("utf-8")  # the URL holds the key


def availability(k: str) -> dict[str, tuple[date, date]]:
    rows = [line.split(",") for line in fetch_text(f"{API}/data_availability/csv/{k}/ALL").splitlines()[1:]]
    return {r[0]: (date.fromisoformat(r[1]), date.fromisoformat(r[2])) for r in rows if len(r) == 3}


def chunks(sp_end: date, start: date = DOWNLOAD_START, end: date = DOWNLOAD_END):
    """5-day calls, split at the SP/NRT boundary so no call mixes the two."""
    d = start
    while d <= end:
        last = min(d + timedelta(days=DAYS - 1), end)
        if d <= sp_end < last:
            last = sp_end
        yield d, (last - d).days + 1, "SP" if last <= sp_end else "NRT"
        d = last + timedelta(days=1)


def run(root: Path) -> None:
    k = secret("FIRMS_MAP_KEY")
    avail = availability(k)
    for sensor, code in SENSORS.items():
        sp_end = avail[f"{code}_SP"][1]
        out = root / "raw" / "firms_area" / sensor
        out.mkdir(parents=True, exist_ok=True)
        n = 0
        for d, days, kind in chunks(sp_end):
            src = f"{code}_{kind}"
            dest = out / f"{src}_{d.isoformat()}.csv"
            if dest.exists():
                continue
            text = fetch_text(f"{API}/area/csv/{k}/{src}/{BBOX}/{days}/{d.isoformat()}")
            if not text.startswith("latitude"):
                raise SystemExit(f"{src} {d}: unexpected answer: {text[:120]}")
            tmp = dest.with_suffix(".part")
            tmp.write_text(text, encoding="utf-8", newline="\n")
            tmp.replace(dest)
            n += 1
            time.sleep(1)
        files = sorted(out.glob("*.csv"))
        print(f"{sensor}: {n} new, {len(files)} files, SP until {sp_end}", flush=True)
