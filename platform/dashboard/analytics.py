"""PM2.5 overview and trend tables, computed from the batch daily view (and, for fires and the forecast, from
the fire_exposure and ml_predictions views). Plain pandas: the views are small; Spark did the heavy step.
Used by the dashboard (app.py) and by platform/scenarios/trend_analysis.py, so both show the same numbers.

The station set of the archive changes a lot between years, so a country average over "whatever reported"
moves when stations appear or disappear. Trends therefore only compare a station with itself:
  T1 station-month  mean of the valid days of one station in one calendar month; kept with >= MIN_DAYS days
  T2 station test   seasonal Mann-Kendall (Hirsch et al. 1982): only the same calendar month of different years
                    is compared, S and its variance (with ties) are summed over the months; the slope is the
                    median of those pairwise slopes per year. Not corrected for correlation between months
  T3 enough         a station is tested with >= MIN_YEARS years and >= MIN_PAIRS pairs
  T4 year on year   station-month of year Y minus the same station-month of Y - 1; median per country
  T5 few stations   a country-year with < MIN_STATIONS matched stations is shown but not concluded from
"""
import math

import numpy as np
import pandas as pd

MIN_DAYS = 15
MIN_YEARS = 4
MIN_PAIRS = 24
MIN_STATIONS = 10
ALPHA = 0.05
# WHO 2021 guidelines, PM2.5 24-hour interim target 3: one limit for every country and year, so they can be
# compared (= platform/spark/forecast.py LIMIT and platform/spark/alerting.py LIMIT, the Hanoi alerts)
LIMIT = 37.5
# The scope of the reports, the fire view and the forecast (= platform/spark/views.py CORE). The PM2.5 pages of the
# dashboard show more places (ui.py COUNTRIES)
COUNTRIES = ["VN", "LA", "KH", "TH"]
BINS = [0, 15, 25, 37.5, 50, 75, 150, np.inf]  # the WHO 2021 24 h levels 15, 25, 37.5, 50, 75, then 150
BIN_LABELS = ["0-15", "15-25", "25-37.5", "37.5-50", "50-75", "75-150", "150+"]


def valid_days(daily: pd.DataFrame) -> pd.DataFrame:
    """daily view rows of one parameter -> valid days only, with date, year, month."""
    d = daily.dropna(subset=["value"]).copy()
    d["date"] = pd.to_datetime(d["date"])
    d["year"], d["month"] = d.date.dt.year, d.date.dt.month
    return d


def station_months(days: pd.DataFrame, min_days: int = MIN_DAYS) -> pd.DataFrame:
    """T1."""
    m = (days.groupby(["country", "station_id", "year", "month"], as_index=False)
             .agg(value=("value", "mean"), days=("value", "size")))
    return m[m.days >= min_days].reset_index(drop=True)


def seasonal_kendall(one: pd.DataFrame) -> dict:
    """T2 for the station-months of one station: {slope (per year), p (two-sided), pairs}."""
    s, var, slopes = 0.0, 0.0, []
    for _, season in one.groupby("month"):
        season = season.sort_values("year")
        x, y = season["value"].to_numpy(float), season["year"].to_numpy(float)
        n = len(x)
        if n < 2:
            continue
        i, j = np.triu_indices(n, 1)
        diff = x[j] - x[i]
        s += np.sign(diff).sum()
        slopes.extend(diff / (y[j] - y[i]))
        ties = np.unique(x, return_counts=True)[1]
        var += (n * (n - 1) * (2 * n + 5) - (ties * (ties - 1) * (2 * ties + 5)).sum()) / 18
    z = 0.0 if s == 0 or var == 0 else (s - np.sign(s)) / math.sqrt(var)
    return {"slope": float(np.median(slopes)) if slopes else float("nan"),
            "p": math.erfc(abs(z) / math.sqrt(2)), "pairs": len(slopes)}


def station_trends(months: pd.DataFrame, min_years: int = MIN_YEARS, min_pairs: int = MIN_PAIRS) -> pd.DataFrame:
    """T2, T3: one row per tested station."""
    rows = []
    for (country, station), one in months.groupby(["country", "station_id"]):
        years = one.year.nunique()
        if years < min_years:
            continue
        r = seasonal_kendall(one)
        if r["pairs"] >= min_pairs:
            rows.append({"country": country, "station_id": station, "years": years, "months": len(one), **r,
                         "first_year": int(one.year.min()), "last_year": int(one.year.max())})
    return pd.DataFrame(rows, columns=["country", "station_id", "years", "months", "slope", "p", "pairs",
                                       "first_year", "last_year"])


