"""S6 (b): what a watermark costs, with the delays the live poller really had (s6_lag_distribution.py).

For each watermark (default 30 min, 2 h, 6 h): own speed instance, the replayer sends the same window with EVERY
record delayed by a delay drawn from reports/platform/s6_lag_sample.csv (measured), 2 % duplicates; then check_speed
against the batch view: station-hours wrong, hours missing, records lost. The result is the curve
"watermark -> records dropped / hours wrong" on real delays.

Writes reports/platform/s6_watermark_sweep.csv (one row per watermark).
Usage: python platform/scenarios/s6_watermark_sweep.py [--from 2025-02-10T00:00 --to 2025-02-11T00:00]
       [--speed 120] [--trigger "1 second"] [--watermarks "30 minutes,2 hours,6 hours"]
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
OUT = ROOT / "reports" / "platform" / "s6_watermark_sweep.csv"
SAMPLE = ROOT / "reports" / "platform" / "s6_lag_sample.csv"
COMPOSE = ["docker", "compose", "--env-file", ".env.r2", "--profile", "stream"]


def sh(*args, check=True) -> str:
    r = subprocess.run(args, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if check and r.returncode != 0:
        raise SystemExit(f"{' '.join(args[:5])} ... failed: {r.stderr[-800:]}")
    return r.stdout + r.stderr


def batches(box: str, since: str | None = None) -> list[dict]:
    out = sh("docker", "logs", *(["--since", since] if since else []), box, check=False)
    return [json.loads(m) for m in re.findall(r"SPEED_BATCH (\{.*\})", out)]


def one(a, run: str, i: int, watermark: str) -> dict:
    box, prefix, name = f"s6-speed-{run}-{i}", f"rs6{run}i{i}", f"s6-{run}-{i}"
    sh(*COMPOSE, "run", "-d", "--no-deps", "--name", box, "speed", "speed.py", "--topic", "openaq.replay",
       "--prefix", prefix, "--name", name, "--starting", "latest", "--watermark", watermark,
       "--trigger", a.trigger)
    t = time.monotonic()
    while not batches(box):
        if time.monotonic() - t > 300:
            raise SystemExit(f"{box} did not start")
        time.sleep(5)
    log = ROOT / "reports" / "platform" / f"s6_replayer_{run}_{i}.log"
    with log.open("w", encoding="utf-8") as f:
        subprocess.run([*COMPOSE, "run", "--rm", "--no-deps", "-v", f"{SAMPLE.parent}:/lag:ro", "replayer",
                        "--from", a.first, "--to", a.last, "--speed", str(a.speed), "--dup-share", "0.02",
                        "--late-from-csv", "/lag/s6_lag_sample.csv", "--topic", "openaq.replay"],
                       cwd=ROOT, stdout=f, stderr=subprocess.STDOUT)
    rep = json.loads(re.search(r"REPLAY_STATS (\{.*\})", log.read_text(encoding="utf-8", errors="replace")).group(1))
    ended = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    t = time.monotonic()
    while not any(b.get("rows") == 0 for b in batches(box, ended)[1:]) and time.monotonic() - t < 900:
        time.sleep(10)
    bs = [b for b in batches(box) if b.get("rows")]
    sh("docker", "rm", "-f", box, check=False)
    out = sh(*COMPOSE, "run", "--rm", "--no-deps", "--entrypoint", "/bin/sh", "speed", "-c",
             f'/opt/spark/bin/spark-submit --master "local[8]" --driver-memory 2g check_speed.py --from {a.first} '
             f'--to {a.last} --prefix {prefix} --raw "s3a://$LANDING_BUCKET/stream/{name}/"', check=False)
    m = re.search(r"CHECK_SPEED (\{.*\})", out)
    chk = json.loads(m.group(1)) if m else {}
    hours = (chk.get("speed_hours") or 0) + (chk.get("only_batch_hours") or 0)
    wrong = (chk.get("different") or 0) + (chk.get("only_batch_hours") or 0)
    rb, rs = chk.get("records_batch") or 0, chk.get("records_speed") or 0
    p95 = [b["p95_lag_ms"] for b in bs if b.get("p95_lag_ms") is not None]
    return {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "run": run, "watermark": watermark,
            "window": f"{a.first}/{a.last}", "speed": a.speed, "trigger": a.trigger, "delays": f"measured ({SAMPLE.name})",
            "sent": rep["sent"], "failed": rep["failed"], "batch_hours": hours, "hours_wrong": wrong,
            "hours_wrong_pct": round(100 * wrong / hours, 3) if hours else None,
            "hours_missing": chk.get("only_batch_hours"), "hours_fewer_records": chk.get("different_fewer_records"),
            "records_batch": rb, "records_speed": rs,
            "records_lost_pct": round(100 * (rb - rs) / rb, 3) if rb else None,
            "lag_p95_ms_median": statistics.median(p95) if p95 else None, "replayer_log": log.name, "note": ""}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--from", dest="first", default="2025-02-10T00:00")
    p.add_argument("--to", dest="last", default="2025-02-11T00:00")
    # a micro-batch must cover little event time next to the watermark: the watermark moves once per batch, so
    # records late within one batch are never seen as late (first run, x600 and 5 s: 50 min per batch, 0.5 % lost
    # at a 30 min watermark where the delays say far more). x120 and 1 s: about 2 min per batch.
    p.add_argument("--speed", type=float, default=120)
    p.add_argument("--trigger", default="1 second")
    p.add_argument("--watermarks", default="30 minutes,2 hours,6 hours")
    a = p.parse_args()
    run = datetime.now().strftime("%Y%m%d%H%M%S")
    sh(*COMPOSE, "up", "-d", "--wait", "kafka-init", "redis")
    for i, w in enumerate(a.watermarks.split(",")):
        row = one(a, run, i, w.strip())
        new = not OUT.exists()
        with OUT.open("a", newline="", encoding="utf-8") as f:
            wr = csv.DictWriter(f, fieldnames=list(row))
            if new:
                wr.writeheader()
            wr.writerow(row)
        print("S6 " + json.dumps(row), flush=True)


if __name__ == "__main__":
    main()
