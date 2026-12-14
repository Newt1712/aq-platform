"""platform/stream/replayer.py: schedule (P1-P3), message format and delivery counting (P4), on a fake
producer and a fake clock. No Kafka, no S3."""
import importlib.util
import json
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "platform" / "stream" / "replayer.py"
if not SCRIPT.exists():
    pytest.skip("platform/ is not part of this image", allow_module_level=True)
spec = importlib.util.spec_from_file_location("replayer", SCRIPT)
R = importlib.util.module_from_spec(spec)
spec.loader.exec_module(R)


def frame(n=200):
    ts = pd.date_range("2024-01-05 00:00", periods=n, freq="1min", tz="UTC")
    return pd.DataFrame({"station_id": [i % 3 for i in range(n)], "location_id": [i % 3 for i in range(n)],
                         "sensors_id": [10 + i % 3 for i in range(n)], "parameter": "pm25", "units": "µg/m³",
                         "value": [float(i) for i in range(n)], "lat": 21.0, "lon": 105.8, "country": "VN",
                         "ts_utc": ts})


class FakeMsg:
    def __init__(self, p):
        self._p = p

    def partition(self):
        return self._p


class FakeProducer:
    def __init__(self, fail_every=0, full_once=False):
        self.sent, self.pending, self.fail_every, self.full_once = [], [], fail_every, full_once

    def produce(self, topic, key, value, on_delivery):
        if self.full_once:
            self.full_once = False
            raise BufferError()
        self.sent.append((key, json.loads(value)))
        self.pending.append(on_delivery)

    def poll(self, t):
        while self.pending:
            cb = self.pending.pop(0)
            n = len(self.sent) - len(self.pending)
            cb("boom" if self.fail_every and n % self.fail_every == 0 else None, FakeMsg(n % 6))

    def flush(self, t):
        self.poll(0)


def test_months_include_a_day_either_side():
    assert R.months(datetime(2024, 2, 1), datetime(2024, 3, 1)) == {(2024, 1), (2024, 2), (2024, 3)}


def test_schedule_is_event_order_without_late_or_dup():
    df = frame()
    plan = R.schedule(df, 0, 60, 0, seed=1)
    assert [i for _, _, i, _ in plan] == list(df.index) and {k for *_, k in plan} == {"on_time"}


def test_late_and_dup_shares_and_same_plan_for_same_seed():
    df = frame(2000)
    plan = R.schedule(df, 0.1, 60, 0.05, seed=7)
    kinds = pd.Series([k for *_, k in plan]).value_counts()
    assert kinds["on_time"] + kinds["late"] == 2000 and 150 < kinds["late"] < 250 and 60 < kinds["dup"] < 140
    times = [e for e, *_ in plan]
    assert times == sorted(times)                       # emission order
    late = [(e, df.ts_utc[i]) for e, _, i, k in plan if k == "late"]
    assert all(e >= t for e, t in late)                 # never early
    assert plan == R.schedule(df, 0.1, 60, 0.05, seed=7)


def test_measured_delays_replace_the_late_share():
    df = frame(500)
    plan = R.schedule(df, 0.5, 60, 0.0, seed=3, lags=[600.0, 1800.0, 7200.0])
    assert {k for *_, k in plan} == {"late"} and len(plan) == 500           # every record gets a measured delay
    delays = {int((e - df.ts_utc[i].to_pydatetime()).total_seconds()) for e, _, i, _ in plan}
    assert delays == {600, 1800, 7200}


def test_message_format():
    df = frame(1)
    m = json.loads(R.message(df.loc[0], datetime(2024, 1, 5, 0, 0, 3, 456000, tzinfo=timezone.utc)))
    assert m == {"station_id": 0, "location_id": 0, "sensors_id": 10, "parameter": "pm25", "units": "µg/m³",
                 "value": 0.0, "lat": 21.0, "lon": 105.8, "country": "VN", "datetime": "2024-01-05T00:00:00Z",
                 "ingest_ts": "2024-01-05T00:00:03.456Z", "source": "replay"}


def test_replay_paces_by_event_time_and_counts_deliveries():
    df = frame(10)                                       # 10 events, one per minute
    plan = R.schedule(df, 0, 60, 0, seed=1)
    clock, slept = [0.0], []

    def sleep(s):
        slept.append(s)
        clock[0] += s

    prod = FakeProducer(full_once=True)
    st = R.replay(prod, df, plan, speed=60, clock=lambda: clock[0], sleep=sleep)
    assert round(sum(slept), 6) == 9.0                   # 9 minutes of event time at x60 = 9 s
    assert (st["sent"], st["delivered"], st["failed"]) == (10, 10, 0)
    assert [k for k, _ in prod.sent] == [str(i % 3).encode() for i in range(10)]  # key = station


def test_failed_deliveries_are_counted():
    df = frame(12)
    st = R.replay(FakeProducer(fail_every=4), df, R.schedule(df, 0, 60, 0, 1), speed=0)
    assert (st["sent"], st["delivered"], st["failed"]) == (12, 9, 3)
