"""Gzip ratio of OpenAQ archive files (csv.gz) in a local folder: sum of decompressed bytes / sum of file bytes.

Used for the "about X GB when decompressed" estimate of the Asia-20 archive (only its gz bytes are listed).
Appends to reports/platform/compression_ratio.csv: at, folder, files, gz_bytes, raw_bytes, ratio.

Usage: python platform/scenarios/compression_ratio.py data/raw/openaq
"""
import csv
import gzip
import sys
from datetime import datetime, timezone
from pathlib import Path

OUT = Path(__file__).resolve().parents[2] / "reports" / "platform" / "compression_ratio.csv"


def main() -> None:
    folder = Path(sys.argv[1])
    files = sorted(folder.rglob("*.csv.gz"))
    gz = sum(f.stat().st_size for f in files)
    raw = 0
    for f in files:
        with gzip.open(f, "rb") as h:
            while chunk := h.read(1 << 20):
                raw += len(chunk)
    row = {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "folder": folder.as_posix(),
           "files": len(files), "gz_bytes": gz, "raw_bytes": raw, "ratio": round(raw / gz, 2)}
    new = not OUT.exists()
    with OUT.open("a", newline="", encoding="utf-8") as h:
        w = csv.DictWriter(h, fieldnames=list(row))
        if new:
            w.writeheader()
        w.writerow(row)
    print(row)


if __name__ == "__main__":
    main()
