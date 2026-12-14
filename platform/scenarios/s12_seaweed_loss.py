"""Scenario S12 (new): lose a storage node (SeaweedFS volume server) while Spark reads and ingest writes.

Storage-layer fault tolerance, the counterpart of S3 (broker) and S4 (worker). Needs the local store of the `batch`
profile (master + 4 volume servers, replication 002 = 3 copies, the Cambodia landing files already ingested).

  1. record the replica count of every volume (/dir/status of the master): all must have 3 live copies
  2. normalize.py on Cambodia (landing -> curated test prefix of the local store); when a read stage is --kill-at
     (default 20 %) done: docker kill one volume server (no clean shutdown)
  3. the job must finish and every Cambodia partition checksum must equal the full-N1 run on R2 (partitions of
     other countries, e.g. the Laos files written in step 4 on a rerun, are not compared)
  4. while the server is still down: ingest a small slice of Laos files (writes must not fail)
  5. sample the replica count every 5 s from the kill until every volume has 3 live copies again (the master's
     maintenance script runs volume.fix.replication every 5 minutes; timeout --heal-timeout)
  6. normalize again, server still down: the data must still read back identically from the surviving servers
  7. the killed server is started again at the end

Run on the machine that hosts the store, from the repository root (Python 3.8+, docker compose).
Appends one row to reports/platform/s12_seaweed_loss.csv and writes the sampled replica counts to
reports/platform/s12_replicas_<run>.csv.
Usage: python3 platform/scenarios/s12_seaweed_loss.py [--kill-at 0.2] [--victim 2] [--baseline-seconds 82]
"""
import argparse
import csv
import json
import re
import subprocess
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "reports" / "platform" / "s12_seaweed_loss.csv"
REF = ROOT / "reports" / "platform" / "batch_runs" / "r2_n1_normalize4_station.log"
COMPOSE = ["docker", "compose", "--profile", "batch"]
COPIES = 3
PROGRESS = """
import json, urllib.request
base = "http://localhost:4040/api/v1/applications"
try:
    app = json.load(urllib.request.urlopen(base, timeout=5))[0]["id"]
    stages = json.load(urllib.request.urlopen(base + "/" + app + "/stages?status=active", timeout=5))
    print(json.dumps([[s["numTasks"], s["numCompleteTasks"]] for s in stages]))
except Exception:
    print("[]")
"""


def sh(*args, check=True, inp=None) -> str:
    r = subprocess.run(args, cwd=str(ROOT), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True,
                       input=inp)
    out = r.stdout or ""
    if check and r.returncode != 0:
        raise SystemExit(" ".join(args[:5]) + " ... failed: " + out[-600:])
    return out


def json_after(marker: str, text: str) -> dict:
    i = text.rindex(marker) + len(marker)
    return json.JSONDecoder().raw_decode(re.sub(r"\s*\r?\n\s*", " ", text[i:]).strip())[0]


def ids(text: str) -> list:
    """'1-7 9' -> [1, 2, 3, 4, 5, 6, 7, 9]"""
    out = []
    for part in text.split():
        lo, _, hi = part.partition("-")
        out.extend(range(int(lo), int(hi or lo) + 1))
    return out


def topology() -> dict:
    """volume server number -> volume ids it holds, from the master."""
    raw = sh("docker", "exec", "aq-platform-seaweed-filer-1", "wget", "-qO-", "http://seaweed-master:9333/dir/status")
    held = {}
    for dc in json.loads(raw)["Topology"]["DataCenters"]:
        for rack in dc["Racks"]:
            for node in rack["DataNodes"]:
                held[int(re.search(r"volume(\d+)", node["Url"]).group(1))] = ids(node["VolumeIds"])
    return held


def replicas() -> dict:
    """volume id -> number of live copies."""
    count = {}
    for vols in topology().values():
        for v in vols:
            count[v] = count.get(v, 0) + 1
    return count


def pick_victim() -> int:
    """The server whose loss leaves the most volumes with a missing copy: those holding volumes that have exactly
    COPIES copies now (a server that came back after a loss still holds volumes that have an extra copy)."""
    held, count = topology(), replicas()
    return max(held, key=lambda n: sum(1 for v in held[n] if count[v] == COPIES))


def under(count: dict) -> int:
    return sum(1 for n in count.values() if n < COPIES)


def normalize(name: str, curated: str, log: Path):
    """Start normalize.py on the local store; returns the Popen."""
    return subprocess.Popen([*COMPOSE, "run", "--rm", "--no-deps", "--name", name, "spark", "--master", "local[4,4]",
                             "--driver-memory", "1g", "normalize.py", "--curated", curated, "--verify"],
                            cwd=str(ROOT), stdout=log.open("w", encoding="utf-8"), stderr=subprocess.STDOUT)


