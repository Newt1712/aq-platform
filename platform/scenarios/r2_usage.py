"""Storage usage of the two buckets, per top-level prefix (read-only LIST, no object is read or changed).

Reads S3_ENDPOINT, S3_REGION, S3_ACCESS_KEY, S3_SECRET_KEY, LANDING_BUCKET, CURATED_BUCKET from the environment
(the .env.r2 file). Appends one row per (bucket, prefix) to reports/platform/r2_usage.csv:
at, bucket_role, prefix, objects, bytes, mb.

Usage: python platform/scenarios/r2_usage.py [--env-file .env.r2] [--out reports/platform/r2_usage.csv]
"""
import argparse
import csv
import os
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

import boto3


def load_env(path: str) -> None:
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())


def usage(s3, bucket: str) -> dict[str, list[int]]:
    out: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for page in s3.get_paginator("list_objects_v2").paginate(Bucket=bucket):
        for o in page.get("Contents", []):
            prefix = o["Key"].split("/", 1)[0] + "/" if "/" in o["Key"] else "(root)"
            out[prefix][0] += 1
            out[prefix][1] += o["Size"]
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--env-file", default=".env.r2")
    ap.add_argument("--out", default="reports/platform/r2_usage.csv")
    a = ap.parse_args()
    if Path(a.env_file).exists():
        load_env(a.env_file)
    s3 = boto3.client("s3", endpoint_url=os.environ["S3_ENDPOINT"], region_name=os.environ.get("S3_REGION", "auto"),
                      aws_access_key_id=os.environ["S3_ACCESS_KEY"], aws_secret_access_key=os.environ["S3_SECRET_KEY"])
    at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    rows = []
    for role in ("landing", "curated"):
        for prefix, (n, b) in sorted(usage(s3, os.environ[f"{role.upper()}_BUCKET"]).items()):
            rows.append({"at": at, "bucket_role": role, "prefix": prefix, "objects": n, "bytes": b, "mb": round(b / 1e6, 1)})
    out = Path(a.out)
    new = not out.exists()
    with out.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        if new:
            w.writeheader()
        w.writerows(rows)
    for r in rows:
        print(f"{r['bucket_role']:8} {r['prefix']:14} {r['objects']:>9,} objects {r['mb']:>10,.1f} MB")
    print(f"total {sum(r['objects'] for r in rows):,} objects, {sum(r['bytes'] for r in rows) / 1e9:.3f} GB")


if __name__ == "__main__":
    main()
