"""platform/spark/speed.py: rules K1-K5 on static data and the Redis writer on a fake client.

Runs in the Spark image like test_normalize.py (skipped elsewhere). No Kafka, no Redis.
"""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

pytest.importorskip("pyspark")
from pyspark.sql import SparkSession  # noqa: E402

for p in (Path(__file__).resolve().parents[2] / "platform" / "spark", Path(__file__).resolve().parents[2]):
    if (p / "speed.py").exists():
        sys.path.insert(0, str(p))
import speed as S  # noqa: E402


@pytest.fixture(scope="module")
def spark():
    s = (SparkSession.builder.master("local[2]").appName("test-speed")
         .config("spark.sql.session.timeZone", "UTC").config("spark.sql.shuffle.partitions", "4")
         .config("spark.ui.enabled", "false").getOrCreate())
    yield s
    s.stop()


def msg(dt, value, sensor=10, station=1, ingest="2024-01-05T10:30:00.000Z"):
    return {"station_id": station, "location_id": station, "sensors_id": sensor, "parameter": "pm25",
            "units": "µg/m³", "value": value, "lat": 21.0, "lon": 105.8, "country": "VN", "datetime": dt,
            "ingest_ts": ingest, "source": "replay"}


def kafka_rows(spark, msgs):
    rows = [(json.dumps(m).encode(), 0, i, datetime(2024, 1, 5)) for i, m in enumerate(msgs)]
    return spark.createDataFrame(rows, "value binary, partition int, offset long, timestamp timestamp")


@pytest.fixture
def conventions(spark):
    return spark.createDataFrame([(99, datetime(2024, 6, 12, 17))], "sensors_id long, _start_until timestamp")


def state(spark, msgs, conventions):
    return {(r.station_id, r.sensors_id, str(r.hour_start)): r for r in
            S.hourly_state(S.label(S.parse(kafka_rows(spark, msgs)), conventions), "2 hours").collect()}


def test_label_dedupe_and_valid_values(spark, conventions):
    st = state(spark, [msg("2024-01-05T10:00:00Z", 10.0), msg("2024-01-05T10:00:00Z", 10.0),  # K3 duplicate
                       msg("2024-01-05T10:05:00Z", 20.0, sensor=11),                        # 10:00-11:00
                       msg("2024-01-05T10:10:00Z", -999.0, sensor=11), msg("2024-01-05T10:15:00Z", -2.0, sensor=11),
                       msg("2024-06-12T17:00:00Z", 5.0, sensor=99)], conventions)            # K2 start label
    assert set(st) == {(1, 10, "2024-01-05 09:00:00"), (1, 11, "2024-01-05 10:00:00"), (1, 99, "2024-06-12 17:00:00")}
    r = st[(1, 10, "2024-01-05 09:00:00")]
    assert (r.total, r.n) == (10.0, 1)
    assert (st[(1, 11, "2024-01-05 10:00:00")].n) == 1  # K1: -999 and -2 not averaged


def test_k1_pm25_ceiling_as_views_v9(spark, conventions):
    st = state(spark, [msg("2024-01-05T10:05:00Z", 20.0, sensor=11), msg("2024-01-05T10:10:00Z", 985.0, sensor=11),
                       msg("2024-01-05T10:15:00Z", 3333.0, sensor=11)], conventions)
    assert (st[(1, 11, "2024-01-05 10:00:00")].total, st[(1, 11, "2024-01-05 10:00:00")].n) == (20.0, 1)


def test_station_hour_is_mean_of_sensor_means():
    assert S.station_hours({"10": "30.0,3,0", "11": "40.0,1,0"}) == (10.0 + 40.0) / 2
    assert S.station_hours({}) is None


def test_latest_uses_the_24_hours_ending_with_the_newest():
    h0 = 1_700_000_000 - 1_700_000_000 % 3600
    hours = {h0 + i * 3600: float(i) for i in range(30)}
    out = S.latest(hours)
    assert (out["hour"], out["value_1h"], out["hours_24h"]) == (h0 + 29 * 3600, 29.0, 24)
    assert out["mean_24h"] == sum(range(6, 30)) / 24


