"""Scenario S2: stress throughput (R2). Where does the stream path saturate, and which part is the bottleneck?

For each level "rate:days" the replayer replays `days` days of the N1 store at a target rate (events/s; 0 = as fast as
the replayer can send) into topic openaq.replay, one fresh speed instance (own prefix, checkpoint, raw sink) reads it.
Measured per level:
  sent_per_s       what the replayer + Kafka producer (acks=all, RF 3) really achieved
  consumed_per_s   records / (time from the replayer start to the last non-empty micro-batch)
  drain_s          seconds the speed layer kept working after the replayer had finished (backlog = consumer lag)
  lag_p95_ms_*     write time minus ingest_ts of each group, median and max over micro-batches
  cpu / mem        peak of `docker stats` of the speed container, the replayer and the three brokers (every 5 s)
Reading: if consumed_per_s < sent_per_s the speed layer is the bottleneck (drain_s > 0, lag grows); if sent_per_s stays
below the target the producer or the brokers are.
Appends one row per level to reports/platform/s2_stress.csv.

Usage: python3 platform/scenarios/s2_stress.py [--levels 100:3,1000:14,5000:28,0:28] [--start 2025-02-01]
"""
import argparse
import csv
import json
import re
import statistics
import subprocess
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "reports" / "platform" / "s2_stress.csv"
COMPOSE = ["docker", "compose", "--env-file", ".env.r2", "--profile", "stream"]
EVENTS_PER_DAY = 11235  # N1 average from the S6/S7 windows; only converts a target rate into --speed


def sh(*args, check=True) -> str:
    r = subprocess.run(args, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if check and r.returncode != 0:
        raise SystemExit(f"{' '.join(args[:5])} ... failed: {r.stderr[-800:]}")
    return r.stdout + r.stderr


def batches(box: str) -> list[dict]:
    out = sh("docker", "logs", box, check=False)
    return [json.loads(m) for m in re.findall(r"SPEED_BATCH (\{.*\})", out)]


def to_mib(s: str) -> float:
    n, unit = re.match(r"([\d.]+)\s*([KMG]i?B)", s).groups()
    return float(n) * {"KiB": 1 / 1024, "MiB": 1, "GiB": 1024, "KB": 1 / 1024, "MB": 1, "GB": 1024}[unit]


class Sampler(threading.Thread):
    """peak CPU % and memory of every container whose name contains one of the names, every 5 s."""

    def __init__(self, names):
        super().__init__(daemon=True)
        self.names, self.peak, self.stop_flag = names, {}, False

    def run(self):
        while not self.stop_flag:
            out = sh("docker", "stats", "--no-stream", "--format", "{{.Name}}|{{.CPUPerc}}|{{.MemUsage}}", check=False)
            for line in out.splitlines():
                name, cpu, mem = (line.split("|") + ["", ""])[:3]
                key = next((k for k in self.names if k in name), None)
                if key and "/" in mem:
                    c = float(cpu.strip("%") or 0)
                    m = to_mib(mem.split("/")[0].strip())
                    pc, pm = self.peak.get(key, (0, 0))
                    self.peak[key] = (max(pc, c), max(pm, m))
            time.sleep(5)


def one(a, run: str, i: int, rate: float, days: int) -> dict:
    box, prefix, name = f"s2-speed-{run}-{i}", f"rs2{run}i{i}", f"s2-{run}-{i}"
    first = datetime.fromisoformat(a.start)
    last = first + timedelta(days=days)
    speed = 0 if rate == 0 else round(rate * 86400 / EVENTS_PER_DAY)
    sh(*COMPOSE, "run", "-d", "--no-deps", "--name", box, "speed", "speed.py", "--topic", "openaq.replay",
       "--prefix", prefix, "--name", name, "--starting", "latest", "--watermark", "2 hours")
    t = time.monotonic()
    while not batches(box):
        if time.monotonic() - t > 300:
            raise SystemExit(f"{box} did not start")
        time.sleep(5)
    sampler = Sampler([box, "replayer", "kafka1", "kafka2", "kafka3"])
    sampler.start()
    log = ROOT / "reports" / "platform" / f"s2_replayer_{run}_{i}.log"
    began = time.time()
    with log.open("w", encoding="utf-8") as f:
        subprocess.run([*COMPOSE, "run", "--rm", "--no-deps", "replayer", "--from", first.isoformat(),
                        "--to", last.isoformat(), "--speed", str(speed), "--topic", "openaq.replay"],
                       cwd=ROOT, stdout=f, stderr=subprocess.STDOUT)
    ended = time.time()
    rep = json.loads(re.search(r"REPLAY_STATS (\{.*\})", log.read_text(encoding="utf-8", errors="replace")).group(1))
    quiet = 0
    t = time.monotonic()
    while time.monotonic() - t < 1800:  # three idle micro-batches after the data = drained
        bs = batches(box)
        quiet = quiet + 1 if bs and not bs[-1].get("rows") else 0
        if quiet >= 3:
            break
        time.sleep(10)
    sampler.stop_flag = True
    data = [b for b in batches(box) if b.get("rows")]
    sh("docker", "rm", "-f", box, check=False)
    rows = sum(b["rows"] for b in data)
    w1 = data[-1]["written_ms"] / 1000
    p95 = [b["p95_lag_ms"] for b in data if b.get("p95_lag_ms") is not None]
    row = {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "run": run, "target_per_s": rate,
           "days": days, "window": f"{first.date()}/{last.date()}", "replay_speed": speed, "sent": rep["sent"],
           "failed": rep["failed"], "replayer_read_s": rep["read_seconds"], "sent_per_s": rep["events_per_s"],
           "speed_rows": rows, "batches": len(data), "consumed_per_s": round(rows / max(w1 - began, 1), 1),
           "drain_s": round(max(w1 - ended, 0), 1), "lag_p95_ms_median": statistics.median(p95) if p95 else None,
           "lag_p95_ms_max": max(p95) if p95 else None, "replayer_log": log.name}
    for k, label in ((box, "speed"), ("replayer", "replayer"), ("kafka1", "kafka1"), ("kafka2", "kafka2"),
                     ("kafka3", "kafka3")):
        c, m = sampler.peak.get(k, (None, None))
        row[f"{label}_cpu_peak_pct"], row[f"{label}_mem_peak_mib"] = c, round(m) if m else None
    return row


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--levels", default="100:3,1000:14,5000:28,0:28", help="target events/s : days, ...; 0 = max")
    p.add_argument("--start", default="2025-02-01")
    a = p.parse_args()
    run = datetime.now().strftime("%Y%m%d%H%M%S")
    sh(*COMPOSE, "up", "-d", "--wait", "kafka-init", "redis")
    for i, lv in enumerate(a.levels.split(",")):
        rate, days = lv.split(":")
        row = one(a, run, i, float(rate), int(days))
        new = not OUT.exists()
        with OUT.open("a", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(row))
            if new:
                w.writeheader()
            w.writerow(row)
        print("S2 " + json.dumps(row), flush=True)


if __name__ == "__main__":
    main()
