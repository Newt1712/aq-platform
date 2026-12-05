"""platform/ingest/s3_bulk.py: scope selection and rules I1-I4, on in-memory fake S3 clients.
No network, no cluster, no boto3, no data.
"""
import importlib.util
import io
from pathlib import Path

import pandas as pd
import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "platform" / "ingest" / "s3_bulk.py"
if not SCRIPT.exists():
    pytest.skip("platform/ is not part of this image", allow_module_level=True)
spec = importlib.util.spec_from_file_location("s3_bulk", SCRIPT)
B = importlib.util.module_from_spec(spec)
spec.loader.exec_module(B)


def key(loc: int, day: str) -> str:
    return f"records/csv.gz/locationid={loc}/year={day[:4]}/month={day[4:6]}/location-{loc}-{day}.csv.gz"


class NoSuchKey(Exception):
    response = {"Error": {"Code": "NoSuchKey"}}


class FakeS3:
    def __init__(self, objects=None, broken=False):
        self.objects, self.broken, self.gets, self.puts = dict(objects or {}), broken, 0, []

    def get_object(self, Bucket, Key):
        self.gets += 1
        if self.broken:
            raise ConnectionError("down")
        if Key not in self.objects:
            raise NoSuchKey()
        return {"Body": io.BytesIO(self.objects[Key])}

    def put_object(self, Bucket, Key, Body):
        self.puts.append(Key)
        self.objects[Key] = Body

    def get_paginator(self, name):
        objects = self.objects

        class Pages:
            def paginate(self, Bucket, Prefix):
                found = [{"Key": k, "Size": len(v)} for k, v in sorted(objects.items()) if k.startswith(Prefix)]
                return [{"Contents": found[i:i + 2]} for i in range(0, len(found), 2)] or [{}]

        return Pages()


def inventory(*rows):
    return pd.DataFrame([{"key": key(loc, day), "bytes": size, "day": pd.Timestamp(day), "iso": iso}
                         for loc, day, size, iso in rows])


def scope(files: dict[tuple[int, str], bytes]):
    """(wanted, source objects) for files {(location, day): body}."""
    wanted = {B.landing_key(key(*f)): len(body) for f, body in files.items()}
    return wanted, {key(*f): body for f, body in files.items()}


FILES = {(1, "20240101"): b"a", (1, "20240102"): b"bb", (12, "20240101"): b"ccc"}


def test_select_filters_country_and_months_inclusive():
    inv = inventory((1, "20181231", 1, "VN"), (1, "20190101", 2, "VN"), (1, "20190228", 3, "VN"),
                    (1, "20190301", 4, "VN"), (2, "20190115", 5, "CN"))
    assert B.select(inv, ["VN"], "2019-01", "2019-02") == {
        "openaq/locationid=1/year=2019/month=01/location-1-20190101.csv.gz": 2,
        "openaq/locationid=1/year=2019/month=02/location-1-20190228.csv.gz": 3}


def test_select_refuses_bad_input():
    inv = inventory((1, "20190101", 1, "VN"))
    with pytest.raises(ValueError, match="not in the inventory"):
        B.select(inv, ["VN", "XX"], "2019-01", "2019-02")
    with pytest.raises(ValueError, match="YYYY-MM"):
        B.select(inv, ["VN"], "2019-13", "2020-01")
    with pytest.raises(ValueError, match="empty period"):
        B.select(inv, ["VN"], "2019-02", "2019-01")
    inv.loc[0, "key"] = "records/csv.gz/../../x"
    with pytest.raises(ValueError, match="unexpected archive key"):
        B.select(inv, ["VN"], "2019-01", "2019-01")


def test_key_mapping_round_trip():
    k = key(7441, "20240115")
    assert B.landing_key(k).startswith("openaq/locationid=7441/year=2024/")
    assert B.source_key(B.landing_key(k)) == k
    assert B.station_prefix(B.landing_key(k)) == "openaq/locationid=7441/"