class FakeRedis:
    def __init__(self):
        self.h, self.z, self.s, self.l, self.kv = {}, {}, set(), [], {}

    def pipeline(self, transaction=False):
        return FakePipe(self)

    def hset(self, key, field=None, value=None, mapping=None):
        self.h.setdefault(key, {}).update(mapping or {field: value})

    def expire(self, key, s):
        pass

    def zadd(self, key, m):
        self.z.setdefault(key, {}).update(m)

    def zrange(self, key, a, b):
        return [k.encode() for k, _ in sorted(self.z.get(key, {}).items(), key=lambda kv: kv[1])]

    def zremrangebyscore(self, key, lo, hi):
        self.z[key] = {k: v for k, v in self.z.get(key, {}).items() if not lo <= v <= hi}

    def hgetall(self, key):
        return {str(k).encode(): str(v).encode() for k, v in self.h.get(key, {}).items()}

    def sadd(self, key, v):
        self.s.add(v)

    def set(self, key, v, nx=False):
        if nx and key in self.kv:
            return None
        self.kv[key] = v
        return True

    def lpush(self, key, v):
        self.l.insert(0, v)

    def ltrim(self, key, a, b):
        self.l = self.l[a:b + 1]


class FakePipe:
    def __init__(self, r):
        self.r, self.out = r, []

    def __getattr__(self, name):
        def call(*a, **k):
            self.out.append(getattr(self.r, name)(*a, **k))
        return call

    def execute(self):
        out, self.out = self.out, []
        return out


def row(hour, sensor, total, n):
    return {"hour_start": datetime(2024, 1, 5, hour, tzinfo=timezone.utc), "station_id": 1, "parameter": "pm25",
            "sensors_id": sensor, "total": total, "n": n,
            "newest_ingest": datetime(2024, 1, 5, hour, 30, tzinfo=timezone.utc)}


def test_to_redis_is_idempotent_and_updates_latest():
    r = FakeRedis()
    rows = [row(9, 10, 30.0, 3), row(9, 11, 40.0, 1), row(10, 10, 20.0, 1)]
    S.to_redis(r, rows, 0, now_ms=lambda: 1_704_450_000_000)
    first = dict(r.h["aq:latest:1:pm25"])
    S.to_redis(r, rows, 0, now_ms=lambda: 1_704_450_000_000)  # same batch again (restart)
    assert r.h["aq:latest:1:pm25"] == first
    assert (first["value_1h"], first["mean_24h"], first["hours_24h"]) == (20.0, (25.0 + 20.0) / 2, 2)
    assert json.loads(r.l[0])["rows"] == 3 and r.s == {"1:pm25"}


def test_hanoi_alert_raised_once_and_not_again_after_a_restart():
    r = FakeRedis()
    t0 = datetime(2025, 1, 1, tzinfo=timezone.utc)
    rows = []
    for i in range(40):  # 24 h at 30, then 16 h at 200: the 24 h mean crosses 37.5
        h = datetime.fromtimestamp(t0.timestamp() + i * 3600, timezone.utc)
        for st in (1, 2):
            rows.append({"hour_start": h, "station_id": st, "parameter": "pm25", "sensors_id": 10 + st,
                         "total": 30.0 if i < 24 else 200.0, "n": 1, "newest_ingest": h})
    S.to_redis(r, rows, 0, now_ms=lambda: 1)
    first = S.evaluate_alerts(r, "aq", {1, 2}, 1)
    assert len(first) == 1 and first[0]["threshold"] == 37.5
    assert S.evaluate_alerts(r, "aq", {1, 2}, 2) == []           # cursor kept: nothing processed twice
    r.h.pop("aq:alert:state")                                    # even with the state lost ...
    assert S.evaluate_alerts(r, "aq", {1, 2}, 3) == []           # ... the episode is not raised again
    assert json.loads(r.l[0])["start"] == first[0]["start"]
