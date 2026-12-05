"""Scenario S5: crash the speed layer and restart it while the replayer is writing (R13: same result).

Each run gets its own speed instance (container s5-speed-<run>): topic openaq.replay, Redis prefix rp<run>,
checkpoints /checkpoints/replay-<run>, raw sink s3://landing/stream/replay-<run>/. The live speed layer is
not touched: replayed 2025 event times next to live 2026 ones would all be behind its watermark (found in the
first S5 run, 2026-12-05).

  1. start the run's speed instance (startingOffsets latest), wait for its first micro-batch
  2. replayer: one N1 week, 2 % duplicates (P3), to openaq.replay
  3. after --kill-after s: docker kill the speed instance (a crash), wait --down s, docker start it
  4. replayer ends; wait until the instance has consumed everything (a micro-batch with 0 rows)
  5. check_speed.py on that week: every speed station-hour equals the batch hourly view (nothing counted
     twice, nothing lost, duplicates removed) and the raw sink holds each Kafka position once
Appends one row to reports/platform/s5_restart.csv and prints it. The run's container is removed at the end.

Usage: python platform/scenarios/s5_restart.py [--from 2025-04-05T00:00 --to 2025-04-12T00:00]
       [--kill-after 30] [--down 20]
"""
import argparse
import csv
import json
import re
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "reports" / "platform" / "s5_restart.csv"
COMPOSE = ["docker", "compose", "--env-file", ".env.r2", "--profile", "stream"]


def sh(*args, check=True) -> str:
    r = subprocess.run(args, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if check and r.returncode != 0:
        raise SystemExit(f"{' '.join(args[:5])} ... failed: {r.stderr[-800:]}")
    return r.stdout + r.stderr


def batches(container: str, since: str | None = None) -> list[dict]:
    out = sh("docker", "logs", *(["--since", since] if since else []), container, check=False)
    return [json.loads(m) for m in re.findall(r"SPEED_BATCH (\{.*\})", out)]


def wait_for(cond, timeout: float, every: float = 5) -> float | None:
    t = time.monotonic()
    while time.monotonic() - t < timeout:
        if cond():
            return round(time.monotonic() - t, 1)
        time.sleep(every)
    return None


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--from", dest="first", default="2025-04-05T00:00")
    p.add_argument("--to", dest="last", default="2025-04-12T00:00")
    p.add_argument("--kill-after", type=float, default=30)
    p.add_argument("--down", type=float, default=20)
    a = p.parse_args()
    run = datetime.now().strftime("%Y%m%d%H%M%S")
    box, name, prefix = f"s5-speed-{run}", f"replay-{run}", f"rp{run}"
    sh(*COMPOSE, "up", "-d", "--wait", "kafka-init", "redis")  # creates openaq.replay if missing
    sh(*COMPOSE, "run", "-d", "--no-deps", "--name", box, "speed", "speed.py", "--topic", "openaq.replay",
       "--prefix", prefix, "--name", name, "--starting", "latest")
    ready = wait_for(lambda: len(batches(box)) > 0, 300)
    if ready is None:
        raise SystemExit(f"{box} did not start: {sh('docker', 'logs', '--tail', '20', box, check=False)[-1500:]}")
    log = ROOT / "reports" / "platform" / f"s5_replayer_{run}.log"
    rep = subprocess.Popen([*COMPOSE, "run", "--rm", "--no-deps", "replayer", "--from", a.first, "--to", a.last,
                            "--dup-share", "0.02", "--topic", "openaq.replay"],
                           cwd=ROOT, stdout=log.open("w", encoding="utf-8"), stderr=subprocess.STDOUT)
    time.sleep(a.kill_after)
    sh("docker", "kill", box)
    time.sleep(a.down)
    restarted = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    sh("docker", "start", box)
    rep.wait()
    m = re.search(r"REPLAY_STATS (\{.*\})", log.read_text(encoding="utf-8", errors="replace"))
    stats = json.loads(m.group(1)) if m else {}
    caught_up = wait_for(lambda: any(b.get("rows") == 0 for b in batches(box, restarted)[1:]), 900, 10)
    after = batches(box, restarted)
    # the raw path needs the bucket name, known only inside the container ($LANDING_BUCKET)
    out = sh(*COMPOSE, "run", "--rm", "--no-deps", "--entrypoint", "/bin/sh", "speed", "-c",
             f'/opt/spark/bin/spark-submit --master "local[8]" --driver-memory 2g check_speed.py --from {a.first} '
             f'--to {a.last} --prefix {prefix} --raw "s3a://$LANDING_BUCKET/stream/{name}/"', check=False)
    m = re.search(r"CHECK_SPEED (\{.*\})", out)
    chk = json.loads(m.group(1)) if m else {}
    sh("docker", "rm", "-f", box, check=False)
    row = {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "run": run,
           "window": f"{a.first}/{a.last}", "kill_after_s": a.kill_after, "down_s": a.down,
           "sent": stats.get("sent"), "dup_sent": stats.get("dup"), "failed": stats.get("failed"),
           "batches_after_restart": len(after), "first_batch_rows_after_restart": after[0]["rows"] if after else None,
           "caught_up_after_s": caught_up, "speed_hours": chk.get("speed_hours"), "equal_to_batch": chk.get("equal"),
           "different": chk.get("different"), "only_speed": chk.get("only_speed"),
           "max_abs_diff": chk.get("max_abs_diff"), "raw_rows": chk.get("raw_rows"),
           "raw_positions": chk.get("raw_positions"),
           "pass": bool(chk) and (chk.get("speed_hours") or 0) > 0 and chk.get("different") == 0
           and chk.get("only_speed") == 0 and chk.get("raw_rows") == chk.get("raw_positions") == stats.get("sent"),
           "replayer_log": log.name, "note": ""}
    new = not OUT.exists()
    with OUT.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(row))
        if new:
            w.writeheader()
        w.writerow(row)
    print("S5 " + json.dumps(row))


if __name__ == "__main__":
    main()
