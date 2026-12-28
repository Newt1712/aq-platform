"""Where is PM2.5 going, station by station? Runs platform/dashboard/analytics.py on the batch daily view.

Writes reports/platform/
  trend_summary.csv      per country and MIN_DAYS (10, 15, 20: sensitivity): tested stations down / up / neither
  trend_station.csv      one row per tested station (MIN_DAYS 15): years, slope per year, p
  trend_yoy.csv          per country, year and MIN_DAYS: change against the same station-months a year earlier
  overview_country_year.csv  mean over all reporting stations (the set changes) and share of days above
                         analytics.LIMIT (37.5 µg/m³)
  overview_totals.csv    stations and valid station-days per country
  overview_season.csv    per country and calendar month: median over stations of the station's mean
  trend_source_gap.csv   sample of Thai station-days with few hours in 07-12/2023: hours in the view, in our
                         landing bucket and in the public OpenAQ archive (is the gap ours or the source's?)

Usage: python platform/scenarios/trend_analysis.py   (needs .env.r2)
"""
import gzip
import importlib.util
import io
import os
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "reports" / "platform"
GAP_FROM, GAP_TO, GAP_MAX_HOURS, GAP_SAMPLE, SEED = "2023-07-01", "2024-01-01", 8, 15, 42


def module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def pm25_hours(client, bucket: str, key: str) -> int | None:
    """Distinct PM2.5 hours of one archive file (hour = the one containing timestamp - 1 s, views.py V2)."""
    try:
        body = client.get_object(Bucket=bucket, Key=key)["Body"].read()
    except client.exceptions.NoSuchKey:
        return None
    f = pd.read_csv(io.BytesIO(gzip.decompress(body)))
    t = pd.to_datetime(f.loc[f.parameter == "pm25", "datetime"], utc=True) - pd.Timedelta("1s")
    return int(t.dt.floor("h").nunique())


def source_gap(daily: pd.DataFrame) -> pd.DataFrame:
    import boto3
    from botocore import UNSIGNED
    from botocore.config import Config
    lake = boto3.client("s3", endpoint_url=os.environ["S3_ENDPOINT"], region_name=os.environ.get("S3_REGION") or "auto",
                        aws_access_key_id=os.environ["S3_ACCESS_KEY"],
                        aws_secret_access_key=os.environ["S3_SECRET_KEY"])
    public = boto3.client("s3", region_name="us-east-1", config=Config(signature_version=UNSIGNED))
    landing = os.environ.get("LANDING_BUCKET") or "landing"
    date = pd.to_datetime(daily.date)
    pool = daily[(daily.country == "TH") & (date >= GAP_FROM) & (date < GAP_TO) & (daily.n_hours <= GAP_MAX_HOURS)]
    rows = []
    for r in pool.sample(min(GAP_SAMPLE, len(pool)), random_state=SEED).itertuples():
        day = pd.Timestamp(r.date)
        tail = (f"locationid={r.station_id}/year={day.year}/month={day.month:02d}/"
                f"location-{r.station_id}-{day:%Y%m%d}.csv.gz")
        rows.append({"station_id": r.station_id, "date": f"{day:%Y-%m-%d}", "hours_in_view": r.n_hours,
                     "hours_in_landing": pm25_hours(lake, landing, "openaq/" + tail),
                     "hours_in_openaq_archive": pm25_hours(public, "openaq-data-archive", "records/csv.gz/" + tail)})
    return pd.DataFrame(rows).assign(pool_station_days=len(pool))


def main() -> None:
    module("s15check", ROOT / "platform" / "scenarios" / "s15_check.py").load_env()
    data = module("dashboard_data", ROOT / "platform" / "dashboard" / "data.py")  # reads the env at import
    A = module("dashboard_analytics", ROOT / "platform" / "dashboard" / "analytics.py")
    import pyarrow.compute as pc
    daily = data.read_view("daily", ["country", "station_id", "date", "value", "n_hours"],
                           (pc.field("parameter") == "pm25") & pc.field("country").isin(A.COUNTRIES))
    days = A.valid_days(daily)
    summaries, changes = [], []
    for min_days in (10, 15, 20):
        months = A.station_months(days, min_days)
        trends = A.station_trends(months)
        summaries.append(A.trend_summary(trends).assign(min_days=min_days))
        changes.append(A.year_on_year(months).assign(min_days=min_days))
        if min_days == A.MIN_DAYS:
            trends.round(4).to_csv(OUT / "trend_station.csv", index=False)
    pd.concat(summaries).round(4).to_csv(OUT / "trend_summary.csv", index=False)
    pd.concat(changes).round(4).to_csv(OUT / "trend_yoy.csv", index=False)
    A.country_years(days).round(4).to_csv(OUT / "overview_country_year.csv", index=False)
    (days.groupby("country", as_index=False).agg(stations=("station_id", "nunique"), station_days=("value", "size"))
         .to_csv(OUT / "overview_totals.csv", index=False))
    A.season_profile(A.station_months(days)).round(2).to_csv(OUT / "overview_season.csv", index=False)
    source_gap(daily).to_csv(OUT / "trend_source_gap.csv", index=False)
    print(f"valid station-days {len(days)}, stations {days.station_id.nunique()}, "
          f"{days.date.min():%Y-%m-%d} to {days.date.max():%Y-%m-%d}")
    for name in ("trend_summary", "trend_yoy", "overview_country_year", "trend_source_gap"):
        print(f"--- {name}")
        t = pd.read_csv(OUT / f"{name}.csv")
        print((t[t.min_days == A.MIN_DAYS] if "min_days" in t else t).to_string(index=False))


if __name__ == "__main__":
    sys.exit(main())
