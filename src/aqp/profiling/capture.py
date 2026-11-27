"""Validity, data capture and station tiers per station x parameter, from the QC'd table.

validity            usable hours / hours with a value        (usable = qc_level != "invalid")
capture_period      usable hours / all hours of the period   (what EU 2008/50/EC calls data capture)
capture_active      usable hours / hours between the station's first and last usable hour
                    (separates "station not yet installed / already gone" from gaps while running)
Tiers (decided 2026-11-26, before any analysis, for the main period 2024-02-01 .. 2025-02-01 local):
  core      active >= 300 days and capture_period >= 70 %   -> sensitivity set for every result
  extended  any station; only valid days (>= 18 usable hours, EPA 75 %) enter daily statistics
Writes  reports/data_capture.csv
CLI:    aqp profile capture
"""
from pathlib import Path

import pandas as pd

from aqp.config import REPORTS_DIR, TZ

MAIN_START = pd.Timestamp("2024-02-01", tz=TZ)
MAIN_END = pd.Timestamp("2025-02-01", tz=TZ)
CORE_ACTIVE_DAYS, CORE_CAPTURE = 300, 0.70


def table(h: pd.DataFrame, start: pd.Timestamp, end: pd.Timestamp) -> pd.DataFrame:
    h = h[(h.utc >= start) & (h.utc < end)]
    period_h = (end - start).total_seconds() / 3600
    h = h.assign(usable=h.qc_level != "invalid")
    g = h.groupby(["location_id", "source", "parameter"], observed=True)
    out = g.agg(hours_with_value=("usable", "size"), usable_hours=("usable", "sum"))
    u = h[h.usable].groupby(["location_id", "source", "parameter"], observed=True).utc.agg(["min", "max"])
    out = out.join(u)
    out["active_days"] = ((out["max"] - out["min"]).dt.total_seconds() / 3600 + 1) / 24
    out["validity"] = out.usable_hours / out.hours_with_value
    out["capture_period"] = out.usable_hours / period_h
    out["capture_active"] = out.usable_hours / (out.active_days * 24)
    out["tier"] = "extended"
    out.loc[(out.active_days >= CORE_ACTIVE_DAYS) & (out.capture_period >= CORE_CAPTURE), "tier"] = "core"
    out["first_local"] = out.pop("min").dt.tz_convert(TZ).dt.strftime("%Y-%m-%d")
    out["last_local"] = out.pop("max").dt.tz_convert(TZ).dt.strftime("%Y-%m-%d")
    return out.reset_index().round({"active_days": 0, "validity": 3, "capture_period": 3, "capture_active": 3})


def run(root: Path) -> pd.DataFrame:
    h = pd.read_parquet(root / "processed" / "hourly_qc.parquet")
    h["utc"] = pd.to_datetime(h.utc, utc=True)
    t = table(h, MAIN_START, MAIN_END)
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    t.to_csv(REPORTS_DIR / "data_capture.csv", index=False, lineterminator="\n")
    pm = t[t.parameter == "pm25"]
    print(f"pm25, {MAIN_START:%Y-%m-%d} -> {MAIN_END:%Y-%m-%d}: {len(pm)} stations, "
          f"median validity {pm.validity.median():.1%}, median capture {pm.capture_period.median():.1%}, "
          f"median capture while active {pm.capture_active.median():.1%}, core {int((pm.tier == 'core').sum())}")
    return t
