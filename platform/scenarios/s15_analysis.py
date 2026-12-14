"""S15 (OpenAQ x FIRMS): is daily PM2.5 higher when there are more fires near the station?

Data: batch views daily (PM2.5, valid days) and fire_exposure (fire_exposure.py). Days with a satellite outage (NULL
exposure) are left out, not counted as zero fires.

Two outputs, both with the station as the resampling unit (days of one station are not independent):
  dose-response  PM2.5 (median) by fires within 100 km over the last 48 h (bins 0, 1-9, 10-49, 50-199, 200+), per
                 country and season (burning season Feb-Apr vs the other months); 95 % CI = bootstrap over stations
  within-station  Spearman rho between the day's PM2.5 and its fire count after removing each station-month's mean
                 of both (what is left is day-to-day variation inside a month, so the slow seasonal cycle shared by
                 PM2.5 and fires does not produce the correlation); median over stations and the share of stations
                 with rho > 0; 95 % CI of the median = bootstrap over stations
Not controlled: weather (wind, rain, boundary layer); other sources (traffic, industry); stations with fewer than
MIN_DAYS valid days in a country-season are dropped. The result is an association, not a measured effect, and the
report must say so. Fires seen within 100 km are not necessarily upwind (no wind per station).

Writes reports/platform/s15_dose_response.csv, s15_within_station.csv and s15_summary.json.
Usage: python platform/scenarios/s15_analysis.py [--seed 1] [--boot 1000] [--min-days 20]
"""
import argparse
import importlib.util
import json
import os
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "reports" / "platform"
BINS = [(0, 0, "0"), (1, 9, "1-9"), (10, 49, "10-49"), (50, 199, "50-199"), (200, 10 ** 9, "200+")]
BURN_MONTHS = (2, 3, 4)


def connect():
    spec = importlib.util.spec_from_file_location("s15check", ROOT / "platform" / "scenarios" / "s15_check.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    m.load_env()
    return m.connect(), os.environ["CURATED_BUCKET"]


def load(con, cur: str) -> pd.DataFrame:
    return con.execute(f"""
        SELECT d.country, d.station_id, d.date, d.value AS pm25, f.fires_r50, f.fires_r100, f.frp_r100
        FROM read_parquet('s3://{cur}/views/daily/*/*/*.parquet', hive_partitioning=true) d
        JOIN read_parquet('s3://{cur}/views/fire_exposure/*/*.parquet', hive_partitioning=true) f
          ON f.station_id = d.station_id AND f.date = d.date
        WHERE d.parameter = 'pm25' AND d.value IS NOT NULL AND f.fires_r100 IS NOT NULL
          AND d.value >= 0 AND d.value < 1000""").df()


def label(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["month"] = pd.to_datetime(df["date"]).dt.month
    df["season"] = np.where(df["month"].isin(BURN_MONTHS), "burning (Feb-Apr)", "other months")
    df["bin"] = pd.cut(df["fires_r100"], [-1, 0, 9, 49, 199, 10 ** 9], labels=[b[2] for b in BINS])
    return df


def boot_median(values_by_station: dict, rng: np.random.Generator, n_boot: int) -> tuple[float, float, float]:
    """median of all days; CI by resampling whole stations."""
    ids = list(values_by_station)
    pooled = np.concatenate([values_by_station[i] for i in ids])
    est = float(np.median(pooled))
    meds = []
    for _ in range(n_boot):
        pick = rng.integers(0, len(ids), len(ids))
        meds.append(np.median(np.concatenate([values_by_station[ids[k]] for k in pick])))
    return est, float(np.percentile(meds, 2.5)), float(np.percentile(meds, 97.5))


def dose_response(df: pd.DataFrame, rng, n_boot: int, min_days: int) -> pd.DataFrame:
    rows = []
    for (country, season), g in df.groupby(["country", "season"]):
        keep = g.groupby("station_id").size()
        g = g[g.station_id.isin(keep[keep >= min_days].index)]
        for _, _, name in BINS:
            b = g[g["bin"] == name]
            if b.station_id.nunique() < 5 or len(b) < 30:
                continue
            by = {sid: x.pm25.to_numpy() for sid, x in b.groupby("station_id")}
            est, lo, hi = boot_median(by, rng, n_boot)
            rows.append({"country": country, "season": season, "fires_100km_48h": name, "station_days": len(b),
                         "stations": b.station_id.nunique(), "median_pm25": round(est, 2),
                         "ci_low": round(lo, 2), "ci_high": round(hi, 2)})
    return pd.DataFrame(rows)


def within_station(df: pd.DataFrame, rng, n_boot: int, min_days: int) -> pd.DataFrame:
    df = df.copy()
    df["ym"] = pd.to_datetime(df["date"]).dt.to_period("M")
    df["pm_anom"] = df.pm25 - df.groupby(["station_id", "ym"]).pm25.transform("mean")
    df["fire_anom"] = df.fires_r100 - df.groupby(["station_id", "ym"]).fires_r100.transform("mean")
    rows = []
    for (country, season), g in df.groupby(["country", "season"]):
        rho = {}
        for sid, s in g.groupby("station_id"):
            if len(s) >= min_days and s.fire_anom.std() > 0 and s.pm_anom.std() > 0:
                rho[sid] = s.pm_anom.rank().corr(s.fire_anom.rank())
        if len(rho) < 5:
            continue
        vals = np.array(list(rho.values()))
        boots = [np.median(vals[rng.integers(0, len(vals), len(vals))]) for _ in range(n_boot)]
        rows.append({"country": country, "season": season, "stations": len(vals),
                     "median_rho": round(float(np.median(vals)), 3),
                     "ci_low": round(float(np.percentile(boots, 2.5)), 3),
                     "ci_high": round(float(np.percentile(boots, 97.5)), 3),
                     "share_stations_rho_positive": round(float((vals > 0).mean()), 3)})
    return pd.DataFrame(rows)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--boot", type=int, default=1000)
    p.add_argument("--min-days", type=int, default=20)
    a = p.parse_args()
    rng = np.random.default_rng(a.seed)
    con, cur = connect()
    df = label(load(con, cur))
    OUT.mkdir(parents=True, exist_ok=True)
    dr = dose_response(df, rng, a.boot, a.min_days)
    ws = within_station(df, rng, a.boot, a.min_days)
    dr.to_csv(OUT / "s15_dose_response.csv", index=False)
    ws.to_csv(OUT / "s15_within_station.csv", index=False)
    summary = {"station_days": int(len(df)), "stations": int(df.station_id.nunique()),
               "by_country": df.groupby("country").station_id.nunique().to_dict(),
               "date_range": [str(df.date.min()), str(df.date.max())], "seed": a.seed, "boot": a.boot,
               "min_days": a.min_days}
    (OUT / "s15_summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    print(json.dumps(summary))
    print(dr.to_string(index=False))
    print(ws.to_string(index=False))


if __name__ == "__main__":
    main()
