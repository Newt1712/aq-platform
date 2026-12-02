"""How far the two measurement sources and the CAMS model agree on PM2.5, from the QC'd tables.

Reads   <data>/processed/hourly_qc.parquet, daily.parquet, features_hourly.parquet (pm25_cams)
        <data>/interim/stations.csv                      coordinates
Writes  reports/cross_source.csv   each hanoi_network station against the us_embassy station, same UTC hour
        reports/cams_check.csv     each station's daily mean against the CAMS daily mean
These describe the data (whole periods, no event is compared with its controls).

Rules
  X1 pairs      the same UTC hour, both values usable under the filter; filters: "main" (qc != invalid) and
                "ok" (qc == ok). Overlap = every hour both have, no period is picked by hand.
  X2 ratio      median of the hourly ratios station / embassy over pairs with both values > 0 (the robust
                multiplicative offset, as rule Q5 uses), plus the ratio of the two means; r = Pearson.
                Stations with fewer than MIN_PAIRED_HOURS pairs are left out.
  X3 CAMS day   local date; the model's daily mean uses all 24 hours and only days that have all 24. A station
                day counts when daily.parquet has a value (>= 18 usable hours). Stations with fewer than
                MIN_DAYS such days are left out. r_day = Pearson; ratio = median of CAMS / station.

CLI: aqp profile cross-source
"""
from pathlib import Path

import numpy as np
import pandas as pd

from aqp.config import REPORTS_DIR, TZ

EMBASSY_ID = 7441
MIN_PAIRED_HOURS, MIN_DAYS = 200, 30
FILTERS = {"main": lambda level: level != "invalid", "ok": lambda level: level == "ok"}


def km_between(lat1, lon1, lat2, lon2) -> float:
    return float(np.hypot((lat2 - lat1) * 111.0, (lon2 - lon1) * 111.0 * np.cos(np.radians(lat1))))


def source_pairs(h: pd.DataFrame, embassy_id: int = EMBASSY_ID) -> pd.DataFrame:
    """X1, X2. h: PM2.5 rows of hourly_qc."""
    rows = []
    for name, keep in FILTERS.items():
        u = h[keep(h.qc_level.astype(str))]
        emb = u[u.location_id == embassy_id].set_index("utc").value.rename("embassy")
        net = u[u.source.astype(str) == "hanoi_network"]
        m = net[["location_id", "utc", "value"]].join(emb, on="utc", how="inner")
        for station, g in m.groupby("location_id", sort=True):
            if len(g) < MIN_PAIRED_HOURS:
                continue
            pos = g[(g.value > 0) & (g.embassy > 0)]
            local = g.utc.dt.tz_convert(TZ)
            rows.append({"filter": name, "location_id": station, "paired_hours": len(g),
                         "ratio_median": float(np.median(pos.value / pos.embassy)),
                         "ratio_of_means": g.value.mean() / g.embassy.mean(), "r_hour": g.value.corr(g.embassy),
                         "first_local": f"{local.min():%Y-%m-%d}", "last_local": f"{local.max():%Y-%m-%d}"})
    return pd.DataFrame(rows)


def cams_days(hours: pd.DataFrame) -> pd.Series:
    """X3: hours = utc, pm25_cams (one row per UTC hour). Daily mean per local date, complete days only."""
    local = hours.utc.dt.tz_convert(TZ)
    g = hours.groupby(local.dt.date).pm25_cams.agg(["mean", "count"])
    return g.loc[g["count"] == 24, "mean"].rename("cams")


def cams_check(daily: pd.DataFrame, cams: pd.Series) -> pd.DataFrame:
    d = daily[daily.parameter.astype(str) == "pm25"].assign(day=lambda x: pd.to_datetime(x.date).dt.date)
    rows = []
    for name, column in (("main", "value"), ("ok", "value_ok")):
        m = d.dropna(subset=[column]).join(cams, on="day", how="inner").dropna(subset=["cams"])
        for (source, station), g in m.groupby([m.source.astype(str), "location_id"], sort=True):
            if len(g) < MIN_DAYS:
                continue
            pos = g[g[column] > 0]
            rows.append({"filter": name, "source": source, "location_id": station, "days": len(g),
                         "r_day": g[column].corr(g.cams), "ratio_median": float(np.median(pos.cams / pos[column]))})
    return pd.DataFrame(rows)


def model_hours(path: Path) -> pd.DataFrame:
    """The CAMS file itself, so that a day is complete even when no station measured some of its hours."""
    from aqp.integrate.features import cams_table
    return cams_table(path)


def run(root: Path) -> None:
    p = root / "processed"
    h = pd.read_parquet(p / "hourly_qc.parquet", columns=["location_id", "source", "parameter", "utc", "value", "qc_level"])
    pairs = source_pairs(h[h.parameter.astype(str) == "pm25"])
    st = pd.read_csv(root / "interim" / "stations.csv").drop_duplicates("location_id").set_index("location_id")
    emb = st.loc[EMBASSY_ID]
    pairs.insert(2, "km_to_embassy",
                 [km_between(emb.lat, emb.lon, st.lat[i], st.lon[i]) for i in pairs.location_id])
    cams = cams_check(pd.read_parquet(p / "daily.parquet"),
                      cams_days(model_hours(root / "raw" / "cams" / "cams_hanoi.json")))
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    pairs.round(3).to_csv(REPORTS_DIR / "cross_source.csv", index=False, lineterminator="\n")
    cams.round(3).to_csv(REPORTS_DIR / "cams_check.csv", index=False, lineterminator="\n")
    for name, g in pairs.groupby("filter", sort=False):
        print(f"[{name}] network/embassy, {len(g)} stations: median ratio {g.ratio_median.min():.2f}-"
              f"{g.ratio_median.max():.2f} (middle {g.ratio_median.median():.2f}), "
              f"ratio of means {g.ratio_of_means.min():.2f}-{g.ratio_of_means.max():.2f}, "
              f"hourly r {g.r_hour.min():.2f}-{g.r_hour.max():.2f}")
    for (name, source), g in cams.groupby(["filter", "source"], sort=False):
        print(f"[{name}] CAMS vs {source}, {len(g)} stations: daily r median {g.r_day.median():.2f} "
              f"({g.r_day.min():.2f}-{g.r_day.max():.2f}), CAMS/station ratio median {g.ratio_median.median():.2f}")
