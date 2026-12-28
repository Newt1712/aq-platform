"""Bulk ingest: OpenAQ public S3 archive -> landing bucket (Cloudflare R2), no local copy on the way.

Which files: rows of the S3 inventory (`aqp ingest openaq-inventory`) for the chosen countries and months.
Key layout:  records/csv.gz/<rest> in the archive  ->  s3://landing/openaq/<rest>  (what Spark reads)
Creates the buckets landing and curated if missing, and uploads the station catalog to s3://landing/openaq_meta/locations_asia.json.

Rules
  I1 resume      the landing bucket is the checkpoint: a key that exists with the inventory size is skipped,
                 so an interrupted run continues where it stopped and a second full run copies nothing
  I2 immutable   an object is written only if its body is exactly the inventory size. A source file that
                 changed since the inventory (`size_mismatch`) or disappeared (`missing`) is reported and
                 not written; refresh the inventory to pick it up
  I3 keys        keys must match the archive layout; anything else stops the run before it copies
  I4 failures    one failed file does not stop the run; MAX_CONSECUTIVE_ERRORS in a row does (storage or
                 network is down). Problems go to a CSV; the exit code is 1 if the scope is not complete

Source: anonymous (public bucket). Target: any S3 API, set by S3_ENDPOINT, S3_REGION, S3_ACCESS_KEY,
S3_SECRET_KEY, LANDING_BUCKET, CURATED_BUCKET.
Prints one JSON line starting with BULK_STATS.

Usage: python s3_bulk.py --countries VN,LA,KH,TH --from 2019-01 --to 2026-10 [--limit N] [--dry-run]
"""
import argparse
import csv
import itertools
import json
import os
import re
import sys
import time
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from pathlib import Path

import pandas as pd

SOURCE_BUCKET = "openaq-data-archive"
SOURCE_PREFIX = "records/csv.gz/"
BUCKET = os.environ.get("LANDING_BUCKET") or "landing"
CURATED_BUCKET = os.environ.get("CURATED_BUCKET") or "curated"  # written by Spark, which does not create buckets
PREFIX = "openaq/"
CATALOG_KEY = "openaq_meta/locations_asia.json"
KEY_RE = re.compile(r"records/csv\.gz/locationid=\d+/year=\d{4}/month=\d{2}/location-\d+-\d{8}\.csv\.gz")
MAX_CONSECUTIVE_ERRORS = 100


def month_start(text: str) -> pd.Timestamp:
    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", text):
        raise ValueError(f"month must be YYYY-MM, got {text!r}")
    return pd.Timestamp(text + "-01")


def select(inventory: pd.DataFrame, countries: list[str], first: str, last: str) -> dict[str, int]:
    """{landing key: size} for the countries and the months first..last (both included)."""
    unknown = sorted(set(countries) - set(inventory["iso"].dropna()))
    if unknown:
        raise ValueError(f"countries not in the inventory: {unknown}")
    start, end = month_start(first), month_start(last) + pd.offsets.MonthBegin(1)
    if start >= end:
        raise ValueError(f"empty period: {first}..{last}")
    rows = inventory[inventory["iso"].isin(countries) & (inventory["day"] >= start) & (inventory["day"] < end)]
    wanted = {}
    for key, size in zip(rows["key"], rows["bytes"]):
        if not KEY_RE.fullmatch(key):  # I3
            raise ValueError(f"unexpected archive key: {key!r}")
        wanted[landing_key(key)] = int(size)
    return dict(sorted(wanted.items()))


def landing_key(source_key: str) -> str:
    return PREFIX + source_key.removeprefix(SOURCE_PREFIX)


def source_key(key: str) -> str:
    return SOURCE_PREFIX + key.removeprefix(PREFIX)


def station_prefix(key: str) -> str:
    return "/".join(key.split("/")[:2]) + "/"


def list_prefix(s3, prefix: str) -> dict[str, int]:
    found = {}
    for page in s3.get_paginator("list_objects_v2").paginate(Bucket=BUCKET, Prefix=prefix):
        found.update({o["Key"]: o["Size"] for o in page.get("Contents", [])})
    return found


def list_existing(s3, wanted: dict[str, int], workers: int) -> dict[str, int]:
    """Objects already in landing under the stations of `wanted` (one listing per station, in parallel)."""
    prefixes = sorted({station_prefix(k) for k in wanted})
    existing = {}
    with ThreadPoolExecutor(workers) as ex:
        for found in ex.map(lambda p: list_prefix(s3, p), prefixes):
            existing.update(found)
    return existing


