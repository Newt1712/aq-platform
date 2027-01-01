"""platform/dashboard/analytics.py: station trends (T1-T5) and overview tables. Made-up rows, no S3."""
import ast
import importlib.util
import re
import tomllib
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "platform" / "dashboard" / "analytics.py"
if not SCRIPT.exists():
    pytest.skip("platform/ is not part of this image", allow_module_level=True)
spec = importlib.util.spec_from_file_location("dashboard_analytics", SCRIPT)
A = importlib.util.module_from_spec(spec)
spec.loader.exec_module(A)


def months(values: dict, station: int = 1, country: str = "TH") -> pd.DataFrame:
    """{(year, month): value} -> station-months."""
    return pd.DataFrame([{"country": country, "station_id": station, "year": y, "month": m, "value": v, "days": 20}
                         for (y, m), v in values.items()])


def days(start: str, n: int, value: float, station: int = 1, country: str = "TH") -> pd.DataFrame:
    return pd.DataFrame({"country": country, "station_id": station,
                         "date": pd.date_range(start, periods=n).date, "value": value})


def test_station_month_needs_enough_valid_days():
    d = pd.concat([days("2024-01-01", 15, 10.0), days("2024-02-01", 14, 99.0),
                   days("2024-03-01", 20, float("nan"))])
    m = A.station_months(A.valid_days(d))
    assert m[["month", "days"]].values.tolist() == [[1, 15]]


def test_seasonal_kendall_one_season_matches_the_formula():
    r = A.seasonal_kendall(months({(2010 + i, 1): 2.0 * i for i in range(10)}))
    # S = 45, var = 10 * 9 * 25 / 18 = 125, z = 44 / sqrt(125)
    assert r["slope"] == pytest.approx(2.0) and r["pairs"] == 45
    assert r["p"] == pytest.approx(8.303e-05, rel=1e-3)


def test_seasons_are_never_compared_with_each_other():
    # January is always low, July always high, no change between years
    one = months({(y, m): v for y in range(2020, 2026) for m, v in ((1, 10.0), (7, 90.0))})
    r = A.seasonal_kendall(one)
    assert r["slope"] == 0 and r["p"] == 1.0 and r["pairs"] == 30


def test_station_needs_enough_years_and_pairs():
    short = months({(y, m): y - 2000.0 for y in range(2023, 2026) for m in range(1, 13)}, station=1)
    long = months({(y, m): y - 2000.0 for y in range(2021, 2026) for m in range(1, 13)}, station=2)
    t = A.station_trends(pd.concat([short, long]))
    assert t.station_id.tolist() == [2] and t.slope.tolist() == [1.0]
    s = A.trend_summary(t)
    assert s[["up", "down", "no_clear_trend"]].values.tolist() == [[1, 0, 0]]


def test_year_on_year_only_counts_station_months_present_in_both_years():
    a = months({(2024, 1): 10.0, (2025, 1): 16.0, (2025, 2): 500.0}, station=1)
    new = months({(2025, 1): 900.0}, station=2)          # not there in 2024: must not move the change
    y = A.year_on_year(pd.concat([a, new]))
    assert y[["year", "median_change", "stations", "pairs"]].values.tolist() == [[2025, 6.0, 1, 1]]
    assert not y.enough_stations.iloc[0]


def test_country_years_use_one_limit_for_every_year():
    d = A.valid_days(pd.concat([days("2025-12-30", 1, 37.5), days("2025-12-31", 1, 38.0), days("2026-01-01", 1, 38.0)]))
    assert A.country_years(d).share_above_limit.tolist() == [0.5, 1.0]  # equal to the limit is not above it


def test_limit_and_scope_match_the_spark_jobs():
    spark = Path(__file__).resolve().parents[2] / "platform" / "spark"
    assert f"LIMIT, LIMIT_SOURCE = {A.LIMIT}," in (spark / "forecast.py").read_text(encoding="utf-8")
    assert f"LIMIT = {A.LIMIT}  # A3" in (spark / "alerting.py").read_text(encoding="utf-8")
    assert f"({A.LIMIT}, " in (SCRIPT.parent / "ui.py").read_text(encoding="utf-8")  # the top colour step
    core = re.search(r"^CORE = (\(.*?\))", (spark / "views.py").read_text(encoding="utf-8"), re.M)
    assert list(ast.literal_eval(core.group(1))) == A.COUNTRIES


def test_dashboard_places_have_one_checked_colour_each():
    folder = SCRIPT.parent
    ui = {n.targets[0].id: n.value for n in ast.parse((folder / "ui.py").read_text(encoding="utf-8")).body
          if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name)}
    places, series = ast.literal_eval(ui["COUNTRIES"]), ast.literal_eval(ui["SERIES"])
    assert list(places)[:len(A.COUNTRIES)] == A.COUNTRIES and set(ast.literal_eval(ui["PM25_ONLY"])) <= set(places)
    theme = tomllib.loads((folder / ".streamlit" / "config.toml").read_text(encoding="utf-8"))["theme"]
    for mode, colours in series.items():
        assert len(set(colours)) == len(places) and theme[mode]["chartCategoricalColors"] == colours


def test_distribution_shares_sum_to_one():
    d = A.valid_days(pd.concat([days("2024-01-01", 3, 10.0), days("2024-02-01", 1, 200.0, station=2)]))
    t = A.distribution(d)
    assert t.loc["0-15", "TH"] == 0.75 and t.loc["150+", "TH"] == 0.25 and t.TH.sum() == pytest.approx(1.0)


def test_top_stations_drop_short_records():
    d = A.valid_days(pd.concat([days("2025-01-01", 300, 20.0, station=1), days("2025-09-01", 30, 80.0, station=2)]))
    names = pd.DataFrame({"station_id": [1, 2], "name": ["a", "b"], "country": ["TH", "TH"]})
    assert A.top_stations(d, names).station_id.tolist() == [1]


def test_fire_months_join_on_station_and_day():
    d = A.valid_days(days("2024-03-01", 2, 40.0))
    fires = pd.DataFrame({"station_id": [1, 1], "date": pd.date_range("2024-03-01", periods=2).date,
                          "fires_r100": [4.0, np.nan]})          # a satellite outage day is left out
    assert A.fire_months(d, fires)[["pm25", "fires_r100"]].values.tolist() == [[40.0, 4.0]]


def test_scores_of_model_and_persistence():
    p = pd.DataFrame({"country": ["TH"] * 4, "label": [1, 1, 0, 0], "pred": [1, 1, 1, 0],
                      "persistence": [1, 0, 0, 0]})
    s = A.scores(p).set_index(["group", "predictor"])
    assert s.loc[("all", "model"), ["precision", "recall"]].tolist() == [pytest.approx(2 / 3), 1.0]
    assert s.loc[("all", "persistence"), "f1"] == pytest.approx(2 / 3)
