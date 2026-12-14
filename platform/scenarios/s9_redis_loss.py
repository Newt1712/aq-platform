"""Scenario S9: lose the serving store (Redis) while data is flowing (R10: degraded, not broken).

  1. own speed instance (container s9-speed-<run>, topic openaq.replay, Redis prefix rs9<run>, raw sink of
     its own); replayer: VN, the window, paced (--speed), so data is still arriving when Redis goes away
  2. after --stop-after s: docker stop redis
  3. while it is down: the dashboard renders (streamlit.testing, inside the dashboard container) -> must show
     the degraded warning, values from batch, no exception; the speed instance must still be running (K6)
  4. after --down s: docker start redis; RTO = seconds until (a) the speed instance writes a batch again,
     (b) the dashboard renders without the warning
  5. after the replay: check_speed.py on the window: speed hours = batch (nothing lost while Redis was down)
Appends one row to reports/platform/s9_redis_loss.csv.

Usage: python platform/scenarios/s9_redis_loss.py [--from 2025-02-01T00:00 --to 2025-02-04T00:00]
       [--speed 1800] [--stop-after 40] [--down 60]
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
OUT = ROOT / "reports" / "platform" / "s9_redis_loss.csv"
COMPOSE = ["docker", "compose", "--env-file", ".env.r2", "--profile", "stream"]
REDIS, DASH = "aq-platform-redis-1", "aq-platform-dashboard-1"
RENDER = """
from streamlit.testing.v1 import AppTest
import json, time
t = time.time()
at = AppTest.from_file("app.py", default_timeout=600).run()
m = {x.label: x.value for x in at.metric}
print("RENDER " + json.dumps({"seconds": round(time.time() - t, 1), "exceptions": len(at.exception),
      "degraded": any("Degraded" in w.value for w in at.warning), "speed": m.get("From speed view"),
      "batch": m.get("From batch view")}))
"""


def sh(*args, check=True, inp=None) -> str:
    r = subprocess.run(args, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace", input=inp)
    if check and r.returncode != 0:
        raise SystemExit(f"{' '.join(args[:5])} ... failed: {r.stderr[-800:]}")
    return r.stdout + r.stderr


def render() -> dict:
    out = sh("docker", "exec", "-i", "-w", "/app", DASH, "python", "-", check=False, inp=RENDER)
    m = re.search(r"RENDER (\{.*\})", out)
    return json.loads(m.group(1)) if m else {"error": out[-300:]}


def written_batches(box: str, since: str) -> list[dict]:
    out = sh("docker", "logs", "--since", since, box, check=False)
    return [b for b in (json.loads(x) for x in re.findall(r"SPEED_BATCH (\{.*\})", out)) if b.get("rows")]


def running(name: str) -> bool:
    return sh("docker", "inspect", "-f", "{{.State.Running}}", name, check=False).strip() == "true"


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--from", dest="first", default="2025-02-01T00:00")
    p.add_argument("--to", dest="last", default="2025-02-04T00:00")
    p.add_argument("--speed", type=float, default=1800)
    p.add_argument("--stop-after", type=float, default=40)
    p.add_argument("--down", type=float, default=60)
    a = p.parse_args()
    run = datetime.now().strftime("%Y%m%d%H%M%S")
    box, prefix, name = f"s9-speed-{run}", f"rs9{run}", f"s9-{run}"
    sh(*COMPOSE, "up", "-d", "--wait", "kafka-init", "redis")
    if not running(DASH):
        raise SystemExit("start the dashboard first: docker compose --env-file .env.r2 --profile dashboard up -d --no-deps dashboard")
    sh(*COMPOSE, "run", "-d", "--no-deps", "--name", box, "speed", "speed.py", "--topic", "openaq.replay",
       "--prefix", prefix, "--name", name, "--starting", "latest")
    t = time.monotonic()
    while "SPEED_BATCH" not in sh("docker", "logs", box, check=False):
        if time.monotonic() - t > 300:
            raise SystemExit(f"{box} did not start")
        time.sleep(5)
    log = ROOT / "reports" / "platform" / f"s9_replayer_{run}.log"
    rep = subprocess.Popen([*COMPOSE, "run", "--rm", "--no-deps", "replayer", "--from", a.first, "--to", a.last,
                            "--countries", "VN", "--speed", str(a.speed), "--topic", "openaq.replay"],
                           cwd=ROOT, stdout=log.open("w", encoding="utf-8"), stderr=subprocess.STDOUT)
    time.sleep(a.stop_after)
    sh("docker", "stop", REDIS)
    stopped = time.monotonic()
    during = render()
    time.sleep(max(0, a.down - (time.monotonic() - stopped)))
    speed_alive = running(box)
    down_lines = sh("docker", "logs", box, check=False).count("SPEED_REDIS_DOWN")
    back_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    sh("docker", "start", REDIS)
    back = time.monotonic()
    speed_rto = None
    while time.monotonic() - back < 300:
        if written_batches(box, back_iso):
            speed_rto = round(time.monotonic() - back, 1)
            break
        time.sleep(2)
    after = render()
    dash_rto = round(time.monotonic() - back, 1) if after.get("degraded") is False else None
    rep.wait()
    stats = json.loads(re.search(r"REPLAY_STATS (\{.*\})", log.read_text(encoding="utf-8", errors="replace")).group(1))
    time.sleep(30)  # the last paced batches
    out = sh(*COMPOSE, "run", "--rm", "--no-deps", "--entrypoint", "/bin/sh", "speed", "-c",
             f'/opt/spark/bin/spark-submit --master "local[8]" --driver-memory 2g check_speed.py --from {a.first} '
             f'--to {a.last} --prefix {prefix} --raw "s3a://$LANDING_BUCKET/stream/{name}/"', check=False)
    m = re.search(r"CHECK_SPEED (\{.*\})", out)
    chk = json.loads(m.group(1)) if m else {}
    sh("docker", "rm", "-f", box, check=False)
    row = {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "run": run,
           "window": f"{a.first}/{a.last}", "speed": a.speed, "redis_down_s": a.down, "sent": stats.get("sent"),
           "failed": stats.get("failed"), "dashboard_during_degraded": during.get("degraded"),
           "dashboard_during_exceptions": during.get("exceptions"), "dashboard_during_batch_rows": during.get("batch"),
           "dashboard_during_render_s": during.get("seconds"), "speed_alive_while_down": speed_alive,
           "speed_redis_down_log_lines": down_lines, "speed_rto_s": speed_rto,
           "dashboard_after_degraded": after.get("degraded"), "dashboard_rto_s": dash_rto,
           "speed_hours": chk.get("speed_hours"), "equal_to_batch": chk.get("equal"),
           "different": chk.get("different"), "only_speed": chk.get("only_speed"),
           "pass": during.get("degraded") is True and during.get("exceptions") == 0 and speed_alive
           and speed_rto is not None and after.get("degraded") is False and (chk.get("speed_hours") or 0) > 0
           and chk.get("different") == 0 and chk.get("only_speed") == 0,
           "replayer_log": log.name}
    new = not OUT.exists()
    with OUT.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(row))
        if new:
            w.writeheader()
        w.writerow(row)
    print("S9 " + json.dumps(row))


if __name__ == "__main__":
    main()
