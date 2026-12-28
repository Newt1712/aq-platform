"""platform/spark/forecast.py: rules C1-C3, P1-P8 on tiny in-memory data (local Spark).

Runs in the Spark image like test_views.py (skipped elsewhere).
"""
import math
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest

pytest.importorskip("pyspark")
pytest.importorskip("numpy")  # pyspark.ml needs it
from pyspark.ml.classification import GBTClassifier, LogisticRegression, RandomForestClassifier  # noqa: E402
from pyspark.sql import SparkSession  # noqa: E402

for p in (Path(__file__).resolve().parents[2] / "platform" / "spark", Path(__file__).resolve().parents[2]):
    if (p / "forecast.py").exists():
        sys.path.insert(0, str(p))
import forecast as M  # noqa: E402

HOURLY = ("country string, station_id long, parameter string, units string, hour_start timestamp, value double")
DAILY = "country string, station_id long, date date, pm25 double"
FIRES = "station_id long, date date, fires_r50 long, fires_r100 long, frp_r100 double"


@pytest.fixture(scope="module")
def spark():
    s = (SparkSession.builder.master("local[2]").appName("test-forecast")
         .config("spark.sql.session.timeZone", "UTC")
         .config("spark.sql.shuffle.partitions", "4")
         .config("spark.ui.enabled", "false").getOrCreate())
    yield s
    s.stop()


def hours(station, first_utc, values, country="VN", par="pm25"):
    t0 = datetime.fromisoformat(first_utc)
    return [(country, station, par, M.UNITS, t0 + timedelta(hours=i), v) for i, v in enumerate(values)]


def clean(spark, rows):
    return {(r.station_id, str(r.date)): r.pm25 for r in
            M.clean_daily(M.station_days(spark.createDataFrame(rows, HOURLY))).collect()}


def test_c1_ceiling_removed_before_the_day_is_averaged(spark):
    # local day 2024-01-02 (UTC+7) = 2024-01-01 17:00 .. 2024-01-02 16:00 UTC
    ok = hours(1, "2024-01-01 17:00:00", [10.0 + i for i in range(24)])
    mixed = hours(2, "2024-01-01 17:00:00", [20.0] * 10 + [30.0] * 10 + [985.0] * 4)   # 20 hours left
    short = hours(3, "2024-01-01 17:00:00", [20.0] * 9 + [30.0] * 8 + [3333.0] * 7)    # 17 hours left: C2
    got = clean(spark, ok + mixed + short)
    assert got == {(1, "2024-01-02"): pytest.approx(21.5), (2, "2024-01-02"): pytest.approx(25.0)}


def test_c3_stuck_day_and_other_parameters_dropped(spark):
    stuck = hours(1, "2024-01-01 17:00:00", [0.0] * 24)
    flat = hours(2, "2024-01-01 17:00:00", [5.0] * 24)
    pm10 = hours(3, "2024-01-01 17:00:00", [10.0 + i for i in range(24)], par="pm10")
    assert clean(spark, stuck + flat + pm10) == {}


def test_station_days_counts_every_hour(spark):
    rows = hours(1, "2024-01-01 17:00:00", [10.0] * 20 + [990.0] * 4)
    r = M.station_days(spark.createDataFrame(rows, HOURLY)).first()
    assert (r.n_all, r.n_hours, r.lo, r.hi) == (24, 20, 10.0, 10.0)


def daily(spark, station, first, values, country="VN"):
    d0 = date.fromisoformat(first)
    return [(country, station, d0 + timedelta(days=i), v) for i, v in enumerate(values) if v is not None]


def ex(spark, rows, fires=()):
    return M.examples(spark.createDataFrame(rows, DAILY), spark.createDataFrame(list(fires), FIRES))


def test_p1_one_limit_for_every_country_and_year(spark):
    # the QCVN limit changed on 2026-01-01; this one must not. Equal to the limit is not above it
    values = [30.0, 30.0, 30.0, 30.0, 30.0, 37.5, 40.0, 37.5]  # 2025-12-25 .. 2026-01-01
    rows = daily(spark, 1, "2025-12-25", values) + daily(spark, 2, "2025-12-25", values, country="TH")
    got = {(x.country, str(x.date)): x for x in ex(spark, rows).collect()}
    for c in ("VN", "TH"):
        r = got[(c, "2025-12-31")]
        assert (r.limit, r.label, r.persistence) == (37.5, 1.0, 0.0)  # 37.5 -> 40
        assert r.r_d0 == pytest.approx(1.0) and r.r_d1 == pytest.approx(30 / 37.5)
        r = got[(c, "2026-01-01")]
        assert (r.limit, r.label, r.persistence) == (37.5, 0.0, 1.0)  # 40 -> 37.5


def test_p3_lags_are_calendar_days(spark):
    # days 1..10, day 5 missing: no row may use day 5 as target, D, D-1 or D-2
    vals = [10.0, 11.0, 12.0, 13.0, None, 15.0, 16.0, 17.0, 18.0, 19.0]
    got = sorted(str(r.date) for r in ex(spark, daily(spark, 1, "2024-03-01", vals)).collect())
    # target 03-04: D = 03-03 has only 3 valid days in D-6..D (< 4); 03-05 is missing; 03-06..03-08 would use
    # day 5 as D, D-1 or D-2; 03-09: D = 03-08, D-1 = 03-07, D-2 = 03-06, 6 valid days (2, 3, 4, 6, 7, 8)
    assert got == ["2024-03-09", "2024-03-10"]
    r = {str(x.date): x for x in ex(spark, daily(spark, 1, "2024-03-01", vals)).collect()}["2024-03-09"]
    assert r.r_mean7 == pytest.approx((11 + 12 + 13 + 15 + 16 + 17) / 6 / M.LIMIT)