def partitions(text: str) -> dict:
    return json_after("NORMALIZE_STATS ", text)["partitions"] if "NORMALIZE_STATS " in text else {}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--kill-at", type=float, default=0.2)
    p.add_argument("--victim", type=int, default=0, help="volume server number; 0 = pick automatically")
    p.add_argument("--baseline-seconds", type=float, default=82)
    p.add_argument("--heal-timeout", type=int, default=900)
    a = p.parse_args()
    run = datetime.now().strftime("%Y%m%d%H%M%S")
    rep_dir = ROOT / "reports" / "platform"
    want = {k: v for k, v in partitions(REF.read_text(encoding="utf-8", errors="replace")).items()
            if k.startswith("KH/")}

    before = replicas()
    victim = "aq-platform-seaweed-volume%d-1" % (a.victim or pick_victim())
    assert before and under(before) == 0, "store not fully replicated before the test: %s" % before

    job = "s12-job-" + run
    log1 = rep_dir / ("s12_normalize_during_%s.log" % run)
    t0 = time.monotonic()
    proc = normalize(job, "s3a://curated/s12-during-%s/" % run, log1)
    killed_at, progress = None, None
    while proc.poll() is None and killed_at is None and time.monotonic() - t0 < 900:
        time.sleep(2)
        try:
            stages = json.loads(sh("docker", "exec", "-i", job, "python3", "-", check=False, inp=PROGRESS)
                                .strip().splitlines()[-1])
        except (ValueError, IndexError):
            continue
        big = [s for s in stages if s[0] >= 20 and s[1] >= a.kill_at * s[0]]
        if big:
            progress = big[0]
            sh("docker", "kill", victim)
            killed_at = round(time.monotonic() - t0)
    t_kill = time.monotonic()

    samples = []  # (seconds since kill, volumes with < 3 live copies, volumes known)
    stop = threading.Event()

    def sample() -> None:
        while not stop.is_set() and time.monotonic() - t_kill < a.heal_timeout:
            try:
                c = replicas()
                samples.append((round(time.monotonic() - t_kill), under(c), len(c)))
                if killed_at is not None and under(c) == 0 and time.monotonic() - t_kill > 20:
                    return
            except Exception:  # master busy or node list changing: skip this sample
                pass
            time.sleep(5)

    th = threading.Thread(target=sample)
    if killed_at is not None:
        th.start()
    proc.wait()
    job_seconds = round(time.monotonic() - t0)
    text1 = log1.read_text(encoding="utf-8", errors="replace")
    got1 = partitions(text1)

    ing = sh(*COMPOSE, "run", "--rm", "--no-deps", "bulk-ingest", "--countries", "LA", "--from", "2025-01", "--to", "2025-03",
             "--limit", "200", check=False)
    ing_stats = json_after("BULK_STATS ", ing) if "BULK_STATS " in ing else {}

    th.join(a.heal_timeout + 30)
    stop.set()
    healed = [s for s in samples if s[1] == 0 and s[0] > 20]
    heal_seconds = healed[0][0] if healed else None

    log2 = rep_dir / ("s12_normalize_after_%s.log" % run)
    proc2 = normalize("s12-after-" + run, "s3a://curated/s12-after-%s/" % run, log2)
    proc2.wait()
    got2 = partitions(log2.read_text(encoding="utf-8", errors="replace"))
    sh("docker", "start", victim, check=False)

    with (rep_dir / ("s12_replicas_%s.csv" % run)).open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["seconds_since_kill", "volumes_under_replicated", "volumes_known"])
        w.writerows(samples)

    def same(got: dict) -> bool:
        # every Cambodia partition equals the full-N1 run; extra partitions are the Laos files written during the loss
        return bool(want) and all(got.get(k) == want[k] for k in want)

    row = {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "run": run, "victim": victim,
           "volumes_before": len(before), "copies_before_min": min(before.values()), "copies_before_max": max(before.values()),
           "killed_after_s": killed_at, "stage_tasks_at_kill": json.dumps(progress), "job_seconds": job_seconds,
           "baseline_seconds": a.baseline_seconds, "job_finished": "NORMALIZE_STATS " in text1,
           "identical_during": same(got1), "ingest_copied": ing_stats.get("copied"), "ingest_error": ing_stats.get("error"),
           "under_replicated_first_sample": samples[0][1] if samples else None,
           "under_replicated_max": max((s[1] for s in samples), default=None), "heal_seconds": heal_seconds,
           "identical_after_heal": same(got2), "partitions": len(want), "extra_partitions_after": len(set(got2) - set(want)),
           "pass": killed_at is not None and "NORMALIZE_STATS " in text1 and same(got1) and ing_stats.get("error") == 0
           and ing_stats.get("copied") == 200 and heal_seconds is not None and same(got2)}
    new = not OUT.exists()
    with OUT.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(row))
        if new:
            w.writeheader()
        w.writerow(row)
    print("S12 " + json.dumps(row))


if __name__ == "__main__":
    main()
