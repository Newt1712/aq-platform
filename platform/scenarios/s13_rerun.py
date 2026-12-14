"""Scenario S13: rerunning any job gives the same result (R13). Three checks, each a row in
reports/platform/s13_rerun.csv:

  normalize  normalize.py --months M --verify again: every partition checksum of month M must equal the one
             printed by the reference run (--reference log, NORMALIZE_STATS of the full N1 run)
  ingest     s3_bulk.py --dry-run on the N1 scope: nothing pending (a second full ingest copies 0 files)
  poller     docker restart of the live poller while a cycle is running (L8), then one more cycle: the raw sink
             must hold each (sensor, datetime) the poller sent since the restart once

(The views rerun is in reports: r2_n1_views1.log vs r2_n1_views2_rerun.log, identical checksums.)

Usage: python platform/scenarios/s13_rerun.py [--month 2025-03] [--reference data/interim/r2_spike/r2_n1_normalize4_station.log]
       [--only normalize,ingest,poller]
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
OUT = ROOT / "reports" / "platform" / "s13_rerun.csv"
R2 = ["docker", "compose", "--env-file", ".env.r2"]


def sh(*args, check=True) -> str:
    r = subprocess.run(args, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if check and r.returncode != 0:
        raise SystemExit(f"{' '.join(args[:6])} ... failed: {r.stderr[-800:]}")
    return r.stdout + r.stderr


def json_after(marker: str, text: str) -> dict:
    """The JSON object after `marker` (PowerShell-written logs may wrap long lines)."""
    i = text.rindex(marker) + len(marker)
    return json.JSONDecoder().raw_decode(re.sub(r"\s*\r?\n\s*", " ", text[i:]).strip())[0]


def write(row: dict) -> None:
    new = not OUT.exists()
    with OUT.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["at", "check", "pass", "detail"])
        if new:
            w.writeheader()
        w.writerow(row)
    print("S13 " + json.dumps(row), flush=True)


def check_normalize(month: str, reference: Path) -> None:
    ref = json_after("NORMALIZE_STATS ", reference.read_text(encoding="utf-8", errors="replace"))["partitions"]
    want = {k: v for k, v in ref.items() if k.endswith(f"/{month}")}
    t = time.time()
    out = sh(*R2, "--profile", "batch", "run", "--rm", "--no-deps", "spark", "--master", "local[32,4]",
             "--driver-memory", "4g", "normalize.py", "--months", month, "--verify", check=False)
    got = json_after("NORMALIZE_STATS ", out)["partitions"] if "NORMALIZE_STATS " in out else {}
    same = sorted(k for k in want if got.get(k) == want[k])
    write({"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "check": "normalize",
           "pass": bool(want) and len(same) == len(want) == len(got),
           "detail": json.dumps({"month": month, "partitions": len(want), "identical": len(same),
                                 "rerun_partitions": len(got), "seconds": round(time.time() - t),
                                 "different": sorted(set(want) ^ set(same))[:10]})})


def check_ingest() -> None:
    out = sh(*R2, "--profile", "batch", "run", "--rm", "--no-deps", "bulk-ingest", "--countries", "VN,LA,KH,TH",
             "--from", "2019-01", "--to", "2026-10", "--dry-run", check=False)
    st = json_after("BULK_STATS ", out) if "BULK_STATS " in out else {}
    pending = st.get("pending", st.get("to_copy"))
    write({"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "check": "ingest",
           "pass": pending == 0, "detail": json.dumps(st)})


def poll_stats(since: str) -> list[dict]:
    out = sh("docker", "logs", "--since", since, "aq-platform-poller-1", check=False)
    return [json.loads(x) for x in re.findall(r"POLL_STATS (\{.*\})", out)]


def check_poller() -> None:
    # wait for a cycle to start (its requests run ~100 s), restart in the middle of it
    t0 = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    sh("docker", "restart", "aq-platform-poller-1")          # a restart starts a cycle at once
    time.sleep(40)                                            # ... now in the middle of that cycle
    restarted = datetime.now(timezone.utc)
    sh("docker", "restart", "aq-platform-poller-1")           # SIGTERM mid-cycle (L8)
    since = restarted.strftime("%Y-%m-%dT%H:%M:%SZ")
    t = time.monotonic()  # wait for a full cycle after the restart: the one that could resend
    while not [s for s in poll_stats(since) if "error" not in s and not s.get("stopped")] \
            and time.monotonic() - t < 900:
        time.sleep(10)
    time.sleep(90)                                            # raw sink writes once a minute
    cycles = poll_stats(t0)
    out = sh(*R2, "--profile", "stream", "run", "--rm", "--no-deps", "speed", "check_duplicates.py",
             "--source", "poller", "--since", t0.replace("Z", ""), check=False)  # both cycles, whole
    chk = json_after("CHECK_DUPLICATES ", out) if "CHECK_DUPLICATES " in out else {"error": out[-400:]}
    write({"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "check": "poller",
           "pass": chk.get("duplicates") == 0 and any(c.get("stopped") for c in cycles)
           and any(not c.get("stopped") and "error" not in c for c in cycles)
           and chk.get("rows") == sum(c.get("delivered", 0) for c in cycles),
           "detail": json.dumps({"cycles": cycles, "raw_sink": chk})})


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--month", default="2025-03")
    p.add_argument("--reference", type=Path, default=ROOT / "data" / "interim" / "r2_spike" / "r2_n1_normalize4_station.log")
    p.add_argument("--only", default="normalize,ingest,poller")
    a = p.parse_args()
    todo = a.only.split(",")
    if "poller" in todo:
        check_poller()
    if "ingest" in todo:
        check_ingest()
    if "normalize" in todo:
        check_normalize(a.month, a.reference)


if __name__ == "__main__":
    main()
