"""Scenario S7: speed view vs batch view on the same data, paced as a stream (R8), plus processing latency.

For each --late setting (share:mean minutes; "0:0" = no late records):
  1. own speed instance (container s7-speed-<run>-<i>, topic openaq.replay, Redis prefix rs7<run>i<i>)
  2. replayer: all N1 countries, the window, --speed x, 2 % duplicates and the late setting
  3. wait until consumed; check_speed.py: station-hours equal / different, causes (fewer records in speed
     = dropped as later than the watermark), hours only in batch, mean |diff| in %
  4. latency per micro-batch (write time - newest ingest_ts of each group): median of the batches' p50/p95
The batch view is the corrected answer (Lambda): what the speed view got wrong is what batch fixes later.
Appends one row per setting to reports/platform/s7_speed_vs_batch.csv.

Usage: python platform/scenarios/s7_speed_vs_batch.py [--from 2025-02-10T00:00 --to 2025-02-12T00:00]
       [--speed 600] [--late 0:0,0.1:120]
"""
import argparse
import csv
import json
import re
import statistics
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "reports" / "platform" / "s7_speed_vs_batch.csv"
COMPOSE = ["docker", "compose", "--env-file", ".env.r2", "--profile", "stream"]


def sh(*args, check=True) -> str:
    r = subprocess.run(args, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if check and r.returncode != 0:
        raise SystemExit(f"{' '.join(args[:5])} ... failed: {r.stderr[-800:]}")
    return r.stdout + r.stderr


def batches(box: str, since: str | None = None) -> list[dict]:
    out = sh("docker", "logs", *(["--since", since] if since else []), box, check=False)
    return [json.loads(m) for m in re.findall(r"SPEED_BATCH (\{.*\})", out)]


def one(a, run: str, i: int, late_share: float, late_mean: float) -> dict:
    box, prefix, name = f"s7-speed-{run}-{i}", f"rs7{run}i{i}", f"s7-{run}-{i}"
    sh(*COMPOSE, "run", "-d", "--no-deps", "--name", box, "speed", "speed.py", "--topic", "openaq.replay",
       "--prefix", prefix, "--name", name, "--starting", "latest", "--watermark", a.watermark)
    t = time.monotonic()
    while not batches(box):
        if time.monotonic() - t > 300:
            raise SystemExit(f"{box} did not start")
        time.sleep(5)
    log = ROOT / "reports" / "platform" / f"s7_replayer_{run}_{i}.log"
    with log.open("w", encoding="utf-8") as f:
        subprocess.run([*COMPOSE, "run", "--rm", "--no-deps", "replayer", "--from", a.first, "--to", a.last,
                        "--speed", str(a.speed), "--late-share", str(late_share), "--late-mean-min", str(late_mean or 60),
                        "--dup-share", "0.02", "--topic", "openaq.replay"], cwd=ROOT, stdout=f, stderr=subprocess.STDOUT)
    rep = json.loads(re.search(r"REPLAY_STATS (\{.*\})", log.read_text(encoding="utf-8", errors="replace")).group(1))
    ended = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    t = time.monotonic()
    while not any(b.get("rows") == 0 for b in batches(box, ended)[1:]) and time.monotonic() - t < 600:
        time.sleep(10)
    bs = [b for b in batches(box) if b.get("rows")]
    sh("docker", "rm", "-f", box, check=False)
    out = sh(*COMPOSE, "run", "--rm", "--no-deps", "--entrypoint", "/bin/sh", "speed", "-c",
             f'/opt/spark/bin/spark-submit --master "local[8]" --driver-memory 2g check_speed.py --from {a.first} '
             f'--to {a.last} --prefix {prefix} --raw "s3a://$LANDING_BUCKET/stream/{name}/"', check=False)
    m = re.search(r"CHECK_SPEED (\{.*\})", out)
    chk = json.loads(m.group(1)) if m else {"error": out[-500:]}
    p50 = [b["p50_lag_ms"] for b in bs if b.get("p50_lag_ms") is not None]
    p95 = [b["p95_lag_ms"] for b in bs if b.get("p95_lag_ms") is not None]
    hours = chk.get("speed_hours") or 0
    return {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "run": run,
            "window": f"{a.first}/{a.last}", "speed": a.speed, "watermark": a.watermark,
            "late_share": late_share, "late_mean_min": late_mean, "dup_share": 0.02, "sent": rep["sent"],
            "late_sent": rep["late"], "dup_sent": rep["dup"], "failed": rep["failed"], "speed_hours": hours,
            "equal": chk.get("equal"), "equal_pct": round(100 * chk.get("equal", 0) / hours, 3) if hours else None,
            "different": chk.get("different"), "different_fewer_records": chk.get("different_fewer_records"),
            "different_same_records": chk.get("different_same_records"),
            "different_more_records": chk.get("different_more_records"), "only_batch_hours": chk.get("only_batch_hours"),
            "only_speed": chk.get("only_speed"), "mean_abs_pct_diff": chk.get("mean_abs_pct_diff"),
            "batches": len(bs), "lag_p50_ms_median": statistics.median(p50) if p50 else None,
            "lag_p95_ms_median": statistics.median(p95) if p95 else None, "lag_p95_ms_max": max(p95) if p95 else None,
            "replayer_log": log.name, "note": ""}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--from", dest="first", default="2025-02-10T00:00")
    p.add_argument("--to", dest="last", default="2025-02-12T00:00")
    p.add_argument("--speed", type=float, default=600)
    p.add_argument("--watermark", default="2 hours")
    p.add_argument("--late", default="0:0,0.1:120", help="share:mean_minutes,...")
    a = p.parse_args()
    run = datetime.now().strftime("%Y%m%d%H%M%S")
    sh(*COMPOSE, "up", "-d", "--wait", "kafka-init", "redis")
    for i, s in enumerate(a.late.split(",")):
        share, mean = (float(x) for x in s.split(":"))
        row = one(a, run, i, share, mean)
        new = not OUT.exists()
        with OUT.open("a", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(row))
            if new:
                w.writeheader()
            w.writerow(row)
        print("S7 " + json.dumps(row), flush=True)


if __name__ == "__main__":
    main()
