"""Scenario S8: Hanoi pollution-episode alerts from the speed layer vs the batch truth (R9).

Same rule on both sides (platform/spark/alerting.py); the speed layer sees the data as a stream (paced replay,
late and duplicate records), the truth sees the complete batch hourly view.
  1. own speed instance (container s8-speed-<run>, topic openaq.replay, Redis prefix rs8<run>, no raw sink)
  2. replayer: VN, the window, --speed x, 5 % late (exponential, mean 60 min), 2 % duplicates
  3. wait until consumed; alerts = Redis list <prefix>:alerts
  4. truth = episodes.py on the same window
  5. match episode starts within --tolerance hours: precision, recall; decision lag = hours of data the
     speed layer had seen beyond the alert hour when it raised it
Writes reports/platform/s8_alerts.csv (one row per run) and s8_alerts_<run>.csv (every alert and episode).

Usage: python platform/scenarios/s8_alerts.py [--from 2025-01-01T00:00 --to 2025-02-01T00:00] [--speed 7200]
"""
import argparse
import csv
import importlib.util
import json
import re
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "reports" / "platform" / "s8_alerts.csv"
COMPOSE = ["docker", "compose", "--env-file", ".env.r2", "--profile", "stream"]
spec = importlib.util.spec_from_file_location("alerting", ROOT / "platform" / "spark" / "alerting.py")
A = importlib.util.module_from_spec(spec)
spec.loader.exec_module(A)


def sh(*args, check=True) -> str:
    r = subprocess.run(args, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if check and r.returncode != 0:
        raise SystemExit(f"{' '.join(args[:5])} ... failed: {r.stderr[-800:]}")
    return r.stdout + r.stderr


def batches(box: str, since: str | None = None) -> list[dict]:
    out = sh("docker", "logs", *(["--since", since] if since else []), box, check=False)
    return [json.loads(m) for m in re.findall(r"SPEED_BATCH (\{.*\})", out)]


def wait_for(cond, timeout: float, every: float = 5) -> bool:
    t = time.monotonic()
    while time.monotonic() - t < timeout:
        if cond():
            return True
        time.sleep(every)
    return False


def iso(epoch: int) -> str:
    return datetime.fromtimestamp(epoch, timezone.utc).strftime("%Y-%m-%dT%H:%MZ")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--from", dest="first", default="2025-01-01T00:00")
    p.add_argument("--to", dest="last", default="2025-02-01T00:00")
    p.add_argument("--speed", type=float, default=7200)
    p.add_argument("--late-share", type=float, default=0.05)
    p.add_argument("--dup-share", type=float, default=0.02)
    p.add_argument("--tolerance", type=int, default=3, help="hours")
    a = p.parse_args()
    run = datetime.now().strftime("%Y%m%d%H%M%S")
    box, prefix = f"s8-speed-{run}", f"rs8{run}"
    sh(*COMPOSE, "up", "-d", "--wait", "kafka-init", "redis")
    sh(*COMPOSE, "run", "-d", "--no-deps", "--name", box, "speed", "speed.py", "--topic", "openaq.replay",
       "--prefix", prefix, "--name", f"s8-{run}", "--starting", "latest", "--no-raw")
    if not wait_for(lambda: len(batches(box)) > 0, 300):
        raise SystemExit(f"{box} did not start: {sh('docker', 'logs', '--tail', '20', box, check=False)[-1500:]}")
    m = re.search(r"Hanoi alert stations: (\d+)", sh("docker", "logs", box, check=False))
    stations = int(m.group(1)) if m else 0
    log = ROOT / "reports" / "platform" / f"s8_replayer_{run}.log"
    started = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    with log.open("w", encoding="utf-8") as f:
        subprocess.run([*COMPOSE, "run", "--rm", "--no-deps", "replayer", "--from", a.first, "--to", a.last,
                        "--countries", "VN", "--speed", str(a.speed), "--late-share", str(a.late_share),
                        "--dup-share", str(a.dup_share), "--topic", "openaq.replay"],
                       cwd=ROOT, stdout=f, stderr=subprocess.STDOUT)
    rep = json.loads(re.search(r"REPLAY_STATS (\{.*\})", log.read_text(encoding="utf-8", errors="replace")).group(1))
    ended = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    wait_for(lambda: any(b.get("rows") == 0 for b in batches(box, ended)[1:]), 600, 10)
    alerts = [json.loads(x) for x in sh("docker", "exec", "aq-platform-redis-1", "redis-cli", "lrange",
                                         f"{prefix}:alerts", "0", "-1").splitlines() if x.startswith("{")]
    sh("docker", "rm", "-f", box, check=False)
    out = sh(*COMPOSE, "run", "--rm", "--no-deps", "speed", "episodes.py", "--from", a.first, "--to", a.last,
             check=False)
    truth = json.loads(re.search(r"EPISODES (\{.*\})", out).group(1))
    res = A.match([x["start"] for x in alerts], [e["start"] for e in truth["episodes"]], a.tolerance)
    lags = sorted((x["newest_hour"] - x["hour"]) / 3600 for x in alerts)
    row = {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "run": run,
           "window": f"{a.first}/{a.last}", "speed": a.speed, "late_share": a.late_share, "dup_share": a.dup_share,
           "hanoi_stations": stations, "stations_with_data": truth["stations_with_data"], "sent": rep["sent"],
           "failed": rep["failed"], "true_episodes": res["true_episodes"], "alerts": res["alerts"],
           "true_positive": res["true_positive"], "precision": res["precision"], "recall": res["recall"],
           "tolerance_h": a.tolerance, "start_offset_h": res["start_offset_h"],
           "decision_lag_h_median": lags[len(lags) // 2] if lags else None,
           "decision_lag_h_max": lags[-1] if lags else None, "replay_started": started,
           "replayer_log": log.name}
    new = not OUT.exists()
    with OUT.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(row))
        if new:
            w.writeheader()
        w.writerow(row)
    with (OUT.parent / f"s8_alerts_{run}.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["side", "start_utc", "raised_at_hour_utc", "mean_24h", "threshold", "newest_hour_utc"])
        for e in truth["episodes"]:
            w.writerow(["batch_truth", iso(e["start"]), iso(e["hour"]), e["mean_24h"], e["threshold"], ""])
        for x in alerts:
            w.writerow(["speed_alert", iso(x["start"]), iso(x["hour"]), x["mean_24h"], x["threshold"],
                        iso(x["newest_hour"])])
    print("S8 " + json.dumps(row))


if __name__ == "__main__":
    main()
