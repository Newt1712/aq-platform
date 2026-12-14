"""S1 and S14 from the live services' logs (poller and speed layer run continuously).

S14 rate limit   from the poller's POLL_STATS lines: cycles, requests per cycle and per hour, HTTP 429 and other HTTP
                 errors, seconds spent waiting for the limiter, cycle duration. Pass for R14: no 429, <= 50 % of the
                 2,000 requests/hour of the documentation, every cycle completed.
S1 live latency  from the speed layer's SPEED_BATCH lines (batches that carried rows): write time into Redis minus
                 the newest ingest_ts of each group, i.e. the time from the poller handing a measurement to Kafka
                 until the speed view holds it. R1 asks p95 <= 60 s. (Age of the data at the source, ~30 min median,
                 is S6's, not the pipeline's.)
The logs are the container's: cycles since it was (re)created. Stopped intervals (machine off) are visible as gaps.

Writes reports/platform/s14_rate_limit.csv (one row per run of this script) and s1_live_latency.csv.
Usage: python platform/scenarios/s1_s14_live_stats.py
"""
import csv
import json
import re
import statistics
import subprocess
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "reports" / "platform"


def logs(name: str) -> str:
    r = subprocess.run(["docker", "logs", name], cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                       errors="replace")
    return r.stdout + r.stderr


def pct(values: list[float], q: float) -> float:
    s = sorted(values)
    return s[min(len(s) - 1, int(q * len(s)))]


def append(path: Path, row: dict) -> None:
    new = not path.exists()
    with path.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(row))
        if new:
            w.writeheader()
        w.writerow(row)


def main() -> None:
    import argparse
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--poll-log", type=Path, help="read POLL_STATS lines from this file instead of the container log "
                    "(a recreated container loses its log: keep the lines first)")
    a = ap.parse_args()
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    poll_text = a.poll_log.read_text(encoding="utf-8", errors="replace") if a.poll_log else logs("aq-platform-poller-1")
    cycles = [json.loads(x) for x in re.findall(r"POLL_STATS (\{.*\})", poll_text)]
    ok = [c for c in cycles if "error" not in c and not c.get("stopped")]
    per_hour: dict[str, int] = {}
    for c in ok:
        h = c["at"][:13]
        per_hour[h] = per_hour.get(h, 0) + c["requests"]
    times = sorted(datetime.fromisoformat(c["at"]) for c in cycles if "at" in c)
    gaps = [(b - a).total_seconds() / 3600 for a, b in zip(times, times[1:]) if (b - a).total_seconds() > 1200]
    s14 = {"at": now, "gaps_over_20min": len(gaps), "longest_gap_h": round(max(gaps), 1) if gaps else 0,
           "hours_covered": round((times[-1] - times[0]).total_seconds() / 3600 - sum(gaps), 1) if times else 0,
           "cycles": len(cycles), "cycles_ok": len(ok), "cycles_error": sum("error" in c for c in cycles),
           "cycles_stopped": sum(bool(c.get("stopped")) for c in cycles),
           "first_cycle": cycles[0]["at"] if cycles else None, "last_cycle": cycles[-1]["at"] if cycles else None,
           "requests_total": sum(c.get("requests", 0) for c in ok),
           "requests_per_cycle_median": statistics.median(c["requests"] for c in ok) if ok else None,
           "requests_per_hour_max": max(per_hour.values(), default=None),
           "http_429_total": sum(c.get("http_429", 0) for c in ok),
           "http_errors_total": sum(c.get("http_errors", 0) for c in ok),
           "rate_wait_s_total": round(sum(c.get("rate_wait_s", 0) for c in ok), 1),
           "cycle_seconds_median": statistics.median(c["seconds"] for c in ok) if ok else None,
           "cycle_seconds_max": max((c["seconds"] for c in ok), default=None),
           "messages_sent": sum(c.get("new", 0) for c in cycles), "messages_failed": sum(c.get("failed", 0) for c in cycles)}
    s14["pass"] = bool(ok) and s14["http_429_total"] == 0 and (s14["requests_per_hour_max"] or 0) <= 1000 \
        and s14["cycles_error"] == 0
    append(OUT / "s14_rate_limit.csv", s14)
    print("S14 " + json.dumps(s14))

    batches = [json.loads(x) for x in re.findall(r"SPEED_BATCH (\{.*\})", logs("aq-platform-speed-1"))]
    lat = [b for b in batches if b.get("rows") and b.get("p95_lag_ms") is not None]
    p50 = [b["p50_lag_ms"] / 1000 for b in lat]
    p95 = [b["p95_lag_ms"] / 1000 for b in lat]
    s1 = {"at": now, "batches_with_rows": len(lat), "rows": sum(b["rows"] for b in lat),
          "lag_s_p50_of_batch_p50": round(statistics.median(p50), 1) if p50 else None,
          "lag_s_p95_of_batch_p95": round(pct(p95, 0.95), 1) if p95 else None,
          "lag_s_max": round(max(p95), 1) if p95 else None,
          "batches_over_60s": sum(x > 60 for x in p95)}
    s1["pass"] = bool(lat) and (s1["lag_s_p95_of_batch_p95"] or 1e9) <= 60
    append(OUT / "s1_live_latency.csv", s1)
    print("S1 " + json.dumps(s1))


if __name__ == "__main__":
    main()