def pending(wanted: dict[str, int], existing: dict[str, int]) -> list[tuple[str, int]]:
    """I1: what is not in landing with the expected size."""
    return [(k, size) for k, size in wanted.items() if existing.get(k) != size]


def error_code(e: Exception) -> str:
    return str(getattr(e, "response", {}).get("Error", {}).get("Code", ""))


def copy_one(source, target, key: str, size: int) -> tuple[str, str]:
    """(status, detail); status is copied | missing | size_mismatch | error. Never raises."""
    try:
        try:
            body = source.get_object(Bucket=SOURCE_BUCKET, Key=source_key(key))["Body"].read()
        except Exception as e:
            if error_code(e) == "NoSuchKey":
                return "missing", "not in the archive"
            raise
        if len(body) != size:  # I2
            return "size_mismatch", f"inventory {size} B, archive {len(body)} B"
        target.put_object(Bucket=BUCKET, Key=key, Body=body)
        return "copied", ""
    except Exception as e:  # I4
        return "error", f"{type(e).__name__}: {e}"


def copy_all(source, target, todo: list[tuple[str, int]], workers: int, progress_every: int = 5000):
    """Copy with a bounded queue. Returns (counts, problems, bytes copied, aborted)."""
    counts = dict.fromkeys(("copied", "missing", "size_mismatch", "error"), 0)
    problems, copied_bytes, in_a_row, aborted, done_n = [], 0, 0, False, 0
    items, t0 = iter(todo), time.monotonic()
    with ThreadPoolExecutor(workers) as ex:
        running = {}

        def submit(n):
            for key, size in itertools.islice(items, n):
                running[ex.submit(copy_one, source, target, key, size)] = (key, size)

        submit(workers * 4)
        while running:
            done, _ = wait(running, return_when=FIRST_COMPLETED)
            for future in done:
                key, size = running.pop(future)
                status, detail = future.result()
                counts[status] += 1
                done_n += 1
                in_a_row = in_a_row + 1 if status == "error" else 0
                if status == "copied":
                    copied_bytes += size
                else:
                    problems.append((key, status, detail))
                if done_n % progress_every == 0:
                    rate = done_n / (time.monotonic() - t0)
                    print(f"  {done_n:,}/{len(todo):,}  {rate:.0f} files/s  "
                          f"ETA {(len(todo) - done_n) / rate / 60:.0f} min  errors {counts['error']}", flush=True)
            aborted = aborted or in_a_row >= MAX_CONSECUTIVE_ERRORS
            if not aborted:
                submit(len(done))
    return counts, problems, copied_bytes, aborted


def ensure_buckets(target) -> None:
    """The platform's buckets (idempotent), so a fresh cluster needs no separate setup step.
    Asks about each bucket by name: a key limited to some buckets may not be allowed to list all of them."""
    for name in (BUCKET, CURATED_BUCKET):
        try:
            target.head_bucket(Bucket=name)
        except Exception as e:
            if error_code(e) not in ("404", "NoSuchBucket"):
                raise
            target.create_bucket(Bucket=name)


def upload_catalog(target, path: Path) -> bool:
    """True if uploaded, False if landing already holds the same bytes."""
    body = path.read_bytes()
    try:
        if target.get_object(Bucket=BUCKET, Key=CATALOG_KEY)["Body"].read() == body:
            return False
    except Exception as e:
        if error_code(e) != "NoSuchKey":
            raise
    target.put_object(Bucket=BUCKET, Key=CATALOG_KEY, Body=body)
    return True


def ingest(source, target, wanted: dict[str, int], workers: int, limit: int | None = None,
           dry_run: bool = False) -> tuple[dict, list]:
    existing = list_existing(target, wanted, workers)
    todo = pending(wanted, existing)
    stats = {"wanted_files": len(wanted), "wanted_bytes": sum(wanted.values()),
             "already_in_landing": len(wanted) - len(todo), "to_copy": len(todo)}
    if dry_run:
        return stats, []
    batch = todo if limit is None else todo[:limit]
    t0 = time.monotonic()
    counts, problems, copied_bytes, aborted = copy_all(source, target, batch, workers)
    seconds = time.monotonic() - t0
    # Verify against what landing lists now, not against what the copy loop believes it did.
    left = pending(wanted, list_existing(target, wanted, workers))
    stats |= counts | {"attempted": len(batch), "copied_bytes": copied_bytes, "copy_seconds": round(seconds, 1),
                       "files_per_second": round(counts["copied"] / seconds, 1) if seconds else 0.0,
                       "aborted": aborted, "not_in_landing": len(left), "complete": not left}
    return stats, problems


