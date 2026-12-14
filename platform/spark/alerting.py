"""Hanoi pollution-episode rule (S8), shared by the speed layer (online) and the batch truth (episodes.py).
Plain Python, no Spark: the same code decides both sides, so S8 measures the speed layer, not two rules.

A1 city hour   Hanoi PM2.5 for an hour = mean of the station-hour values of the Hanoi stations that have one
               (stations = batch `stations` view inside HANOI box)
A2 24 h mean   mean of the city hours h-23..h, defined when at least MIN_HOURS of them exist (75 %, as the
               daily rule V5 / DS D3)
A3 threshold   QCVN 05:2023 24-hour PM2.5 limit: 50 µg/m³ until 2025-12-31, 45 from 2026-01-01
               (data/external/thresholds.csv). Applied to a rolling 24 h mean, not the calendar-day mean of
               the regulation: an early-warning reading of it, said so in the report
A4 episode     starts at the first of N consecutive hours whose 24 h mean is above the threshold, ends after N
               consecutive hours at or below it (or without a 24 h mean). An alert is raised once per episode,
               when its N-th hour is processed
A5 online      the speed layer processes hours in order, once, up to the hour before the newest one (the newest
               may still be filling); a value that arrives after its hour was processed does not change a
               decision already taken: that is the speed layer's error, which S8 measures against the batch truth
"""
from datetime import datetime, timezone

HANOI = {"lat": (20.5, 21.4), "lon": (105.2, 106.1)}  # = src/aqp/config.py HANOI_BBOX
MIN_HOURS = 18
N_HOURS = 3
SWITCH = int(datetime(2026, 1, 1, tzinfo=timezone.utc).timestamp())


def threshold(hour: int) -> float:
    """A3 (hour = epoch s of the hour start, UTC; the switch is at 00:00 UTC, 07:00 local: close enough)."""
    return 50.0 if hour < SWITCH else 45.0


def in_hanoi(lat, lon) -> bool:
    return lat is not None and lon is not None and HANOI["lat"][0] <= lat <= HANOI["lat"][1] \
        and HANOI["lon"][0] <= lon <= HANOI["lon"][1]


def city_hours(station_hours: dict[int, dict[int, float]]) -> dict[int, float]:
    """A1: {station: {hour: value}} -> {hour: city mean}."""
    acc: dict[int, list[float]] = {}
    for hours in station_hours.values():
        for h, v in hours.items():
            if v is not None:
                acc.setdefault(h, []).append(v)
    return {h: sum(v) / len(v) for h, v in acc.items()}


def mean_24h(city: dict[int, float], hour: int) -> float | None:
    """A2."""
    vals = [city[h] for h in range(hour - 23 * 3600, hour + 1, 3600) if h in city]
    return sum(vals) / len(vals) if len(vals) >= MIN_HOURS else None


class Episodes:
    """A4 as a state machine; `state` is a plain dict so the speed layer can keep it in Redis."""

    def __init__(self, state: dict | None = None, n: int = N_HOURS):
        self.n = n
        self.state = {"cursor": 0, "on": 0, "above": 0, "below": 0, "start": 0, **(state or {})}

    def step(self, hour: int, mean: float | None) -> dict | None:
        """Process one hour (in order). Returns an alert {start, hour, mean_24h, threshold} or None."""
        s = self.state
        s["cursor"] = hour
        high = mean is not None and mean > threshold(hour)
        if high:
            s["above"], s["below"] = s["above"] + 1, 0
        else:
            s["above"], s["below"] = 0, s["below"] + 1
        if not s["on"] and s["above"] >= self.n:
            s["on"], s["start"] = 1, hour - (self.n - 1) * 3600
            return {"start": s["start"], "hour": hour, "mean_24h": round(mean, 3), "threshold": threshold(hour)}
        if s["on"] and s["below"] >= self.n:
            s["on"] = 0
        return None


def episodes(city: dict[int, float], first: int, last: int, n: int = N_HOURS) -> list[dict]:
    """Batch truth: run A4 over every hour first..last (epoch s, inclusive) of a complete series."""
    m, out = Episodes(n=n), []
    for h in range(first, last + 1, 3600):
        a = m.step(h, mean_24h(city, h))
        if a:
            out.append(a)
    return out


def match(alerts: list[int], truth: list[int], tolerance_h: int = 3) -> dict:
    """Precision/recall of alert episode starts vs true starts (epoch s), each truth matched at most once."""
    free, tp, delays = sorted(truth), 0, []
    for a in sorted(alerts):
        near = [t for t in free if abs(a - t) <= tolerance_h * 3600]
        if near:
            t = min(near, key=lambda t: abs(a - t))
            free.remove(t)
            tp += 1
            delays.append((a - t) / 3600)
    return {"alerts": len(alerts), "true_episodes": len(truth), "true_positive": tp,
            "precision": round(tp / len(alerts), 4) if alerts else None,
            "recall": round(tp / len(truth), 4) if truth else None,
            "start_offset_h": sorted(delays)}
