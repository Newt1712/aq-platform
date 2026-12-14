"""Scenario S4 (new): lose a whole worker while a Spark job runs on the cluster profile (R5).

  1. normalize.py --months M on the 2-worker cluster (compose profile `cluster`, AQP_CLUSTER=1), output to a test
     path of the curated bucket (never the real partitions)
  2. when a read stage is --kill-at (default 30 %) done: docker kill worker1 (the machine disappears: its executor,
     its running tasks, nothing is shut down cleanly)
  3. the job must finish on worker2: tasks of the lost executor run again. Pass: it ends with NORMALIZE_STATS and
     every partition checksum equals the reference run (single machine, full N1)
  4. worker1 is started again at the end
Records how long it took (the same job without a loss is --baseline-seconds), the executors lost and the tasks
that had to run again. On the real cluster the same script becomes "lose a VM": only the kill command changes.

Appends one row to reports/platform/s4_lose_worker.csv.
Usage: python platform/scenarios/s4_lose_worker.py [--month 2025-03] [--kill-at 0.3] [--baseline-seconds 730]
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
OUT = ROOT / "reports" / "platform" / "s4_lose_worker.csv"
REF = ROOT / "data" / "interim" / "r2_spike" / "r2_n1_normalize4_station.log"
COMPOSE = ["docker", "compose", "--env-file", ".env.r2", "--profile", "cluster"]
PROGRESS = """
import json, urllib.request
base = "http://localhost:4040/api/v1/applications"
try:
    app = json.load(urllib.request.urlopen(base, timeout=5))[0]["id"]
    stages = json.load(urllib.request.urlopen(f"{base}/{app}/stages?status=active", timeout=5))
    print(json.dumps([[s["numTasks"], s["numCompleteTasks"]] for s in stages]))
except Exception:
    print("[]")
"""


def sh(*args, check=True, inp=None) -> str:
    r = subprocess.run(args, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace", input=inp)
    if check and r.returncode != 0:
        raise SystemExit(f"{' '.join(args[:5])} ... failed: {r.stderr[-600:]}")
    return r.stdout + r.stderr


def json_after(marker: str, text: str) -> dict:
    i = text.rindex(marker) + len(marker)
    return json.JSONDecoder().raw_decode(re.sub(r"\s*\r?\n\s*", " ", text[i:]).strip())[0]


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--month", default="2025-03")
    p.add_argument("--kill-at", type=float, default=0.3)
    p.add_argument("--baseline-seconds", type=float, default=730)
    a = p.parse_args()
    run = datetime.now().strftime("%Y%m%d%H%M%S")
    job, victim = f"s4-job-{run}", "aq-platform-spark-worker1-1"
    sh(*COMPOSE, "up", "-d", "--no-deps", "spark-master", "spark-worker1", "spark-worker2")
    time.sleep(10)
    log = ROOT / "reports" / "platform" / f"s4_job_{run}.log"
    t0 = time.monotonic()
    proc = subprocess.Popen([*COMPOSE, "run", "--rm", "--no-deps", "--name", job, "spark-job", "--master",
                             "spark://spark-master:7077", "--driver-memory", "1g", "--executor-memory", "1500m",
                             "--conf", "spark.executor.cores=2", "normalize.py", "--months", a.month,
                             "--curated", "s3a://aqp-curated/cluster-test/", "--verify"],
                            cwd=ROOT, stdout=log.open("w", encoding="utf-8"), stderr=subprocess.STDOUT)
    killed_at, progress = None, None
    while proc.poll() is None and killed_at is None and time.monotonic() - t0 < 1800:
        time.sleep(10)
        try:
            stages = json.loads(sh("docker", "exec", "-i", job, "python3", "-", check=False, inp=PROGRESS).strip()
                                .splitlines()[-1])
        except (ValueError, IndexError):
            continue
        big = [s for s in stages if s[0] >= 100 and s[1] >= a.kill_at * s[0]]
        if big:
            progress = big[0]
            sh("docker", "kill", victim)
            killed_at = round(time.monotonic() - t0)
    proc.wait()
    seconds = round(time.monotonic() - t0)
    text = log.read_text(encoding="utf-8", errors="replace")
    sh(*COMPOSE, "up", "-d", "--no-deps", "spark-worker1", check=False)
    got = json_after("NORMALIZE_STATS ", text)["partitions"] if "NORMALIZE_STATS " in text else {}
    ref = json_after("NORMALIZE_STATS ", REF.read_text(encoding="utf-8", errors="replace"))["partitions"]
    want = {k: v for k, v in ref.items() if k.endswith(f"/{a.month}")}
    row = {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "run": run, "month": a.month,
           "killed_after_s": killed_at, "stage_tasks_at_kill": json.dumps(progress), "job_seconds": seconds,
           "baseline_seconds": a.baseline_seconds,
           "executors_lost": len(set(re.findall(r"Executor (?:app-\S+/)?(\d+) removed|Lost executor (\d+)", text))),
           "tasks_lost": text.count("WARN TaskSetManager: Lost task"),
           "job_finished": "NORMALIZE_STATS " in text, "partitions": len(want), "identical": sorted(want) == sorted(got)
           and all(got[k] == want[k] for k in want),
           "pass": bool(want) and killed_at is not None and want == got, "job_log": log.name}
    new = not OUT.exists()
    with OUT.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(row))
        if new:
            w.writeheader()
        w.writerow(row)
    print("S4 " + json.dumps(row))


if __name__ == "__main__":
    main()
