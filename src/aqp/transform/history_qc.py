"""Hourly table, quality control and daily means of the US embassy for the years before the study window.

A separate step because build_hourly.py and qc.py are tied to the study window and compare stations with
each other. Their rules are reused (the same functions), not copied. PM2.5 only. Nothing here prints or
reports a concentration level.

Reads   <data>/raw/openaq/locationid={7441,2539}/year=<2022/**.csv.gz        (immutable)
        <data>/external/openaq_time_convention.csv
Writes  <data>/extension/processed/{hourly_qc, daily}.parquet     same columns as the study-window tables
        reports/history/{build_steps, qc_summary, coverage}.csv

Rules
  HQ1 station   ids 7441 and 2539 are the same site: both become 7441 before the hourly mean
  HQ2 stage 1   rules B3, B6, B4, B5 of build_hourly.py; B1 with the window HISTORY local days up to the
                first day of the study window (end exclusive)
  HQ3 QC        Q1-Q4 and Q11 (runs of near-zero days) of qc.py, and the spike rule Q7 WITHOUT a reference (no other station): every
                candidate spike stays unconfirmed, so it is "suspect" (kept in the main analysis)
  HQ4 missing   Q5, Q6 (comparison with other stations), Q8 (needs PM10) and Q10 cannot be applied
  HQ5 daily     rules D1-D4 of daily.py

CLI: aqp transform history-qc
"""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

from aqp.config import REPORTS_DIR, STUDY_START, TZ
from aqp.ingest.history import EMBASSY_IDS, extension_root
from aqp.transform import build_hourly, qc
from aqp.transform.daily import daily

STATION = EMBASSY_IDS[0]
START = pd.Timestamp("2016-01-01", tz=TZ)  # the first embassy files are from 2016
END = STUDY_START
APPLIED = ("Q1_negative", "Q2_range", "Q3_incomplete_hour", "Q4_stuck", "Q7_spike", "Q11_low_plateau")


def read_raw(root: Path) -> pd.DataFrame:
    files = sorted(f for i in EMBASSY_IDS for f in (root / "raw" / "openaq" / f"locationid={i}").rglob("*.csv.gz")
                   if int(f.parent.parent.name.split("=")[1]) <= END.year)
    if not files:
        raise SystemExit("no embassy files: run `aqp ingest openaq-archive 7441 2539`")
    with ThreadPoolExecutor(16) as ex:
        parts = list(ex.map(build_hourly.read_file, files))
    raw = pd.DataFrame([x for rows, _ in parts for x in rows],
                       columns=["location_id", "sensors_id", "datetime", "parameter", "units", "value"])
    raw = raw.astype({"location_id": "int64", "sensors_id": "int64"})
    raw["value"] = pd.to_numeric(raw.value, errors="coerce")
    return raw


def to_hourly(raw: pd.DataFrame, convention: pd.DataFrame) -> tuple:
    """HQ1 + HQ2 -> (hourly table, build steps, share_integer of the station)."""
    steps = []

    def step(name, before, after):
        steps.append({"step": name, "records_before": before, "records_after": after, "removed": before - after})

    n = len(raw)
    raw = raw[raw.parameter == "pm25"].reset_index(drop=True)  # period_start needs unique row labels
    step("pm25_only", n, len(raw))
    units = set(raw.units.unique())
    if len(units) != 1:
        raise SystemExit(f"mixed units: {units}")
    raw["utc"] = pd.to_datetime(raw.datetime, utc=True, format="ISO8601")
    n = len(raw)
    raw = raw.drop_duplicates(["location_id", "sensors_id", "parameter", "utc"])
    step("B3_duplicates", n, len(raw))
    raw["utc"] = build_hourly.period_start(raw, build_hourly.start_labelled(raw, convention))
    raw["location_id"] = STATION
    n = len(raw)
    raw = raw.drop_duplicates(["parameter", "utc", "value"])
    step("B6_HQ1_same_period", n, len(raw))
    n = len(raw)
    raw = raw[(raw.utc >= START.tz_convert("UTC")) & (raw.utc < END.tz_convert("UTC"))]
    step("B1_window", n, len(raw))
    n = len(raw)
    raw = raw[raw.value.notna() & (raw.value > build_hourly.SENTINEL_MAX)]
    step("B4_sentinels", n, len(raw))
    share_integer = float((raw.value % 1 == 0).mean())
    raw = raw.assign(hour=raw.utc.dt.floor("h"))
    hourly = (raw.groupby("hour").agg(value=("value", "mean"), n_raw=("value", "size")).reset_index()
              .rename(columns={"hour": "utc"}))
    step("B5_hourly", len(raw), len(hourly))
    hourly = hourly.assign(location_id=STATION, source="us_embassy", parameter="pm25", unit=units.pop(),
                           n_expected=1)
    return hourly.sort_values("utc").reset_index(drop=True), pd.DataFrame(steps), share_integer