def client(workers: int, endpoint: str | None = None, key: str | None = None, secret: str | None = None,
           region: str = "us-east-1"):
    """endpoint None = the public OpenAQ bucket on AWS (us-east-1), unsigned."""
    import boto3  # imported here so the pure functions are testable without it
    from botocore import UNSIGNED
    from botocore.config import Config

    options = dict(max_pool_connections=workers, connect_timeout=10, read_timeout=60,
                   retries={"max_attempts": 5, "mode": "standard"})
    if endpoint is None:
        return boto3.client("s3", region_name="us-east-1", config=Config(signature_version=UNSIGNED, **options))
    return boto3.client("s3", endpoint_url=endpoint, region_name=region, aws_access_key_id=key,
                        aws_secret_access_key=secret, config=Config(
                            s3={"addressing_style": "path"}, request_checksum_calculation="when_required",
                            response_checksum_validation="when_required", **options))


def data_dir() -> Path:
    """AQP_DATA_DIR (containers), else <repo>/data for a run from the checkout."""
    value = os.environ.get("AQP_DATA_DIR")
    return Path(value) if value else Path(__file__).resolve().parents[2] / "data"


def main() -> None:
    data = data_dir()
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--countries", required=True, help="ISO codes, e.g. VN,LA,KH,TH")
    p.add_argument("--from", dest="first", required=True, help="first month YYYY-MM")
    p.add_argument("--to", dest="last", required=True, help="last month YYYY-MM, included")
    p.add_argument("--workers", type=int, default=32)
    p.add_argument("--limit", type=int, help="copy at most N pending files (trial run)")
    p.add_argument("--dry-run", action="store_true", help="only count what is pending")
    p.add_argument("--inventory", type=Path, default=data / "interim" / "s3_inventory_asia.parquet")
    p.add_argument("--catalog", type=Path, default=data / "raw" / "openaq_meta" / "locations_asia.json")
    p.add_argument("--report", type=Path, default=data / "interim" / "bulk_ingest_problems.csv")
    a = p.parse_args()
    if a.workers < 1 or (a.limit is not None and a.limit < 1):
        p.error("--workers and --limit must be positive")
    countries = [c.strip().upper() for c in a.countries.split(",") if c.strip()]
    key, secret = os.environ.get("S3_ACCESS_KEY"), os.environ.get("S3_SECRET_KEY")
    endpoint = os.environ.get("S3_ENDPOINT")
    if not key or not secret or not endpoint:
        raise SystemExit("S3_ENDPOINT/S3_ACCESS_KEY/S3_SECRET_KEY not set (.env.r2)")

    inventory = pd.read_parquet(a.inventory, columns=["key", "bytes", "day", "iso"])
    wanted = select(inventory, countries, a.first, a.last)
    if not wanted:
        raise SystemExit("no files in the inventory for this scope")
    del inventory
    source = client(a.workers)
    target = client(a.workers, endpoint, key, secret,
                    os.environ.get("S3_REGION") or "us-east-1")
    print(f"target bucket: {BUCKET}", flush=True)
    if not a.dry_run:
        ensure_buckets(target)
        print(f"catalog uploaded: {upload_catalog(target, a.catalog)}", flush=True)
    stats, problems = ingest(source, target, wanted, a.workers, a.limit, a.dry_run)
    if not a.dry_run:
        a.report.parent.mkdir(parents=True, exist_ok=True)
        with a.report.open("w", encoding="utf-8", newline="") as fh:
            w = csv.writer(fh, lineterminator="\n")
            w.writerow(["key", "status", "detail"])
            w.writerows(sorted(problems))
    scope = {"bucket": BUCKET, "countries": countries, "from": a.first, "to": a.last, "workers": a.workers}
    print("BULK_STATS " + json.dumps(scope | stats))
    # A trial run (--limit) is judged on its own files; a full run on the whole scope.
    failed = bool(problems) or (not a.dry_run and a.limit is None and not stats["complete"])
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
