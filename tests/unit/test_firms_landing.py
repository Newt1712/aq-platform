"""platform/ingest/firms_landing.py: call plan and rules F1-F4, on a fake API and a fake S3. No network."""
import gzip
import importlib.util
from datetime import date
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "platform" / "ingest" / "firms_landing.py"
if not SCRIPT.exists():
    pytest.skip("platform/ is not part of this image", allow_module_level=True)
spec = importlib.util.spec_from_file_location("firms_landing", SCRIPT)
F = importlib.util.module_from_spec(spec)
spec.loader.exec_module(F)

KEY = "SECRETKEY123"
HEADER = "latitude,longitude,bright_ti4,scan,track,acq_date,acq_time,satellite,instrument,confidence,version,bright_ti5,frp,daynight\n"
AVAIL = ("data_id,min_date,max_date\nVIIRS_SNPP_SP,2012-01-20,2024-01-07\nVIIRS_SNPP_NRT,2024-01-01,2026-12-04\n"
         "MODIS_SP,2000-11-01,2024-01-03\nMODIS_NRT,2024-01-01,2026-12-04\n")


class FakeS3:
    def __init__(self):
        self.objects = {}

    def put_object(self, Bucket, Key, Body):
        self.objects[Key] = Body

    def get_paginator(self, name):
        objects = self.objects

        class Pages:
            def paginate(self, Bucket, Prefix):
                return [{"Contents": [{"Key": k} for k in sorted(objects) if k.startswith(Prefix)]}]

        return Pages()


class FakeApi:
    def __init__(self, broken_after=None, answer=None):
        self.calls, self.broken_after, self.answer = [], broken_after, answer

    def __call__(self, url):
        assert url.startswith("https://api/")
        if "data_availability" in url:
            return AVAIL
        self.calls.append(url)
        if self.broken_after is not None and len(self.calls) > self.broken_after:
            raise ConnectionError("URLError")
        if self.answer is not None:
            return self.answer
        day = url.rsplit("/", 1)[1]
        return HEADER + f"10.5,104.2,330.1,0.4,0.4,{day},516,N,VIIRS,n,2,290.0,3.1,D\n"


def run(s3, api, **kw):
    return F.ingest(s3, api, "https://api", KEY, date(2024, 1, 1), date(2024, 1, 12), pause=0, **kw)


def test_chunks_split_at_the_sp_end_and_cover_every_day():
    got = list(F.chunks(date(2024, 1, 7), date(2024, 1, 1), date(2024, 1, 12)))
    assert got == [(date(2024, 1, 1), 5, "SP"), (date(2024, 1, 6), 2, "SP"), (date(2024, 1, 8), 5, "NRT")]
    assert sum(n for _, n, _ in got) == 12


def test_writes_gzip_of_the_answer_then_rerun_fetches_nothing():
    s3, api = FakeS3(), FakeApi()
    first = run(s3, api)
    # VIIRS: SP ends 01-07 -> 3 calls; MODIS: SP ends 01-03 -> 01-01..03, 01-04..08, 01-09..12
    assert (first["calls"], first["written"], first["rows"], first["complete"]) == (6, 6, 6, True)
    k = "firms/area/viirs-snpp/VIIRS_SNPP_NRT_2024-01-08_5d.csv.gz"
    assert gzip.decompress(s3.objects[k]).decode().startswith(HEADER)
    again = run(s3, FakeApi())
    assert (again["pending"], again["written"]) == (0, 0)  # F1


def test_error_text_is_not_stored():
    s3 = FakeS3()
    stats = run(s3, FakeApi(answer="Invalid MAP_KEY."))  # F2: the API answers errors with status 200
    assert s3.objects == {} and stats["failed"] == F.MAX_CONSECUTIVE_ERRORS and stats["aborted"]
    assert not stats["complete"]


def test_stops_after_consecutive_failures_and_resumes():
    s3, api = FakeS3(), FakeApi(broken_after=1)
    stats = run(s3, api)
    assert stats["written"] == 1 and stats["failed"] == F.MAX_CONSECUTIVE_ERRORS and stats["aborted"]  # F3
    assert run(s3, FakeApi())["written"] == 5


def test_key_never_printed(capsys):
    s3 = FakeS3()
    run(s3, FakeApi(broken_after=0))
    out = capsys.readouterr()
    assert KEY not in out.out + out.err  # F4


def test_rate_limit_answer_waits_and_repeats_it_is_not_a_failure():
    class Throttled(FakeApi):
        def __call__(self, url):
            if "data_availability" not in url and not self.calls:
                self.calls.append(url)
                return "You have exceeded your transaction limit. Try again later."
            return super().__call__(url)

    waits, s3 = [], FakeS3()
    st = F.ingest(s3, Throttled(), "https://api", KEY, date(2024, 1, 1), date(2024, 1, 12), pause=0,
                  sleep=waits.append)
    assert (st["written"], st["failed"], st["rate_limited"], st["complete"]) == (6, 0, 1, True)
    assert F.RATE_WAIT in waits


def test_only_known_servers_get_the_key():
    assert F.api_base(None) == F.APIS[0] and F.api_base(F.APIS[1] + "/") == F.APIS[1]
    with pytest.raises(SystemExit):
        F.api_base("https://example.org/api")
