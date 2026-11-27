"""Stage 3: hourly QC table -> daily means per station (local calendar day).

Reads   <data>/processed/hourly_qc.parquet
Writes  <data>/processed/daily.parquet   one row = station x parameter x local date with >= 1 hour

Rules (docs/problem.md 3.2)
  D1 local day   the day is the Asia/Ho_Chi_Minh calendar date of the hour label (UTC+7, no DST),
                 so one day = 17:00 UTC the day before -> 17:00 UTC. Whether OpenAQ labels the start or
                 the end of the hour is still open (data card 5.12): it can move one hour across midnight.
  D2 usable hour qc_level != "invalid" (main analysis); qc_level == "ok" for the sensitivity columns
  D3 valid day   >= MIN_HOURS usable hours out of 24 (EPA 75 % rule). Fewer -> value is NaN, the row stays
                 so coverage can still be counted
  D4 daily mean  arithmetic mean of the usable hourly concentrations. Never a mean of AQI.
                 WHO 24-hour guidelines are defined on this mean (Q6). O3 (8-hour max) is not derived here.

Columns
  location_id, source, parameter, unit, date
  n_hours   hours with any value      n_usable  hours qc != invalid     n_ok  hours qc == ok
  value     mean of usable hours if n_usable >= MIN_HOURS else NaN
  value_ok  mean of ok hours if n_ok >= MIN_HOURS else NaN (sensitivity)

City-level aggregation (median across stations, by source and tier) is an analysis choice and is done
in analysis, not here: this table keeps one row per station.

CLI: aqp transform daily
"""
from pathlib import Path

import pandas as pd

from aqp.config import TZ

MIN_HOURS = 18


def daily(hourly: pd.DataFrame) -> pd.DataFrame:
    h = hourly.copy()
    h["date"] = h.utc.dt.tz_convert(TZ).dt.date
    h["usable"] = h.qc_level != "invalid"
    h["ok"] = h.qc_level == "ok"
    h["v_usable"] = h.value.where(h.usable)
    h["v_ok"] = h.value.where(h.ok)
    keys = ["location_id", "source", "parameter", "unit", "date"]
    d = (h.groupby(keys, observed=True)
          .agg(n_hours=("value", "size"), n_usable=("usable", "sum"), n_ok=("ok", "sum"),
               value=("v_usable", "mean"), value_ok=("v_ok", "mean"))
          .reset_index())
    d["value"] = d.value.where(d.n_usable >= MIN_HOURS)
    d["value_ok"] = d.value_ok.where(d.n_ok >= MIN_HOURS)
    d["date"] = pd.to_datetime(d.date)  # stored as a naive local date
    d = d.astype({"n_hours": "int16", "n_usable": "int16", "n_ok": "int16", "unit": "str"})
    return d.sort_values(["parameter", "location_id", "date"]).reset_index(drop=True)


def run(root: Path) -> None:
    src = root / "processed" / "hourly_qc.parquet"
    hourly = pd.read_parquet(src)
    d = daily(hourly)
    out = root / "processed" / "daily.parquet"
    d.to_parquet(out, index=False)

    print(f"{len(hourly):,} station-hours -> {len(d):,} station-days -> {out}")
    s = (d.groupby("parameter")
          .agg(station_days=("value", "size"), valid=("value", "count"), valid_ok=("value_ok", "count"),
               stations=("location_id", "nunique")))
    s["valid_share"] = (s.valid / s.station_days).round(3)
    print(s.to_string())
