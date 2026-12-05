"""Scenario S3: lose one Kafka broker while the replayer is writing (R3: keeps working, R4: nothing lost).

Runs on the host, drives Docker (the stream profile must be up: kafka1-3, topics):
  1. topic end offsets before
  2. replayer starts (one N1 week, as fast as possible: acks=all, idempotent producer)
  3. after --kill-after s: stop the broker that leads partition 0 (docker stop = clean shutdown; --hard:
     docker kill = crash)
  4. every second: does every partition have a leader on a live broker? -> seconds until yes, counted from
     the docker command (includes the shutdown itself; one check runs a JVM tool, ~3 s: coarse)
  5. replayer ends -> sent, delivered, failed (delivery reports); offsets after - before = messages in the
     topic. Pass: failed 0 and in-topic == delivered (none lost, none written twice)
  6. broker started again -> seconds until every partition has 3 in-sync replicas again
Appends one row to reports/platform/s3_broker_loss.csv and prints it.

Usage: python platform/scenarios/s3_broker_loss.py [--from 2025-03-08T00:00 --to 2025-03-15T00:00]
       [--kill-after 20] [--hard]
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
TOPIC = "openaq.replay"  # scenario topic: the live topic and its speed layer stay untouched
BOOT = "kafka1:9092,kafka2:9092,kafka3:9092"
OUT = ROOT / "reports" / "platform" / "s3_broker_loss.csv"


def sh(*args, check=True) -> str:
    r = subprocess.run(args, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if check and r.returncode != 0:
        raise SystemExit(f"{' '.join(args[:4])} ... failed: {r.stderr[-500:]}")
    return r.stdout


def kafka(broker: str, tool: str, *args) -> str:
    return sh("docker", "exec", f"aq-platform-{broker}-1", f"/opt/kafka/bin/{tool}", "--bootstrap-server",
              BOOT, *args, check=False)


def alive() -> list[str]:
    names = sh("docker", "ps", "--format", "{{.Names}}").split()
    return [b for b in ("kafka1", "kafka2", "kafka3") if f"aq-platform-{b}-1" in names]


def describe(via: str) -> list[dict]:
    """[{partition, leader, isr}] of the topic (leader -1 / 'none' = no leader)."""
    out = []
    for line in kafka(via, "kafka-topics.sh", "--describe", "--topic", TOPIC).splitlines():
        m = re.search(r"Partition: (\d+)\s+Leader: (\S+)\s+Replicas: (\S+)\s+Isr: (\S*)", line)
        if m:
            lead = int(m.group(2)) if m.group(2).lstrip("-").isdigit() else -1
            out.append({"partition": int(m.group(1)), "leader": lead, "isr": [int(x) for x in m.group(4).split(",") if x]})
    return out


def offsets(via: str) -> int:
    out = kafka(via, "kafka-get-offsets.sh", "--topic", TOPIC)
    return sum(int(l.rsplit(":", 1)[1]) for l in out.split() if l.startswith(TOPIC))


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--from", dest="first", default="2025-03-08T00:00")
    p.add_argument("--to", dest="last", default="2025-03-15T00:00")
    p.add_argument("--kill-after", type=float, default=20)
    p.add_argument("--hard", action="store_true", help="docker kill (crash) instead of docker stop")
    a = p.parse_args()
    if alive() != ["kafka1", "kafka2", "kafka3"]:
        raise SystemExit("start the stream profile first: docker compose --profile stream up -d --wait kafka-init")
    before = offsets("kafka1")
    victim_id = next(d["leader"] for d in describe("kafka1") if d["partition"] == 0)
    victim = f"kafka{victim_id}"
    survivor = next(b for b in ("kafka1", "kafka2", "kafka3") if b != victim)
    log = ROOT / "reports" / "platform" / f"s3_replayer_{datetime.now():%Y%m%d_%H%M%S}.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    rep = subprocess.Popen(["docker", "compose", "--env-file", ".env.r2", "--profile", "stream", "run", "--rm",
                            "--no-deps", "replayer", "--from", a.first, "--to", a.last, "--topic", TOPIC],
                           cwd=ROOT, stdout=log.open("w", encoding="utf-8"), stderr=subprocess.STDOUT)
    time.sleep(a.kill_after)
    t_kill = time.monotonic()
    sh("docker", "kill" if a.hard else "stop", f"aq-platform-{victim}-1")
    stop_s = round(time.monotonic() - t_kill, 1)
    no_leader_s = None
    while time.monotonic() - t_kill < 120:
        d = describe(survivor)
        if d and all(x["leader"] not in (-1, victim_id) for x in d):
            no_leader_s = round(time.monotonic() - t_kill, 1)
            break
        time.sleep(1)
    rep.wait()
    text = log.read_text(encoding="utf-8", errors="replace")
    m = re.search(r"REPLAY_STATS (\{.*\})", text)
    stats = json.loads(m.group(1)) if m else {}
    in_topic = offsets(survivor) - before
    t_up = time.monotonic()
    sh("docker", "start", f"aq-platform-{victim}-1")
    full_isr_s = None
    while time.monotonic() - t_up < 300:
        d = describe(survivor)
        if d and all(len(x["isr"]) == 3 for x in d):
            full_isr_s = round(time.monotonic() - t_up, 1)
            break
        time.sleep(2)
    row = {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "mode": "kill" if a.hard else "stop",
           "victim": victim, "kill_after_s": a.kill_after, "docker_stop_s": stop_s,
           "all_partitions_led_after_s": no_leader_s, "sent": stats.get("sent"), "delivered": stats.get("delivered"),
           "failed": stats.get("failed"), "in_topic": in_topic, "replay_seconds": stats.get("replay_seconds"),
           "events_per_s": stats.get("events_per_s"), "full_isr_after_restart_s": full_isr_s,
           "pass": bool(stats) and stats.get("failed") == 0 and in_topic == stats.get("delivered"),
           "replayer_log": log.name}
    new = not OUT.exists()
    with OUT.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(row))
        if new:
            w.writeheader()
        w.writerow(row)
    print("S3 " + json.dumps(row))


if __name__ == "__main__":
    main()
