"""Wall time of the full-scope batch runs (normalize, views) from their saved logs.

Start = the first Spark log line (yy/MM/dd HH:mm:ss, UTC inside the container). End = the log file's
modification time (the log was written through to the end of the job), read on the machine that ran the job:
copy logs with their timestamps kept (cp -p), because a git checkout resets them. Rows = rows_out of
NORMALIZE_STATS, or the hourly view rows of VIEWS_STATS (the input of views is the curated table).
Appends to reports/platform/batch_run_times.csv: log, job, start_utc, end_utc, seconds, rows, rows_per_s.

Usage: python platform/scenarios/batch_run_times.py reports/platform/batch_runs/*.log
"""
import csv
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

OUT = Path(__file__).resolve().parents[2] / "reports" / "platform" / "batch_run_times.csv"
CURATED_ROWS = 40_766_382  # rows_out of the full-scope normalize (input of views)


def one(path: Path) -> dict:
    text = path.read_text(encoding="utf-8", errors="ignore")
    start = datetime.strptime(re.search(r"^(\d{2}/\d{2}/\d{2} \d{2}:\d{2}:\d{2})", text, re.M).group(1),
                              "%y/%m/%d %H:%M:%S").replace(tzinfo=timezone.utc)
    end = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).replace(microsecond=0)
    if m := re.search(r"NORMALIZE_STATS (\{.*\})", text):
        job, rows = "normalize", json.loads(m.group(1))["rows_out"]
    elif "VIEWS_STATS" in text:
        job, rows = "views", CURATED_ROWS
    else:
        raise SystemExit(f"{path}: no NORMALIZE_STATS or VIEWS_STATS line")
    s = (end - start).total_seconds()
    return {"log": path.name, "job": job, "start_utc": start.isoformat(), "end_utc": end.isoformat(),
            "seconds": int(s), "rows": rows, "rows_per_s": round(rows / s)}


def main() -> None:
    rows = [one(Path(p)) for p in sys.argv[1:]]
    new = not OUT.exists()
    with OUT.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        if new:
            w.writeheader()
        w.writerows(rows)
    for r in rows:
        print(r)


if __name__ == "__main__":
    main()
