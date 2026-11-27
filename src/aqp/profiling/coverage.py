"""Feasibility check (GO/NO-GO): % of hours with data per station x parameter x year, straight from the raw archive.

Writes <data>/interim/coverage_yearly.csv and coverage_monthly.csv.
CLI: aqp profile coverage
"""
from pathlib import Path

import pandas as pd

from aqp.config import TZ
from aqp.transform.build_hourly import SENTINEL_MAX


def run(root: Path) -> None:
    frames = []
    for d in sorted((root / "raw" / "openaq").glob("locationid=*")):
        files = list(d.rglob("*.csv.gz"))
        frames.append(pd.concat((pd.read_csv(f) for f in files), ignore_index=True))
    raw = pd.concat(frames, ignore_index=True)
    raw["utc"] = pd.to_datetime(raw["datetime"], utc=True).dt.floor("h")
    print("rows:", len(raw), "| units:", raw.groupby("parameter")["units"].unique().to_dict())
    print("negative values:", raw.loc[raw.value < 0].groupby("parameter").size().to_dict())
    print("duplicate (sensor, datetime) rows:", raw.duplicated(["sensors_id", "datetime"]).sum())

    # -999 / -9999 are "no data" sentinels, not measurements; small negatives (> -50) are
    # near-zero sensor noise and still count as an observed hour (QC decides later).
    sentinel = raw["value"] <= SENTINEL_MAX
    print("sentinel rows excluded from coverage:", int(sentinel.sum()))
    h = raw.loc[~sentinel].drop_duplicates(["location_id", "parameter", "utc"])
    h = h.assign(year=h.utc.dt.tz_convert(TZ).dt.year, month=h.utc.dt.tz_convert(TZ).dt.to_period("M"))
    names = raw.groupby("location_id")["location"].first()
    yearly = (h.groupby(["location_id", "parameter", "year"]).size()
                .div(h.groupby(["location_id", "parameter", "year"]).year.first()
                     .map(lambda y: 8784 if y % 4 == 0 else 8760))
                .mul(100).round(0).unstack("year").fillna(0).astype(int))
    yearly.insert(0, "name", yearly.index.get_level_values(0).map(names))
    monthly = (h.groupby(["location_id", "parameter", "month"]).size()
                 .div(h.month.drop_duplicates().set_axis(h.month.drop_duplicates()).dt.days_in_month * 24)
                 .mul(100).round(0))
    out = root / "interim"
    out.mkdir(parents=True, exist_ok=True)
    yearly.to_csv(out / "coverage_yearly.csv", lineterminator="\n")
    monthly.rename("pct").to_csv(out / "coverage_monthly.csv", lineterminator="\n")
    pd.set_option("display.width", 200)
    pd.set_option("display.max_rows", 200)
    main = yearly.loc[yearly.index.get_level_values(1).isin(["pm25", "pm10", "no2", "co"])]
    print("\n% hours with data, by local year:\n", main.loc[:, [c for c in main.columns if c == "name" or 2016 < c]])
    m = monthly.unstack("month")
    for lid in (7441, 7440):
        if (lid, "pm25") not in m.index:
            continue
        s = m.loc[(lid, "pm25")]
        print(f"\n{lid} pm25 monthly 2019-2025 (%):")
        print(s[(s.index >= pd.Period("2019-01")) & (s.index <= pd.Period("2025-06"))].fillna(0).astype(int)
              .to_frame().T.to_string())
