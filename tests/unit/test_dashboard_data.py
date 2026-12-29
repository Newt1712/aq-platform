"""platform/dashboard/data.py: merge of speed and batch (D1, D2) and degraded mode (D3). No Redis, no S3."""
import importlib.util
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "platform" / "dashboard" / "data.py"
if not SCRIPT.exists():
    pytest.skip("platform/ is not part of this image", allow_module_level=True)
spec = importlib.util.spec_from_file_location("dashboard_data", SCRIPT)
D = importlib.util.module_from_spec(spec)
spec.loader.exec_module(D)

NOW = datetime(2025, 3, 8, 12, tzinfo=timezone.utc)
STATIONS = pd.DataFrame({"station_id": [1, 2, 3], "name": ["A", "B", "C"], "lat": [21.0] * 3, "lon": [105.8] * 3,
                         "country": ["VN", "VN", "TH"]})
BATCH = pd.DataFrame({"station_id": [1, 2], "hour_start": pd.to_datetime(["2025-03-07 10:00", "2025-03-06 12:00"]),
                      "value": [30.0, 50.0], "units": ["µg/m³", "ppm"]})


def speed():
    return pd.DataFrame({"station_id": [1], "hour": [int(datetime(2025, 3, 8, 11, tzinfo=timezone.utc).timestamp())],
                         "value_1h": [40.0], "mean_24h": [35.0], "hours_24h": [24]})


def test_speed_wins_where_present_batch_elsewhere():
    t = D.merge(STATIONS, speed(), BATCH, NOW).set_index("station_id")
    assert (t.loc[1, "source"], t.loc[1, "value_1h"], t.loc[1, "age_h"]) == ("speed", 40.0, 1.0)
    assert (t.loc[2, "source"], t.loc[2, "value_1h"], t.loc[2, "age_h"]) == ("batch", 50.0, 48.0)
    assert 3 not in t.index  # no value anywhere -> not shown


def test_every_value_has_the_unit_of_its_station():
    t = D.merge(STATIONS, speed(), BATCH, NOW).set_index("station_id")
    assert (t.loc[1, "source"], t.loc[1, "units"], t.loc[2, "units"]) == ("speed", "µg/m³", "ppm")
    only_live = speed().assign(station_id=3)  # not in the batch view yet: shown, unit unknown
    assert D.merge(STATIONS, only_live, BATCH, NOW).set_index("station_id").loc[3, "units"] == ""


def test_newer_batch_hour_wins_over_an_old_replayed_speed_hour():
    old = speed().assign(hour=int(datetime(2025, 3, 1, tzinfo=timezone.utc).timestamp()))
    t = D.merge(STATIONS, old, BATCH, NOW).set_index("station_id")
    assert (t.loc[1, "source"], t.loc[1, "value_1h"]) == ("batch", 30.0)


def test_degraded_uses_batch_only():
    t = D.merge(STATIONS, None, BATCH, NOW).set_index("station_id")
    assert set(t.source) == {"batch"} and t.loc[1, "value_1h"] == 30.0 and t["mean_24h"].isna().all()


def test_redis_error_is_degraded_not_an_exception(monkeypatch):
    class Broken:
        def smembers(self, k):
            raise ConnectionError("down")

    monkeypatch.setattr(D, "redis_client", lambda: Broken())
    assert D.try_speed("pm25") == (None, "ConnectionError")


def test_hanoi_alerts_newest_first_and_redis_error_is_degraded(monkeypatch):
    import json

    class R:
        def lrange(self, key, a, b):
            assert key == "aq:alerts"
            return [json.dumps({"start": 1735689600, "hour": 1735696800, "mean_24h": 61.2, "threshold": 50.0})]

    a = D.hanoi_alerts(R())
    assert list(a.columns) == ["episode_start_utc", "raised_at_hour_utc", "mean_24h", "threshold"]
    assert (a.mean_24h[0], str(a.episode_start_utc[0])) == (61.2, "2025-01-01 00:00:00+00:00")

    class Broken:
        def lrange(self, *args):
            raise ConnectionError("down")

    monkeypatch.setattr(D, "redis_client", lambda: Broken())
    assert D.try_alerts() == (None, "ConnectionError")


def test_speed_latest_reads_only_the_parameter():
    class Pipe:
        def __init__(self):
            self.keys = []

        def hgetall(self, k):
            self.keys.append(k)

        def execute(self):
            return [{"hour": "1741431600", "value_1h": "40", "mean_24h": "35", "hours_24h": "24"} for _ in self.keys]

    class R:
        def smembers(self, k):
            return {"1:pm25", "1:pm10"}

        def pipeline(self, transaction=False):
            return Pipe()

    s = D.speed_latest(R(), "pm25")
    assert s.to_dict("records") == [{"station_id": 1, "hour": 1741431600, "value_1h": 40.0, "mean_24h": 35.0,
                                     "hours_24h": 24}]