def trend_summary(trends: pd.DataFrame) -> pd.DataFrame:
    """Per country: how many tested stations go down, up or neither, next to what chance alone would give."""
    rows = []
    for country, t in trends.groupby("country"):
        sig = t.p < ALPHA
        down, up = int((sig & (t.slope < 0)).sum()), int((sig & (t.slope > 0)).sum())
        rows.append({"country": country, "stations": len(t), "median_slope": t.slope.median(),
                     "down": down, "up": up, "no_clear_trend": len(t) - down - up,
                     "significant_by_chance": ALPHA * len(t)})
    return pd.DataFrame(rows, columns=["country", "stations", "median_slope", "down", "up", "no_clear_trend",
                                       "significant_by_chance"])


def year_on_year(months: pd.DataFrame) -> pd.DataFrame:
    """T4, T5: per country and year Y, the change against the same station-months of Y - 1."""
    key = ["country", "station_id", "year", "month"]
    before = months[[*key, "value"]].rename(columns={"value": "previous"}).assign(year=lambda x: x.year + 1)
    j = months[[*key, "value"]].merge(before, on=key)
    j["change"] = j["value"] - j["previous"]
    out = j.groupby(["country", "year"], as_index=False).agg(
        median_change=("change", "median"), mean_previous=("previous", "mean"), mean_current=("value", "mean"),
        stations=("station_id", "nunique"), pairs=("change", "size"), months=("month", "nunique"))
    out["enough_stations"] = out.stations >= MIN_STATIONS
    return out


def country_years(days: pd.DataFrame) -> pd.DataFrame:
    """All stations that reported (changing set): mean of valid station-days and share above the limit."""
    d = days.assign(above=days.value > LIMIT)
    return d.groupby(["country", "year"], as_index=False).agg(
        mean_all_stations=("value", "mean"), stations=("station_id", "nunique"), station_days=("value", "size"),
        share_above_limit=("above", "mean"))


def stations_per_month(days: pd.DataFrame) -> pd.DataFrame:
    d = days.assign(month_start=days.date.dt.to_period("M").dt.to_timestamp())
    return d.groupby(["country", "month_start"], as_index=False).agg(stations=("station_id", "nunique"))


def season_profile(months: pd.DataFrame) -> pd.DataFrame:
    """Median over stations of each station's mean for a calendar month (a long record does not weigh more)."""
    per_station = months.groupby(["country", "station_id", "month"], as_index=False)["value"].mean()
    return per_station.groupby(["country", "month"], as_index=False).agg(
        value=("value", "median"), stations=("station_id", "nunique"))


def distribution(days: pd.DataFrame) -> pd.DataFrame:
    """Share of valid station-days per PM2.5 bin (rows: bin, columns: country)."""
    b = pd.cut(days.value, BINS, labels=BIN_LABELS, right=False)
    t = pd.crosstab(b, days.country, normalize="columns")
    return t.reindex(BIN_LABELS, fill_value=0.0)


def top_stations(days: pd.DataFrame, stations: pd.DataFrame, n: int = 15, window_days: int = 365,
                 min_days: int = 180) -> pd.DataFrame:
    """Highest mean over the last window_days of the view; stations with < min_days valid days are left out."""
    recent = days[days.date > days.date.max() - pd.Timedelta(days=window_days)]
    t = recent.groupby("station_id", as_index=False).agg(mean_pm25=("value", "mean"), valid_days=("value", "size"))
    t = t[t.valid_days >= min_days].nlargest(n, "mean_pm25")
    return t.merge(stations[["station_id", "name", "country"]], on="station_id", how="left")[
        ["country", "station_id", "name", "mean_pm25", "valid_days"]]


def fire_months(days: pd.DataFrame, fires: pd.DataFrame) -> pd.DataFrame:
    """Per country and month, over the same station-days: mean PM2.5 and mean fire detections within 100 km."""
    f = fires.assign(date=pd.to_datetime(fires.date))[["station_id", "date", "fires_r100"]].dropna()
    j = days.merge(f, on=["station_id", "date"])
    j["month_start"] = j.date.dt.to_period("M").dt.to_timestamp()
    return j.groupby(["country", "month_start"], as_index=False).agg(pm25=("value", "mean"),
                                                                    fires_r100=("fires_r100", "mean"))


def scores(predictions: pd.DataFrame) -> pd.DataFrame:
    """Forecast test rows -> precision, recall, F1 of the model and of persistence, overall and per country."""
    def one(p: pd.DataFrame, column: str) -> tuple[float, float, float]:
        tp = int(((p[column] == 1) & (p.label == 1)).sum())
        flagged, real = int((p[column] == 1).sum()), int((p.label == 1).sum())
        precision = tp / flagged if flagged else 0.0
        recall = tp / real if real else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        return precision, recall, f1

    rows = []
    for group, p in [("all", predictions), *predictions.groupby("country")]:
        for name, column in (("model", "pred"), ("persistence", "persistence")):
            precision, recall, f1 = one(p, column)
            rows.append({"group": group, "predictor": name, "rows": len(p), "positives": int((p.label == 1).sum()),
                         "precision": precision, "recall": recall, "f1": f1})
    return pd.DataFrame(rows)
