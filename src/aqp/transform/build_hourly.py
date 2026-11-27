"""Stage 1: raw OpenAQ archive -> one tidy hourly table + a station registry (Hanoi, 11/2022-10/2026).

Reads   <data>/raw/openaq/locationid=*/year=*/month=*/*.csv.gz   (immutable)
        <data>/raw/openaq_meta/locations_vn.json                  (provider, monitor type)
Writes  <data>/interim/openaq_hourly.parquet   one row = station x parameter x UTC hour
        <data>/interim/stations.csv            one row = station x parameter (registry + profile)
        <data>/interim/build_steps.csv         record counts before/after every rule

Rules
  B1 window      local time 2022-11-01 00:00 -> 2026-11-01 00:00 (Asia/Ho_Chi_Minh), end exclusive
  B2 Hanoi only  station coordinates inside config.HANOI_BBOX (decided by location, not by ID)
  B3 duplicates  identical (station, sensor, parameter, timestamp) records are kept once
  B4 sentinels   value <= -50 (-999, -9999) means "no data": excluded before averaging
  B5 hourly mean mean of the valid records whose timestamp falls in the UTC hour;
                 n_expected = 60 / native interval, so sub-hourly stations can be checked for
                 completeness in QC (EPA convention: an hour needs >= 75% of its records)
Timestamps are used as labels; whether OpenAQ stamps the start or end of the averaging period is
checked later with the diurnal cycle (QC report, open issues).

CLI: aqp transform build-hourly
"""
import csv
import gzip
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

from aqp.config import HANOI_BBOX, TZ
from aqp.config import STUDY_END as END
from aqp.config import STUDY_START as START

SENTINEL_MAX = -50
SOURCE_BY_PROVIDER = {"AirNow": "us_embassy", "Hanoi Air Quality Monitoring Network": "hanoi_network"}