def test_copies_then_second_run_copies_nothing():
    wanted, src = scope(FILES)
    source, target = FakeS3(src), FakeS3()
    stats, problems = B.ingest(source, target, wanted, workers=4)
    assert (stats["copied"], stats["complete"], problems) == (3, True, [])
    assert stats["copied_bytes"] == 6
    source.gets, target.puts = 0, []
    again, _ = B.ingest(source, target, wanted, workers=4)
    assert (again["already_in_landing"], again["copied"], source.gets, target.puts) == (3, 0, 0, [])


def test_resume_copies_only_missing_and_wrong_size():
    wanted, src = scope(FILES)
    keys = list(wanted)
    target = FakeS3({keys[0]: src[B.source_key(keys[0])], keys[1]: b"truncated!"})
    stats, _ = B.ingest(FakeS3(src), target, wanted, workers=2)
    assert stats["already_in_landing"] == 1
    assert sorted(target.puts) == sorted(keys[1:])
    assert stats["complete"]


def test_changed_and_missing_sources_are_reported_not_written():
    wanted, src = scope(FILES)
    changed, gone = list(wanted)[:2]
    src[B.source_key(changed)] = b"revised content"
    del src[B.source_key(gone)]
    target = FakeS3()
    stats, problems = B.ingest(FakeS3(src), target, wanted, workers=2)
    assert {(k, s) for k, s, _ in problems} == {(changed, "size_mismatch"), (gone, "missing")}
    assert changed not in target.objects and gone not in target.objects
    assert (stats["copied"], stats["not_in_landing"], stats["complete"]) == (1, 2, False)


def test_limit_and_dry_run():
    wanted, src = scope(FILES)
    source, target = FakeS3(src), FakeS3()
    stats, _ = B.ingest(source, target, wanted, workers=2, dry_run=True)
    assert (stats["to_copy"], source.gets, target.puts) == (3, 0, [])
    stats, _ = B.ingest(source, target, wanted, workers=2, limit=2)
    assert (stats["attempted"], stats["copied"], stats["not_in_landing"]) == (2, 2, 1)


def test_stops_when_every_file_fails():
    wanted = {B.landing_key(key(1, f"2024{m:02d}{d:02d}")): 1 for m in range(1, 13) for d in range(1, 29)}
    source = FakeS3(broken=True)
    stats, problems = B.ingest(source, FakeS3(), wanted, workers=4)
    assert stats["aborted"] and not stats["complete"]
    # stops after the threshold; only the already queued files are still tried
    assert B.MAX_CONSECUTIVE_ERRORS <= source.gets <= B.MAX_CONSECUTIVE_ERRORS + 4 * 4 + 4 < len(wanted)
    assert len(problems) == source.gets


def test_catalog_uploaded_only_when_changed(tmp_path: Path):
    path = tmp_path / "c.json"
    path.write_bytes(b"{}")
    target = FakeS3()
    assert B.upload_catalog(target, path) is True
    assert B.upload_catalog(target, path) is False
    path.write_bytes(b'{"VN": []}')
    assert B.upload_catalog(target, path) is True
    assert target.objects[B.CATALOG_KEY] == b'{"VN": []}'


class Buckets:
    def __init__(self, names, denied=False):
        self.names, self.denied, self.created = list(names), denied, []

    def head_bucket(self, Bucket):
        if self.denied or Bucket not in self.names:
            e = Exception("head_bucket failed")
            e.response = {"Error": {"Code": "403" if self.denied else "404"}}
            raise e

    def create_bucket(self, Bucket):
        self.names.append(Bucket)
        self.created.append(Bucket)


def test_creates_only_the_missing_buckets():
    target = Buckets(["landing"])
    B.ensure_buckets(target)
    B.ensure_buckets(target)
    assert target.created == ["curated"]


def test_denied_bucket_access_is_an_error_not_a_create():
    target = Buckets(["landing", "curated"], denied=True)
    with pytest.raises(Exception, match="head_bucket"):
        B.ensure_buckets(target)
    assert target.created == []
