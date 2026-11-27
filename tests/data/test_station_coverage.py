"""Guard against silently missing stations (found 2026-11-26: a 25 km API radius dropped 6 reference
stations of the Hanoi network). Every reference monitor inside the Hanoi box must be downloaded, and
the box used to download must be the box used to build the table."""
import json

import pytest

from aqp import config
from aqp.ingest import openaq_archive
from aqp.transform import build_hourly

DATA = config.data_dir()
META = DATA / "raw" / "openaq_meta" / "locations_vn.json"
needs_meta = pytest.mark.skipif(not META.exists(), reason="no local data (CI): locations_vn.json missing")


def test_same_hanoi_box():
    # both modules must take the box from config, not define their own
    assert openaq_archive.HANOI_BBOX is config.HANOI_BBOX
    assert build_hourly.HANOI_BBOX is config.HANOI_BBOX


@needs_meta
def test_every_hanoi_monitor_downloaded():
    wanted = set(openaq_archive.hanoi_monitors(DATA))
    have = {int(p.name.split("=")[1]) for p in (DATA / "raw" / "openaq").glob("locationid=*")}
    assert wanted <= have, f"reference monitors not downloaded: {sorted(wanted - have)}"


@needs_meta
def test_metadata_is_country_wide():
    meta = json.loads(META.read_text(encoding="utf-8"))
    lats = [x["coordinates"]["latitude"] for x in meta["results"]]
    assert min(lats) < 12 and max(lats) > 20, "locations_vn.json must cover the whole country, not a radius"
