"""Measure the OpenAQ S3 archive for Asia without downloading it (platform scope sizing).

Step 1  OpenAQ v3 API -> every location in the chosen countries
        writes data/raw/openaq_meta/locations_asia.json      (raw API response, immutable once written)
Step 2  S3 LIST (keys + sizes only, no file content) for every location
        cache   data/interim/s3_listing_asia.jsonl           (one line per location; reruns resume)
        writes  data/interim/s3_inventory_asia.parquet       one row = one archive file (key, bytes, date)
                data/interim/s3_inventory_asia_summary.csv   files / bytes / stations per country x year

Needs OPENAQ_API_KEY (environment or .env) for step 1 only. The S3 bucket is public.
CLI: aqp ingest openaq-inventory
"""
import json
import re
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

from aqp.config import OPENAQ_API, OPENAQ_BUCKET, secret
from aqp.http import get

ISOS = "CN IN TH VN LA KH MM MY SG ID PH KR JP TW HK BD PK NP LK MN".split()
KEY_RE = re.compile(r"<Key>([^<]+)</Key>.*?<Size>(\d+)</Size>", re.S)
DATE_RE = re.compile(r"-(\d{8})\.csv\.gz$")


def fetch_locations(out: Path) -> dict:
    if out.exists():
        return json.loads(out.read_text(encoding="utf-8"))
    headers = {"X-API-Key": secret("OPENAQ_API_KEY")}
    data = {}
    for iso in ISOS:
        locs, page = [], 1
        while True:
            q = urllib.parse.urlencode({"iso": iso, "limit": 1000, "page": page})
            res = json.loads(get(f"{OPENAQ_API}/locations?{q}", headers=headers, timeout=90))["results"]
            locs += res
            time.sleep(1.1)  # API limit 60 requests/minute
            if len(res) < 1000:
                break
            page += 1
        data[iso] = locs
        print(f"{iso}: {len(locs)} locations", flush=True)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8", newline="\n")
    return data


def list_sizes(location_id: int) -> list[tuple[str, int]]:
    files, token = [], None
    prefix = f"records/csv.gz/locationid={location_id}/"
    while True:
        q = {"list-type": "2", "prefix": prefix}
        if token:
            q["continuation-token"] = token
        xml = get(OPENAQ_BUCKET + "?" + urllib.parse.urlencode(q), timeout=90).decode()
        files += [(k, int(s)) for k, s in KEY_RE.findall(xml)]
        m = re.search(r"<NextContinuationToken>([^<]+)", xml)
        if not m:
            return files
        token = m.group(1)


def run(root: Path) -> None:
    meta = fetch_locations(root / "raw" / "openaq_meta" / "locations_asia.json")
    stations = pd.DataFrame(
        [{"location_id": x["id"], "iso": iso, "is_monitor": bool(x.get("isMonitor"))}
         for iso, locs in meta.items() for x in locs]
    ).drop_duplicates("location_id")

    cache = root / "interim" / "s3_listing_asia.jsonl"
    cache.parent.mkdir(parents=True, exist_ok=True)
    done = set()
    if cache.exists():
        done = {json.loads(line)["location_id"] for line in cache.read_text(encoding="utf-8").splitlines() if line}
    todo = [i for i in stations.location_id if i not in done]
    print(f"{len(stations)} locations, {len(done)} already listed, {len(todo)} to list", flush=True)

    t0 = time.time()
    with cache.open("a", encoding="utf-8") as fh, ThreadPoolExecutor(16) as ex:
        for n, (lid, files) in enumerate(zip(todo, ex.map(list_sizes, todo)), 1):
            fh.write(json.dumps({"location_id": int(lid), "files": files}) + "\n")
            if n % 250 == 0:
                fh.flush()
                print(f"  {n}/{len(todo)} listed, {time.time() - t0:.0f}s", flush=True)

    rows = []
    for line in cache.read_text(encoding="utf-8").splitlines():
        rec = json.loads(line)
        for key, size in rec["files"]:
            m = DATE_RE.search(key)
            rows.append((rec["location_id"], key, size, m.group(1) if m else None))
    inv = pd.DataFrame(rows, columns=["location_id", "key", "bytes", "day"])
    inv["day"] = pd.to_datetime(inv["day"], format="%Y%m%d", errors="coerce")
    inv = inv.merge(stations, on="location_id", how="left")
    inv.to_parquet(root / "interim" / "s3_inventory_asia.parquet", index=False)

    inv["year"] = inv["day"].dt.year
    summ = (inv.groupby(["iso", "year"])
               .agg(files=("key", "size"), mb_gz=("bytes", lambda b: round(b.sum() / 1e6, 1)),
                    stations=("location_id", "nunique"))
               .reset_index())
    summ.to_csv(root / "interim" / "s3_inventory_asia_summary.csv", index=False, lineterminator="\n")
    print(f"\nTOTAL {len(inv):,} files, {inv.bytes.sum() / 1e9:.2f} GB gz, "
          f"{inv.location_id.nunique():,} locations with files, median file {inv.bytes.median():.0f} B")
    print(summ.groupby("year")[["files", "mb_gz", "stations"]].sum().to_string())