def test_p2_fire_features_missing_is_flagged_not_zero_fires(spark):
    rows = daily(spark, 1, "2024-03-01", [10.0] * 8)
    fires = [(1, date(2024, 3, 6), 3, 9, 20.0), (1, date(2024, 3, 7), None, None, None)]
    r = {str(x.issued): x for x in ex(spark, rows, fires).collect()}
    assert r["2024-03-06"].log_fires_r100 == pytest.approx(math.log1p(9)) and r["2024-03-06"].fire_missing == 0
    assert r["2024-03-07"].log_fires_r100 == 0 and r["2024-03-07"].fire_missing == 1
    assert r["2024-03-05"].fire_missing == 1                 # no fire_exposure row at all: unknown too
    assert r["2024-03-06"].month_idx == 2.0                  # March, of the target day


def test_p4_split_by_target_day_without_overlap(spark):
    rows = daily(spark, 1, "2023-12-20", [10.0] * 400)
    parts = M.split(ex(spark, rows), "2023-12-31", "2024-12-31")
    rng = {k: (str(v.agg({"date": "min"}).first()[0]), str(v.agg({"date": "max"}).first()[0]))
           for k, v in parts.items()}
    assert rng["train"][1] <= "2023-12-31" < rng["validation"][0]
    assert rng["validation"][1] == "2024-12-31" and rng["test"][0] == "2025-01-01"
    assert sum(v.count() for v in parts.values()) == ex(spark, rows).count()


def test_p8_confusion_counts(spark):
    df = spark.createDataFrame([(1.0, 1.0, "VN"), (1.0, 0.0, "VN"), (0.0, 1.0, "TH"), (0.0, 0.0, "TH"),
                                (1.0, 1.0, "TH")], "label double, pred double, country string")
    allr = M.confusion(df, "pred", None)[0]
    assert (allr["tp"], allr["fp"], allr["fn"], allr["positives"]) == (2, 1, 1, 3)
    assert allr["precision"] == pytest.approx(2 / 3, abs=1e-4) and allr["f1"] == pytest.approx(2 / 3, abs=1e-4)
    th = {r["group"]: r for r in M.confusion(df, "pred", "country")}["country=TH"]
    assert (th["tp"], th["fp"], th["fn"], th["precision"], th["recall"]) == (1, 1, 0, 0.5, 1.0)


def test_p6_best_threshold_maximises_f1(spark):
    df = spark.createDataFrame([(1.0, 0.9), (1.0, 0.7), (0.0, 0.6), (0.0, 0.2), (1.0, 0.3)], "label double, p double")
    t, best = M.best_threshold(df)
    # t <= 0.20: 3 tp, 2 fp (F1 0.75); 0.21..0.30: 3 tp, 1 fp (0.857, best); 0.31..0.60: 2 tp, 1 fp, 1 fn
    # (0.667); 0.61..0.70: 2 tp, 1 fn (0.8). Ties go to the lowest threshold
    assert (t, round(best, 4)) == (0.21, 0.8571)


def synthetic(spark):
    """Two stations, 2021-2025; tomorrow is high when today is high (a strong, learnable signal)."""
    import random
    rnd = random.Random(1)
    rows = []
    for st, country in ((1, "TH"), (2, "VN")):
        v, d0 = 30.0, date(2021, 1, 1)
        for i in range(5 * 365):
            v = max(2.0, 0.8 * v + 0.2 * 35 + rnd.gauss(0, 12))
            rows.append((country, st, d0 + timedelta(days=i), v))
    return spark.createDataFrame(rows, DAILY)


def test_fit_and_evaluate_end_to_end_small_models(spark):
    e = M.examples(synthetic(spark), spark.createDataFrame([], FIRES))
    parts = M.split(e, "2023-12-31", "2024-12-31")
    models = {"logistic_regression": LogisticRegression(featuresCol="scaled", maxIter=20, standardization=False),
              "random_forest": RandomForestClassifier(numTrees=5, maxDepth=3, seed=1),
              "gbt": GBTClassifier(maxIter=3, maxDepth=2, seed=1)}
    r = M.fit_and_evaluate(parts, models)
    assert r["chosen"] in models
    keys = {(m["model"], m["split"], m["group"]) for m in r["metrics"]}
    for name in [*models, "persistence"]:
        assert (name, "test", "all") in keys and (name, "test", "country=VN") in keys
        assert (name, "test", "year=2025") in keys
    test_all = {m["model"]: m for m in r["metrics"] if m["split"] == "test" and m["group"] == "all"}
    assert test_all["persistence"]["roc_auc"] is None and 0.5 < test_all["logistic_regression"]["roc_auc"] <= 1
    assert len({m["rows"] for m in test_all.values()}) == 1   # P5: every model on the same rows
    feats = {w["feature"] for w in r["weights"] if w["model"] == "logistic_regression"}
    assert {"r_d0", "fire_missing"} <= feats and any(f.startswith("country_oh") for f in feats)
    pred = r["predictions"]
    assert pred.where("date <= '2024-12-31'").count() == 0
    assert pred.count() == test_all["persistence"]["rows"]
    assert pred.agg({"probability": "min"}).first()[0] >= 0 and pred.agg({"probability": "max"}).first()[0] <= 1
