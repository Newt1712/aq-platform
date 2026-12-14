"""Scenario S11: capacity measurement -> extrapolation (R2, R12).

Batch part, on the machine this runs on (the VPS for the numbers that go into the plan): one landing month is normalized
and the views are built from that month, for several Spark thread counts C (`--master local[C,4]`). The output goes to
a scratch prefix s3a://<curated>/_s11/c<C>/ so the real curated layer and views are never touched.
Per run:
  normalize_s / views_s    wall seconds of the whole job (Spark start-up, read, write)
  rows_in, rows_out        what normalize read and wrote (rows_in / normalize_s is the throughput)
  rows_per_s_per_vcpu      rows_in / normalize_s / number of vCPU of the host (the unit the extrapolation uses)
  cpu / mem peak           `docker stats` of the job container, sampled every 5 s
The streaming part of S11 (event/s per broker and per speed instance, RAM per broker) comes from S2, not from here.
Appends one row per C to reports/platform/s11_capacity.csv. Scratch data is deleted afterwards by hand (printed at the end).

Usage: python3 platform/scenarios/s11_capacity.py [--month 2025-03] [--threads 4,16,32]
"""
import argparse
import csv
import json
import os
import re
import subprocess
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "reports" / "platform" / "s11_capacity.csv"
COMPOSE = ["docker", "compose", "--env-file", ".env.r2", "--profile", "batch"]


def sh(*args, check=True) -> str:
    r = subprocess.run(args, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if check and r.returncode != 0:
        raise SystemExit(f"{' '.join(args[:6])} ... failed: {(r.stdout + r.stderr)[-1200:]}")
    return r.stdout + r.stderr


def to_mib(s: str) -> float:
    n, unit = re.match(r"([\d.]+)\s*([KMG]i?B)", s).groups()
    return float(n) * {"KiB": 1 / 1024, "MiB": 1, "GiB": 1024, "KB": 1 / 1024, "MB": 1, "GB": 1024}[unit]


class Sampler(threading.Thread):
    def __init__(self, name):
        super().__init__(daemon=True)
        self.name, self.cpu, self.mem, self.stop_flag = name, 0.0, 0.0, False

    def run(self):
        while not self.stop_flag:
            out = sh("docker", "stats", "--no-stream", "--format", "{{.Name}}|{{.CPUPerc}}|{{.MemUsage}}", check=False)
            for line in out.splitlines():
                n, c, m = (line.split("|") + ["", ""])[:3]
                if n == self.name and "/" in m:
                    self.cpu = max(self.cpu, float(c.strip("%") or 0))
                    self.mem = max(self.mem, to_mib(m.split("/")[0].strip()))
            time.sleep(5)


def job(name: str, *spark_args) -> tuple[float, str, Sampler]:
    s = Sampler(name)
    s.start()
    t = time.time()
    out = sh(*COMPOSE, "run", "--rm", "--no-deps", "--name", name, "spark", *spark_args)
    s.stop_flag = True
    return time.time() - t, out, s


def last_json(tag: str, out: str) -> dict:
    m = re.search(tag + r" (\{.*\})", out)
    return json.loads(m.group(1)) if m else {}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--month", default="2025-03")
    p.add_argument("--threads", default="4,16,32")
    a = p.parse_args()
    run = datetime.now().strftime("%Y%m%d%H%M%S")
    bucket = os.environ.get("CURATED_BUCKET") or "aqp-curated"
    vcpu = os.cpu_count()
    for c in (int(x) for x in a.threads.split(",")):
        base = f"s3a://{bucket}/_s11/{run}-c{c}"
        n_s, n_out, n_peak = job(f"s11-normalize-{run}-{c}", "--master", f"local[{c},4]", "--driver-memory", "2g",
                                 "normalize.py", "--months", a.month, "--curated", f"{base}/curated/")
        ns = last_json("NORMALIZE_STATS", n_out)
        v_s, v_out, v_peak = job(f"s11-views-{run}-{c}", "--master", f"local[{c},4]", "--driver-memory", "2g",
                                 "views.py", "--curated", f"{base}/curated/", "--views", f"{base}/views/")
        row = {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "run": run, "host_vcpu": vcpu,
               "month": a.month, "threads": c, "normalize_s": round(n_s, 1), "rows_in": ns.get("rows_in"),
               "rows_out": ns.get("rows_out"),
               "rows_per_s": round(ns["rows_in"] / n_s) if ns.get("rows_in") else None,
               "rows_per_s_per_vcpu": round(ns["rows_in"] / n_s / vcpu) if ns.get("rows_in") else None,
               "normalize_cpu_peak_pct": n_peak.cpu, "normalize_mem_peak_mib": round(n_peak.mem),
               "views_s": round(v_s, 1), "views_cpu_peak_pct": v_peak.cpu, "views_mem_peak_mib": round(v_peak.mem),
               "scratch": f"{base}/"}
        new = not OUT.exists()
        with OUT.open("a", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(row))
            if new:
                w.writeheader()
            w.writerow(row)
        print("S11 " + json.dumps(row), flush=True)
    print(f"S11 scratch data to delete afterwards: s3a://{bucket}/_s11/{run}-c*/", flush=True)


if __name__ == "__main__":
    main()
