"""Single source of configuration: study scope, paths and secrets.

Every module imports its constants from here; nothing else defines a window, a bounding box or a path.
Paths (runtime I/O never depends on where the package is installed; containers set the env vars)
  PROJECT_ROOT  repository root (this file is src/aqp/config.py); only a default for local work
  data_dir()    AQP_DATA_DIR if set, else <repo>/data  (the CLI's --data-dir overrides both)
  REPORTS_DIR   AQP_REPORTS_DIR if set, else <repo>/reports: generated, human-readable outputs
                (QC report) that are committed for review
Secrets
  secret(name)  environment variable first (CI, containers), then <repo>/.env (local work). Never printed.
                Images never contain .env (.dockerignore); pass keys at run time (compose env_file).
"""
import os
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[2]
REPORTS_DIR = Path(os.environ.get("AQP_REPORTS_DIR", PROJECT_ROOT / "reports"))
ENV_FILE = PROJECT_ROOT / ".env"

# ---- study scope (Hanoi analysis) ----
TZ = "Asia/Ho_Chi_Minh"
STUDY_START = pd.Timestamp("2022-11-01", tz=TZ)  # local time, inclusive
STUDY_END = pd.Timestamp("2026-11-01", tz=TZ)  # local time, exclusive
# Main period, fixed 2026-11-26 before any analysis: station tiers (profiling/capture.py) and the weather-group
# cut points (integrate/features_daily.py) are computed on it
MAIN_START = pd.Timestamp("2024-02-01", tz=TZ)  # local time, inclusive
MAIN_END = pd.Timestamp("2025-02-01", tz=TZ)  # local time, exclusive
# Daily UTC downloads (weather, fires, CAMS) start one day early so UTC covers local midnight (UTC+7)
# and end on the last local day of the window.
DOWNLOAD_START: date = STUDY_START.date() - timedelta(days=1)
DOWNLOAD_END: date = STUDY_END.date() - timedelta(days=1)

# Hanoi is selected by coordinates, never by a list of IDs (2026-11-26: a 25 km radius missed 6 stations).
HANOI_BBOX = {"lat": (20.5, 21.4), "lon": (105.2, 106.1)}
HANOI_CENTER = (21.0245, 105.8412)  # one CAMS grid cell (~0.4 deg) covers central Hanoi

# ---- external services ----
USER_AGENT = {"User-Agent": "aq-platform/0.1"}
OPENAQ_API = "https://api.openaq.org/v3"
OPENAQ_BUCKET = "https://openaq-data-archive.s3.amazonaws.com/"


def data_dir(override: str | Path | None = None) -> Path:
    if override:
        return Path(override)
    return Path(os.environ.get("AQP_DATA_DIR", PROJECT_ROOT / "data"))


def _dotenv() -> dict[str, str]:
    if not ENV_FILE.exists():
        return {}
    vals = {}
    for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
        k, sep, v = line.partition("=")
        if sep and not k.strip().startswith("#"):
            vals[k.strip()] = v.strip()
    return vals


def secret(name: str) -> str:
    value = os.environ.get(name) or _dotenv().get(name)
    if not value:
        raise SystemExit(f"{name} is not set (environment variable or .env)")
    return value
