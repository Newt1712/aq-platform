"""platform/spark/alerting.py: rules A1-A4 and the S8 matching. Plain Python, no Spark."""
import importlib.util
from datetime import datetime, timezone
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "platform" / "spark" / "alerting.py"
if not SCRIPT.exists():
    pytest.skip("platform/ is not part of this image", allow_module_level=True)
spec = importlib.util.spec_from_file_location("alerting", SCRIPT)
A = importlib.util.module_from_spec(spec)
spec.loader.exec_module(A)

H0 = int(datetime(2025, 1, 1, tzinfo=timezone.utc).timestamp())


def series(values):
    """city hours from H0, one per hour"""
    return {H0 + i * 3600: v for i, v in enumerate(values)}


def test_city_hour_is_mean_of_stations_and_24h_needs_18_hours():
    assert A.city_hours({1: {H0: 10.0}, 2: {H0: 30.0, H0 + 3600: 5.0}}) == {H0: 20.0, H0 + 3600: 5.0}
    city = series([10.0] * 17)
    assert A.mean_24h(city, H0 + 16 * 3600) is None
    city[H0 + 17 * 3600] = 46.0
    assert A.mean_24h(city, H0 + 17 * 3600) == (17 * 10 + 46) / 18


def test_limit_is_who_interim_target_3_and_equal_is_not_above():
    assert A.LIMIT == 37.5
    city = series([A.LIMIT] * 48)
    assert A.episodes(city, H0, H0 + 47 * 3600) == []


def test_one_alert_per_episode_after_n_hours_and_end_after_n_low_hours():
    # 24 h means: 30 x 24 h -> then city hours 200 push the mean above the limit
    city = series([30.0] * 24 + [200.0] * 12 + [0.0] * 40 + [300.0] * 30)
    eps = A.episodes(city, H0, H0 + (len(city) - 1) * 3600)
    assert len(eps) == 2
    first = eps[0]
    assert first["hour"] - first["start"] == 2 * 3600            # raised on the 3rd hour above
    assert A.mean_24h(city, first["start"]) > A.LIMIT >= A.mean_24h(city, first["start"] - 3600)
    assert first["threshold"] == A.LIMIT


def test_state_survives_a_restart():
    city = series([30.0] * 24 + [200.0] * 12)
    hours = sorted(city)
    m = A.Episodes()
    raised = [a for h in hours[:26] if (a := m.step(h, A.mean_24h(city, h)))]
    m2 = A.Episodes(dict(m.state))                                # restart from the saved state
    raised += [a for h in hours[26:] if (a := m2.step(h, A.mean_24h(city, h)))]
    assert len(raised) == 1 and raised == A.episodes(city, hours[0], hours[-1])


def test_hanoi_box():
    assert A.in_hanoi(21.02, 105.84) and not A.in_hanoi(13.75, 100.5) and not A.in_hanoi(None, 105.8)


def test_match_precision_recall():
    h = 3600
    r = A.match([H0, H0 + 10 * h, H0 + 50 * h], [H0 + 2 * h, H0 + 30 * h], tolerance_h=3)
    assert (r["true_positive"], r["precision"], r["recall"], r["start_offset_h"]) == (1, 0.3333, 0.5, [-2.0])
