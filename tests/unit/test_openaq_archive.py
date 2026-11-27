"""Archive keys come from a remote S3 listing, so they are untrusted: a crafted key must never become a
path outside the data directory (path traversal). No network, no data needed.
"""
from pathlib import Path

import pytest

from aqp.ingest.openaq_archive import local_path

GOOD = "records/csv.gz/locationid=7441/year=2024/month=01/location-7441-20240115.csv.gz"


def test_valid_key_maps_inside_root(tmp_path: Path):
    dest = local_path(GOOD, tmp_path)
    assert dest.is_relative_to(tmp_path.resolve())
    assert dest.as_posix().endswith("locationid=7441/year=2024/month=01/location-7441-20240115.csv.gz")


@pytest.mark.parametrize("key", [
    "records/csv.gz/../../../etc/passwd",
    "records/csv.gz/locationid=7441/../../../../outside.csv.gz",
    "records/csv.gz/locationid=7441/year=2024/month=01/..%2f..%2fx.csv.gz",
    "/etc/passwd",
    "C:/Windows/win.ini",
    "records/csv.gz/locationid=7441/year=2024/month=01/location-7441-20240115.csv.gz/../../x",
    "records/parquet/locationid=7441/year=2024/month=01/location-7441-20240115.parquet",
    "",
])
def test_unexpected_keys_are_refused(tmp_path: Path, key: str):
    with pytest.raises(ValueError):
        local_path(key, tmp_path)
