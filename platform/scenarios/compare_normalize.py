"""Compare two full normalize runs partition by partition (same input, different machine or output prefix).

Reads the NORMALIZE_STATS line of each log: the counters (rows_in, rows_out, N-rule counts) and the per-partition
checksums. Two runs agree when every counter and every partition checksum is equal.
Appends one row to reports/platform/normalize_compare.csv: reference, candidate, partitions in each,
identical partitions, differing counters, pass.

Usage: python platform/scenarios/compare_normalize.py REFERENCE.log CANDIDATE.log
"""
import csv
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

OUT = Path(__file__).resolve().parents[2] / "reports" / "platform" / "normalize_compare.csv"


def stats(path: Path) -> dict:
    m = re.search(r"NORMALIZE_STATS (\{.*\})", path.read_text(encoding="utf-8", errors="ignore"))
    if not m:
        raise SystemExit(f"{path}: no NORMALIZE_STATS line")
    return json.loads(m.group(1))


def compare(ref: dict, new: dict) -> dict:
    rp, np_ = ref.get("partitions", {}), new.get("partitions", {})
    counters = sorted(k for k in set(ref) | set(new) if k != "partitions" and ref.get(k) != new.get(k))
    same = sum(1 for k in rp if np_.get(k) == rp[k])
    return {"ref_partitions": len(rp), "new_partitions": len(np_), "identical_partitions": same,
            "different_counters": ";".join(counters),
            "pass": bool(rp) and same == len(rp) == len(np_) and not counters}


def main() -> None:
    ref, new = Path(sys.argv[1]), Path(sys.argv[2])
    row = {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "reference": ref.name,
           "candidate": new.name, **compare(stats(ref), stats(new))}
    first = not OUT.exists()
    with OUT.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(row))
        if first:
            w.writeheader()
        w.writerow(row)
    print(row)


if __name__ == "__main__":
    main()