def quality_control(hourly: pd.DataFrame, share_integer: float) -> tuple:
    """HQ3 -> (table with qc_level and qc_reasons, number of flagged hours per rule)."""
    h = hourly.assign(share_integer=share_integer)
    flags = qc.single_series_flags(h)
    basic_ok = ~flags[["Q1_negative", "Q2_range", "Q3_incomplete_hour", "Q4_stuck"]].any(axis=1)
    x = h[basic_ok].set_index("utc").value
    x = x.reindex(pd.date_range(x.index.min(), x.index.max(), freq="h"))
    spikes = qc.spike_hours(x, pd.Series(float("nan"), index=x.index))
    flags["Q7_spike"] = h.utc.isin(spikes) & basic_ok
    flags["Q11_low_plateau"] = qc.low_plateau_hours(h, basic_ok).to_numpy()
    flags = flags[list(APPLIED)].astype(bool)
    level = qc.RULES.set_index("rule").level
    invalid = flags[[r for r in APPLIED if level[r] == "invalid"]].any(axis=1)
    suspect = flags[[r for r in APPLIED if level[r] == "suspect"]].any(axis=1)
    h["qc_level"] = "ok"
    h.loc[suspect, "qc_level"] = "suspect"
    h.loc[invalid, "qc_level"] = "invalid"
    reasons = pd.Series("", index=h.index)
    for rule in APPLIED:
        reasons = reasons.mask(flags[rule], reasons + ";" + rule)
    h["qc_reasons"] = reasons.str.lstrip(";")
    summary = flags.sum().rename_axis("rule").reset_index(name="hours")
    out = h[["location_id", "source", "parameter", "unit", "utc", "value", "n_raw", "n_expected", "qc_level",
             "qc_reasons"]]
    return out, summary


def coverage(days: pd.DataFrame) -> pd.DataFrame:
    """Days with any hour and valid days per calendar year (counts only)."""
    g = days.groupby(days.date.dt.year)
    return pd.DataFrame({"days_with_data": g.size(), "valid_days": g.value.count(),
                         "valid_days_qc_ok": g.value_ok.count()}).rename_axis("year").reset_index()


def run(root: Path) -> None:
    convention = pd.read_csv(root / "external" / "openaq_time_convention.csv")
    hourly, steps, share_integer = to_hourly(read_raw(root), convention)
    table, summary = quality_control(hourly, share_integer)
    days = daily(table)
    out = extension_root(root) / "processed"
    out.mkdir(parents=True, exist_ok=True)
    table.to_parquet(out / "hourly_qc.parquet", index=False)
    days.to_parquet(out / "daily.parquet", index=False)
    reports = REPORTS_DIR / "history"
    reports.mkdir(parents=True, exist_ok=True)
    cov = coverage(days)
    for name, df in (("build_steps", steps), ("qc_summary", summary), ("coverage", cov)):
        df.to_csv(reports / f"{name}.csv", index=False, lineterminator="\n")
    print(steps.to_string(index=False))
    print(f"share of integer values: {share_integer:.2f}")
    print(summary.to_string(index=False))
    print(table.qc_level.value_counts().to_string())
    print(cov.to_string(index=False))