def read_file(path):
    rows, meta = [], None
    with gzip.open(path, "rt", encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            if meta is None:
                meta = (int(r["location_id"]), r["location"], float(r["lat"]), float(r["lon"]))
            rows.append((r["location_id"], r["sensors_id"], r["datetime"], r["parameter"], r["units"], r["value"]))
    return rows, meta


def run(root: Path) -> None:
    out = root / "interim"
    out.mkdir(parents=True, exist_ok=True)
    steps = []

    def step(name, before, after, note):
        steps.append({"step": name, "records_before": before, "records_after": after,
                      "removed": before - after, "note": note})
        print(f"{name:14s} {before:>10,} -> {after:>10,}  {note}")

    # ---- read every daily file from 2022 on (the window starts 11/2022) ----
    files = sorted(f for d in (root / "raw" / "openaq").glob("locationid=*") for f in d.rglob("*.csv.gz")
                   if int(f.parent.parent.name.split("=")[1]) >= 2022)
    with ThreadPoolExecutor(16) as ex:
        parts = list(ex.map(read_file, files))
    raw = pd.DataFrame([x for rows, _ in parts for x in rows],
                       columns=["location_id", "sensors_id", "datetime", "parameter", "units", "value"])
    raw = raw.astype({"location_id": "int64", "sensors_id": "int64", "parameter": "category", "units": "category"})
    raw["value"] = pd.to_numeric(raw["value"], errors="coerce")
    meta = pd.DataFrame([m for _, m in parts if m], columns=["location_id", "name", "lat", "lon"])
    sites = meta.groupby("location_id").agg(name=("name", "first"), lat=("lat", "median"), lon=("lon", "median"))
    n0 = len(raw)
    print(f"read {len(files):,} files, {n0:,} records, {raw.location_id.nunique()} stations")

    # ---- B2 Hanoi only, by coordinates ----
    hanoi = sites[sites.lat.between(*HANOI_BBOX["lat"]) & sites.lon.between(*HANOI_BBOX["lon"])].index
    raw = raw[raw.location_id.isin(hanoi)]
    dropped = sorted(set(sites.index) - set(hanoi))
    step("B2_hanoi", n0, len(raw), f"outside Hanoi bbox: {[f'{i} {sites.name[i]}' for i in dropped]}")

    # ---- B1 window ----
    raw["utc"] = pd.to_datetime(raw["datetime"], utc=True, format="ISO8601")
    n = len(raw)
    raw = raw[(raw.utc >= START.tz_convert("UTC")) & (raw.utc < END.tz_convert("UTC"))]
    step("B1_window", n, len(raw), f"{START:%Y-%m-%d} -> {END:%Y-%m-%d} local, end exclusive")

    # ---- B3 exact duplicates ----
    n = len(raw)
    raw = raw.drop_duplicates(["location_id", "sensors_id", "parameter", "utc"])
    step("B3_duplicates", n, len(raw), "same station, sensor, parameter, timestamp")

    # ---- profile per station x parameter (before sentinels are removed) ----
    raw = raw.sort_values(["location_id", "parameter", "sensors_id", "utc"])
    gap_min = raw.groupby(["location_id", "parameter", "sensors_id"], observed=True).utc.diff().dt.total_seconds() / 60
    raw["gap_min"] = gap_min
    units = raw.groupby("parameter", observed=True).units.unique()
    print("units per parameter:", {p: list(u) for p, u in units.items()})
    assert all(len(u) == 1 for u in units), "mixed units within a parameter: convert before going on"

    # ---- B4 sentinels ----
    sentinel = raw.value <= SENTINEL_MAX
    n = len(raw)
    step("B4_sentinels", n, n - int(sentinel.sum()), "value <= -50 (-999/-9999) = no data, excluded before averaging")

    prof = (raw.assign(sentinel=sentinel, integer=(raw.value % 1 == 0) & ~sentinel)
               .groupby(["location_id", "parameter"], observed=True)
               .agg(unit=("units", "first"), records=("value", "size"), sentinels=("sentinel", "sum"),
                    sensors=("sensors_id", "nunique"), interval_min=("gap_min", "median"),
                    share_integer=("integer", "mean"), first_utc=("utc", "min"), last_utc=("utc", "max")))
    prof["interval_min"] = prof.interval_min.round().fillna(60).astype("int64")
    prof["n_expected"] = (60 // prof.interval_min.clip(lower=1, upper=60)).astype("int16")

    # ---- B5 hourly mean of valid records ----
    v = raw[~sentinel].copy()
    v["hour"] = v.utc.dt.floor("h")
    hourly = (v.groupby(["location_id", "parameter", "hour"], observed=True)
                .agg(value=("value", "mean"), n_raw=("value", "size"), n_sensors=("sensors_id", "nunique"))
                .reset_index().rename(columns={"hour": "utc"}))
    hourly = hourly.merge(prof[["unit", "n_expected"]].reset_index(), on=["location_id", "parameter"], how="left")
    step("B5_hourly", len(v), len(hourly), "valid records -> station x parameter x UTC hour")
    multi = int((hourly.n_sensors > 1).sum())
    print(f"hours mixing more than one sensor of the same parameter: {multi:,}")

    # ---- registry: profile + OpenAQ metadata ----
    meta_path = root / "raw" / "openaq_meta" / "locations_vn.json"
    locs = {r["id"]: r for r in json.loads(meta_path.read_text(encoding="utf-8"))["results"]}
    reg = prof.reset_index().merge(sites.reset_index(), on="location_id", how="left")
    reg["provider"] = reg.location_id.map(lambda i: (locs.get(i, {}).get("provider") or {}).get("name"))
    reg["is_monitor"] = reg.location_id.map(lambda i: locs.get(i, {}).get("isMonitor"))
    reg["source"] = reg.provider.map(SOURCE_BY_PROVIDER)
    assert reg.source.notna().all(), f"unknown provider: {reg.loc[reg.source.isna(), ['location_id', 'provider']]}"
    counts = hourly.groupby(["location_id", "parameter"], observed=True).size().rename("hours").reset_index()
    reg = reg.merge(counts, on=["location_id", "parameter"], how="left")
    reg["hours"] = reg.hours.fillna(0).astype(int)
    for c in ("first_utc", "last_utc"):
        reg[c.replace("_utc", "_local")] = reg.pop(c).dt.tz_convert(TZ).dt.strftime("%Y-%m-%d")
    reg = reg[["location_id", "name", "source", "provider", "is_monitor", "lat", "lon", "parameter", "unit",
               "interval_min", "share_integer", "sensors", "records", "sentinels", "hours", "first_local", "last_local"]]

    hourly = hourly.merge(reg[["location_id", "parameter", "source"]], on=["location_id", "parameter"])
    hourly = hourly[["location_id", "source", "parameter", "unit", "utc", "value", "n_raw", "n_expected", "n_sensors"]]
    hourly.to_parquet(out / "openaq_hourly.parquet", index=False)
    reg.round(3).to_csv(out / "stations.csv", index=False, lineterminator="\n")
    pd.DataFrame(steps).to_csv(out / "build_steps.csv", index=False, lineterminator="\n")
    print(f"\nwrote {len(hourly):,} hourly rows, {reg.location_id.nunique()} stations -> {out}")

