"""platform/stream/poller.py: rules L1-L5 on a fake API, a fake producer and a fake clock. No network."""
import importlib.util
import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "platform" / "stream" / "poller.py"
if not SCRIPT.exists():
    pytest.skip("platform/ is not part of this image", allow_module_level=True)
spec = importlib.util.spec_from_file_location("poller", SCRIPT)
P = importlib.util.module_from_spec(spec)
spec.loader.exec_module(P)

CATALOG = {17: {"country": "VN", "lat": 21.0, "lon": 105.8}}


def row(sensor, loc, dt, value=10.0):
    return {"datetime": {"utc": dt, "local": dt}, "value": value, "coordinates": {"latitude": 21.0, "longitude": 105.8},
            "sensorsId": sensor, "locationsId": loc}


class FakeApi:
    """Every parameter: page 1 full of other-country rows, page 2 the in-scope rows, then 404."""

    def __init__(self, pages, throttle_once=False):
        self.pages, self.calls, self.throttle_once = pages, [], throttle_once

    def __call__(self, path):
        self.calls.append(path)
        if self.throttle_once:
            self.throttle_once = False
            return 429, None, {"Retry-After": "7"}
        page = int(path.rsplit("page=", 1)[1])
        pid = int(path.split("/")[2])
        rows = self.pages.get(pid, [])
        if page > len(rows):
            return 404, None, {}
        return 200, {"results": rows[page - 1]}, {"X-Ratelimit-Remaining": "50"}


class FakeProducer:
    def __init__(self):
        self.sent = []

    def produce(self, topic, key, value, on_delivery):
        self.sent.append(json.loads(value))
        on_delivery(None, None)

    def poll(self, t):
        pass

    def flush(self, t):
        pass


def clock():
    t = [0.0]
    return (lambda: t[0]), (lambda s: t.__setitem__(0, t[0] + s))


NOW = lambda: datetime(2026, 12, 5, 8, 0, 5, tzinfo=timezone.utc)  # noqa: E731


def api():
    full = [row(1000 + i, 999, "2026-12-05T07:00:00Z") for i in range(P.PAGE)]          # out of scope
    mine = [row(70, 17, "2026-12-05T07:00:00Z", 12.0), row(70, 17, "2026-12-05T07:00:00Z", 12.0),  # API repeat
            row(71, 17, "2026-12-05T06:00:00Z", 8.0)]
    return FakeApi({2: [full, mine]})


def test_cycle_sends_new_in_scope_rows_once_and_restart_sends_nothing(tmp_path):
    c, s = clock()
    lim, prod, last = P.Limiter(clock=c, sleep=s), FakeProducer(), {}
    st = P.cycle(api(), lim, prod, CATALOG, last, now=NOW)
    assert (st["requests"], st["pages"], st["in_scope"], st["new"], st["delivered"]) == (15, 2, 2, 2, 2)  # pm25: 2 pages (the 2nd is short: L5); 13 others: 404
    m = {x["sensors_id"]: x for x in prod.sent}
    assert m[70]["country"] == "VN" and m[70]["parameter"] == "pm25" and m[70]["source"] == "poller"
    assert m[70]["ingest_ts"] == "2026-12-05T08:00:05.000Z" and st["lag_p95_s"] == 7205.0
    P.save_state(tmp_path / "s.json", last)                              # L3: restart from the saved state
    again = P.cycle(api(), P.Limiter(clock=c, sleep=s), FakeProducer(), CATALOG,
                    P.load_state(tmp_path / "s.json"), now=NOW)
    assert again["new"] == 0


def test_limiter_keeps_the_per_minute_budget():
    c, s = clock()
    lim = P.Limiter(per_minute=3, clock=c, sleep=s)
    for _ in range(7):
        lim.acquire()
    assert lim.waited == 120.0  # calls 4-6 wait one minute, call 7 another


def test_429_is_waited_counted_and_retried():
    c, s = clock()
    lim = P.Limiter(clock=c, sleep=s)
    stats = {"requests": 0, "pages": 0, "http_429": 0, "http_errors": 0}
    rows = P.latest(FakeApi({2: [[row(70, 17, "2026-12-05T07:00:00Z")]]}, throttle_once=True), lim, 2, stats)
    assert len(rows) == 1 and stats["http_429"] == 1 and lim.waited == 7.0


def test_server_says_no_requests_left():
    c, s = clock()
    lim = P.Limiter(clock=c, sleep=s)
    lim.observe({"X-Ratelimit-Remaining": "0", "X-Ratelimit-Reset": "42"})
    assert lim.waited == 42.0


def test_stale_latest_values_are_counted_not_sent():
    c, s = clock()
    prod = FakeProducer()
    st = P.cycle(FakeApi({2: [[row(72, 17, "2019-03-06T02:00:00Z")]]}), P.Limiter(clock=c, sleep=s), prod,
                 CATALOG, {}, now=NOW)
    assert (st["stale"], st["new"], prod.sent) == (1, 0, [])


def test_new_only_compares_per_sensor():
    recs = {(70, "2026-12-05T07:00:00Z"): {"sensors_id": 70, "datetime": "2026-12-05T07:00:00Z"},
            (71, "2026-12-05T05:00:00Z"): {"sensors_id": 71, "datetime": "2026-12-05T05:00:00Z"}}
    out = P.new_only(recs, {"70": "2026-12-05T07:00:00Z", "71": "2026-12-05T04:00:00Z"})
    assert [m["sensors_id"] for m in out] == [71]
