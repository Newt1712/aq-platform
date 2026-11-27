"""Download OpenAQ archive files (public S3, no API key) for selected locations.

Mirrors s3://openaq-data-archive/records/csv.gz/locationid=<id>/... into <data>/raw/openaq/.
Raw files are immutable: files already on disk are skipped.
CLI: aqp ingest openaq-archive --hanoi          every reference monitor in config.HANOI_BBOX
     aqp ingest openaq-archive <id> [<id> ...]
--hanoi reads <data>/raw/openaq_meta/locations_vn.json (openaq_locations.py) and keeps isMonitor
stations inside config.HANOI_BBOX, the same box build_hourly.py uses.
"""
import json
import re
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from aqp.config import HANOI_BBOX, OPENAQ_BUCKET
from aqp.http import get


def in_hanoi(lat: float, lon: float) -> bool:
    return HANOI_BBOX["lat"][0] <= lat <= HANOI_BBOX["lat"][1] and HANOI_BBOX["lon"][0] <= lon <= HANOI_BBOX["lon"][1]


def hanoi_monitors(root: Path) -> list[int]:
    meta = json.loads((root / "raw" / "openaq_meta" / "locations_vn.json").read_text(encoding="utf-8"))
    return sorted(
        x["id"]
        for x in meta["results"]
        if x["isMonitor"] and in_hanoi(x["coordinates"]["latitude"], x["coordinates"]["longitude"])
    )


def list_keys(prefix: str) -> list[str]:
    keys, token = [], None
    while True:
        q = {"list-type": "2", "prefix": prefix}
        if token:
            q["continuation-token"] = token
        xml = get(OPENAQ_BUCKET + "?" + urllib.parse.urlencode(q), attempts=1).decode()
        keys += re.findall(r"<Key>([^<]+)</Key>", xml)
        m = re.search(r"<NextContinuationToken>([^<]+)", xml)
        if not m:
            return keys
        token = m.group(1)


def fetch(key: str, dest_root: Path) -> int:
    dest = dest_root / key.removeprefix("records/csv.gz/")
    if dest.exists():
        return 0
    dest.parent.mkdir(parents=True, exist_ok=True)
    data = get(OPENAQ_BUCKET + key, attempts=3, backoff=2)
    tmp = dest.with_suffix(".part")
    tmp.write_bytes(data)
    tmp.replace(dest)
    return 1


def run(root: Path, ids: list[int] | None = None, hanoi: bool = False) -> None:
    dest_root = root / "raw" / "openaq"
    ids = hanoi_monitors(root) if hanoi else (ids or [])
    if not ids:
        raise SystemExit("give location ids or --hanoi")
    for lid in ids:
        keys = list_keys(f"records/csv.gz/locationid={lid}/")
        with ThreadPoolExecutor(16) as ex:
            new = sum(ex.map(lambda k: fetch(k, dest_root), keys))
        print(f"location {lid}: {len(keys)} files in archive, {new} downloaded", flush=True)
