"""Size facts of the OpenAQ S3 archive used in the report (section 2.1).

(1) Global: the number of locationid=... folders under records/csv.gz/ (anonymous S3 LIST with delimiter, the
    archive is public; about 60 requests).
(2) Asia-20: from the full listing saved by src/aqp/ingest/openaq_inventory.py (data/interim/s3_inventory_asia.parquet,
    one row per file): files, gz bytes, stations with files, file-size quantiles, files per year, China after 2021.
Appends rows (at, quantity, value, source) to reports/platform/archive_counts.csv.

Usage: python platform/scenarios/archive_counts.py [--inventory data/interim/s3_inventory_asia.parquet] [--no-global]
"""
import argparse
import csv
import re
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "reports" / "platform" / "archive_counts.csv"
BUCKET = "https://openaq-data-archive.s3.amazonaws.com/"


def global_locations() -> int:
    n, token = 0, None
    while True:
        q = {"list-type": "2", "prefix": "records/csv.gz/", "delimiter": "/"}
        if token:
            q["continuation-token"] = token
        req = urllib.request.Request(BUCKET + "?" + urllib.parse.urlencode(q), headers={"User-Agent": "aqp-archive-counts"})
        xml = urllib.request.urlopen(req, timeout=90).read().decode()
        n += len(re.findall(r"<Prefix>records/csv\.gz/locationid=\d+/</Prefix>", xml))
        m = re.search(r"<NextContinuationToken>([^<]+)", xml)
        if not m:
            return n
        token = m.group(1)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--inventory", default=str(ROOT / "data" / "interim" / "s3_inventory_asia.parquet"))
    ap.add_argument("--no-global", action="store_true")
    a = ap.parse_args()
    at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    rows = []
    if not a.no_global:
        rows.append(("global_locationid_folders", global_locations(), "anonymous S3 LIST, delimiter /"))
    inv = pd.read_parquet(a.inventory)
    src = Path(a.inventory).name
    year = inv["day"].dt.year
    q = inv["bytes"].quantile([0.5, 0.9, 0.99])
    rows += [("asia20_files", len(inv), src), ("asia20_gz_bytes", int(inv["bytes"].sum()), src),
             ("asia20_stations_with_files", inv["location_id"].nunique(), src),
             ("asia20_file_bytes_p50", round(q[0.5]), src), ("asia20_file_bytes_p90", round(q[0.9]), src),
             ("asia20_file_bytes_p99", round(q[0.99]), src)]
    rows += [(f"asia20_files_{y}", int(c), src) for y, c in year.value_counts().sort_index().items()]
    rows += [(f"asia20_stations_{y}", int(c), src) for y, c in inv.groupby(year)["location_id"].nunique().items()]
    rows += [(f"cn_files_{y}", int(c), src) for y, c in year[inv["iso"] == "CN"].value_counts().sort_index().items()]
    new = not OUT.exists()
    with OUT.open("a", newline="", encoding="utf-8") as h:
        w = csv.writer(h)
        if new:
            w.writerow(["at", "quantity", "value", "source"])
        for r in rows:
            w.writerow([at, *r])
            print(r)


if __name__ == "__main__":
    main()
