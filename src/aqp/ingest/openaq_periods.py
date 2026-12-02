"""Evidence for what the archive's `datetime` means: the measurement periods the OpenAQ v3 API reports.

The archive files carry one timestamp per record and no period. The API returns, for the same records,
`period.datetimeFrom` and `period.datetimeTo`. This downloads the API answer for a few sample days of
EVERY station, so that rule B6 of build_hourly is checked per station, not assumed from a few.

Reads   <data>/raw/openaq/                   to choose the sample files
Writes  <data>/raw/openaq_api_periods/location-<id>-<yyyymmdd>-<sensor>.json   raw API answer, immutable
Sample  per station, from its PM2.5 files inside the study window: one day in EVERY month with data (the day
        with the most records). The convention is not constant in time for every station, so a few days are
        not enough. For the sensors in FULL_HISTORY, whose convention changed, the whole history of the study
        window is downloaded as well (full/, FULL_WINDOW_DAYS per request). An existing file is not
        downloaded again.
Needs OPENAQ_API_KEY (environment or .env); the key is never printed.
CLI: aqp ingest openaq-periods      then: aqp profile timestamps
"""
import csv
import gzip
import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from aqp.config import OPENAQ_API, STUDY_END, STUDY_START, secret
from aqp.http import RateLimiter, get

PER_MINUTE = 30  # half of the API's documented per-minute limit
FULL_HISTORY = ((7441, 21632, date(2022, 10, 31), date(2025, 4, 11)),)  # station, sensor, from, to
FULL_WINDOW_DAYS, PAGE = 35, 1000


def day_of(path: Path) -> str:
    return path.name.rsplit("-", 1)[1].split(".")[0]


def pm25_records(path: Path) -> list:
    with gzip.open(path, "rt", encoding="utf-8", newline="") as f:
        return [r for r in csv.DictReader(f) if r["parameter"] == "pm25"]


def sample_files(files: list) -> list:
    """files: one station's archive files. One per month inside the study window: the day with the most
    PM2.5 records (days with a record or two are weak evidence)."""
    lo, hi = f"{STUDY_START:%Y%m%d}", f"{STUDY_END:%Y%m%d}"
    best = {}
    for f in sorted(files, key=day_of):
        if not lo <= day_of(f) < hi:
            continue
        n, month = len(pm25_records(f)), day_of(f)[:6]
        if n and (month not in best or n > best[month][0]):
            best[month] = (n, f)
    return [best[m][1] for m in sorted(best)]


def station_ids(root: Path) -> list:
    """Every station of the pipeline (hand-checked registry written by build_hourly)."""
    with open(root / "interim" / "stations.csv", encoding="utf-8", newline="") as f:
        return sorted({int(r["location_id"]) for r in csv.DictReader(f)})


def run(root: Path) -> None:
    out = root / "raw" / "openaq_api_periods"
    out.mkdir(parents=True, exist_ok=True)
    headers = {"X-API-Key": secret("OPENAQ_API_KEY")}
    limiter = RateLimiter(PER_MINUTE)
    downloaded = skipped = 0
    for station in station_ids(root):
        files = list((root / "raw" / "openaq" / f"locationid={station}").rglob("*.csv.gz"))
        for f in sample_files(files):
            rows = pm25_records(f)
            sensor = rows[0]["sensors_id"]
            dest = out / f"location-{station}-{day_of(f)}-{sensor}.json"
            if dest.exists():
                skipped += 1
                continue
            stamps = [datetime.fromisoformat(r["datetime"]).astimezone(timezone.utc) for r in rows]
            lo, hi = min(stamps) - timedelta(hours=2), max(stamps) + timedelta(hours=2)
            url = (f"{OPENAQ_API}/sensors/{sensor}/measurements?datetime_from={lo:%Y-%m-%dT%H:%M:%SZ}"
                   f"&datetime_to={hi:%Y-%m-%dT%H:%M:%SZ}&limit=1000")
            body = json.loads(get(url, headers=headers, limiter=limiter, attempts=4))
            dest.write_text(json.dumps(body, ensure_ascii=False), encoding="utf-8", newline="\n")
            downloaded += 1
    full = out / "full"
    full.mkdir(exist_ok=True)
    for station, sensor, first, last in FULL_HISTORY:
        day = first
        while day < last:
            until = day + timedelta(days=FULL_WINDOW_DAYS)
            dest = full / f"location-{station}-{sensor}-{day:%Y%m%d}.json"
            if dest.exists():
                skipped += 1
            else:
                url = (f"{OPENAQ_API}/sensors/{sensor}/measurements?datetime_from={day}T00:00:00Z"
                       f"&datetime_to={until}T00:00:00Z&limit={PAGE}")
                body = json.loads(get(url, headers=headers, limiter=limiter, attempts=4))
                if len(body["results"]) >= PAGE:
                    raise SystemExit(f"{dest.name}: the answer fills a whole page, records would be missing")
                dest.write_text(json.dumps(body, ensure_ascii=False), encoding="utf-8", newline="\n")
                downloaded += 1
            day = until
    print(f"{downloaded} answers downloaded, {skipped} already on disk -> {out}")
