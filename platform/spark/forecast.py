"""Batch analysis: will tomorrow's daily PM2.5 at a station exceed the 24-hour limit? (Spark MLlib)

Reads   <views>/hourly/          PM2.5 station-hours (views.py)
        <views>/fire_exposure/   fires near each station per local day (fire_exposure.py)
Writes  <views>/ml_predictions/  one row = station x target day of the test period (chosen model), partition country
        <views>/ml_metrics/      one row = model x split x group (all, country, year), partition split
        <views>/ml_features/     one row = model x feature (importance or standardised coefficient), partition model
        --report DIR             the same metrics and features as CSV (ml_metrics.csv, ml_features.csv) and
                                 ml_summary.json (row counts at every step, thresholds, train times, chosen model)

Cleaning (measured on N1, 2026-12-23; since then the views apply the same rules, V9 and V10, so on current views C1
removes nothing and C3 repeats V10: kept so the job does not depend on how old the views are)
  C1 ceiling   an hour >= CEILING µg/m³ is not a measurement: 985 is the out-of-range value of a reference
               monitor, the clusters near 1,670 and 3,333 are saturated low-cost sensors (N1: 4,710 of 9,954,412
               PM2.5 hours). Removed before the day is averaged, so they do not inflate an otherwise valid day
  C2 valid day local day as views V4, valid with >= MIN_HOURS hours left after C1 (= views V5)
  C3 stuck     a day whose hours are all equal is a stuck sensor, not air (N1: 1,229 days, 765 of them at 0)
Problem
  P1 target    day D + 1 ("target day") exceeds if its daily mean > LIMIT = 37.5 µg/m³, the 24-hour interim
               target 3 of the WHO 2021 guidelines (data/external/thresholds.csv). One limit for every country and
               year, so countries can be compared: a national limit such as QCVN 05:2023 only applies in its own
               country (the Hanoi alerts, alerting A3, keep it)
  P2 features  all known at the end of day D: daily means of D, D - 1, D - 2 and the mean of the valid days
               D - 6..D (>= MIN_DAYS_7 of them), each divided by LIMIT ("how close to the limit"); fires within 50 / 100 km and FRP within 100 km
               over the 48 h ending at the end of D (log1p), set to 0 with fire_missing = 1 when the satellite
               delivered nothing (X4: unknown, not "no fire"); month of D + 1 and country, one-hot
  P9 scope     stations of views.CORE only (the countries with fire data; the ones the model is trained on)
  P3 rows      D + 1, D, D - 1 and D - 2 valid, counted in calendar days (a missing day breaks the lags, never
               the previous row)
  P4 split     by target day, never at random. Selection: train <= --select-end, validation up to --train-end.
               Final: train <= --train-end, test after it. All stations of a day are on the same side
  P5 baseline  persistence: tomorrow exceeds iff today's mean > LIMIT, on exactly the same rows
  P6 models    logistic regression (standardised features), random forest, gradient-boosted trees; fixed
               hyperparameters and seeds, no search. Decision threshold on the probability = best F1 on
               validation, applied unchanged on test
  P7 choice    the model with the best validation PR-AUC writes ml_predictions; every model is reported on test
  P8 metrics   precision, recall, F1 of the class "exceeds"; ROC-AUC and PR-AUC for the models; overall, per
               country and per year of the target day
Idempotent: fixed seeds, rebuilt from the views; --verify prints rows and a checksum of ml_predictions.

Usage: spark-submit forecast.py [--views URI] [--select-end 2023-12-31] [--train-end 2024-12-31] [--report DIR]
                                [--verify]
"""
import argparse
import csv
import json
import time
from pathlib import Path

from pyspark.ml import Pipeline
from pyspark.ml.classification import GBTClassifier, LogisticRegression, RandomForestClassifier
from pyspark.ml.evaluation import BinaryClassificationEvaluator
from pyspark.ml.feature import OneHotEncoder, StandardScaler, StringIndexer, VectorAssembler
from pyspark.ml.functions import vector_to_array
from pyspark.sql import DataFrame, SparkSession, Window
from pyspark.sql import functions as F

import normalize as N
import views as V

CEILING = V.CEILING
MIN_HOURS = V.MIN_HOURS
MIN_DAYS_7 = 4
UNITS = "µg/m³"
LIMIT, LIMIT_SOURCE = 37.5, "WHO 2021 AQG, PM2.5 24-hour interim target 3"  # P1
SEED = 42
NUMERIC = ["r_d0", "r_d1", "r_d2", "r_mean7", "log_fires_r50", "log_fires_r100", "log_frp_r100", "fire_missing"]
SPLITS = ("train", "validation", "test")
METRICS_SCHEMA = ("model string, split string, `group` string, rows long, positives long, tp long, fp long, "
                  "fn long, precision double, recall double, f1 double, roc_auc double, pr_auc double")
FEATURES_SCHEMA = "model string, feature string, kind string, value double"


# ---- cleaning: C1-C3 ----
def station_days(hourly: DataFrame) -> DataFrame:
    """Per station and local day: hours, hours kept by C1, their mean, min and max (all days, valid or not)."""
    h = (hourly.where((F.col("parameter") == "pm25") & (F.col("units") == UNITS))
               .withColumn("date", F.to_date(F.from_utc_timestamp("hour_start", V.local_tz())))
               .withColumn("ok", F.col("value") < CEILING))                                        # C1
    kept = F.when(F.col("ok"), F.col("value"))
    return (h.groupBy("country", "station_id", "date")
             .agg(F.count("*").alias("n_all"), F.count(kept).alias("n_hours"),
                  F.avg(kept.cast("decimal(24,6)")).cast("double").alias("pm25"),
                  F.min(kept).alias("lo"), F.max(kept).alias("hi")))


def clean_daily(days: DataFrame) -> DataFrame:
    """C2, C3: the valid days, one row = station x local day with its mean."""
    return (days.where((F.col("n_hours") >= MIN_HOURS) & (F.col("lo") < F.col("hi")))
                .select("country", "station_id", "date", "pm25"))


# ---- problem: P1-P3 ----
def examples(daily: DataFrame, fires: DataFrame) -> DataFrame:
    """P1-P3. daily: clean_daily(); fires: fire_exposure view. One row = station x issue day D (target D + 1)."""
    dn = F.datediff("date", F.lit("1970-01-01"))
    w7 = Window.partitionBy("station_id").orderBy("dn").rangeBetween(-6, 0)
    d = (daily.withColumn("dn", dn)
              .withColumn("mean7", F.avg("pm25").over(w7)).withColumn("n7", F.count("pm25").over(w7)))

    def shifted(k: int, name: str) -> DataFrame:
        """The value of day D - k (k > 0) or D + 1 (k = -1), keyed by D."""
        return d.select("station_id", F.date_add("date", k).alias("date"), F.col("pm25").alias(name))

    x = (d.select("country", "station_id", "date", F.col("pm25").alias("pm25_d0"), "mean7", "n7")
          .join(shifted(-1, "pm25_target"), ["station_id", "date"])
          .join(shifted(1, "pm25_d1"), ["station_id", "date"])
          .join(shifted(2, "pm25_d2"), ["station_id", "date"])
          .where(F.col("n7") >= MIN_DAYS_7))
    f = fires.select("station_id", "date", "fires_r50", "fires_r100", "frp_r100")
    x = x.join(f, ["station_id", "date"], "left")
    target = F.date_add("date", 1)
    lim = F.lit(LIMIT)
    return x.select(
        "country", "station_id", F.col("date").alias("issued"), target.alias("date"), lim.alias("limit"),
        "pm25_target", "pm25_d0",
        (F.col("pm25_target") > lim).cast("double").alias("label"),
        (F.col("pm25_d0") > lim).cast("double").alias("persistence"),                              # P5
        (F.col("pm25_d0") / lim).alias("r_d0"), (F.col("pm25_d1") / lim).alias("r_d1"),
        (F.col("pm25_d2") / lim).alias("r_d2"), (F.col("mean7") / lim).alias("r_mean7"),
        *[F.log1p(F.coalesce(F.col(c).cast("double"), F.lit(0.0))).alias(f"log_{c}")
          for c in ("fires_r50", "fires_r100", "frp_r100")],
        F.col("fires_r100").isNull().cast("double").alias("fire_missing"),
        (F.month(target) - 1).cast("double").alias("month_idx"))


def split(ex: DataFrame, select_end: str, train_end: str) -> dict[str, DataFrame]:
    """P4 (by target day): train <= select_end < validation <= train_end < test."""
    return {"train": ex.where(F.col("date") <= select_end),
            "validation": ex.where((F.col("date") > select_end) & (F.col("date") <= train_end)),
            "test": ex.where(F.col("date") > train_end)}


# ---- models: P6 ----
def classifiers() -> dict:
    return {"logistic_regression": LogisticRegression(featuresCol="scaled", maxIter=100, standardization=False),
            "random_forest": RandomForestClassifier(numTrees=100, maxDepth=8, seed=SEED),
            "gbt": GBTClassifier(maxIter=50, maxDepth=5, stepSize=0.1, seed=SEED)}


def pipeline(clf) -> Pipeline:
    stages = [StringIndexer(inputCol="country", outputCol="country_idx", handleInvalid="keep",
                            stringOrderType="alphabetAsc"),
              OneHotEncoder(inputCols=["country_idx", "month_idx"], outputCols=["country_oh", "month_oh"],
                            handleInvalid="keep"),
              VectorAssembler(inputCols=NUMERIC + ["country_oh", "month_oh"], outputCol="features")]
    if isinstance(clf, LogisticRegression):
        stages.append(StandardScaler(inputCol="features", outputCol="scaled", withMean=False, withStd=True))
    return Pipeline(stages=stages + [clf])


def scored(model, df: DataFrame) -> DataFrame:
    return model.transform(df).withColumn("p", vector_to_array("probability")[1])


def best_threshold(sc: DataFrame) -> tuple[float, float]:
    """P6: the probability threshold (0.05..0.95, step 0.01) with the best F1; ties -> the lowest."""
    grid = sc.sparkSession.range(5, 96).select((F.col("id") / 100).alias("t"))
    c = (sc.select("label", "p").crossJoin(F.broadcast(grid))
           .withColumn("hit", (F.col("p") >= F.col("t")).cast("int"))
           .groupBy("t").agg(F.sum(F.col("hit") * F.col("label")).alias("tp"),
                             F.sum(F.col("hit") * (1 - F.col("label"))).alias("fp"),
                             F.sum((1 - F.col("hit")) * F.col("label")).alias("fn")))
    rows = [(r["t"], f1(r["tp"], r["fp"], r["fn"])) for r in c.collect()]
    t, best = sorted(rows, key=lambda r: (-r[1], r[0]))[0]
    return float(t), best


def f1(tp, fp, fn) -> float:
    return 2 * tp / (2 * tp + fp + fn) if tp else 0.0


# ---- metrics: P8 ----
def confusion(df: DataFrame, pred: str, by: str | None) -> list[dict]:
    """Precision, recall, F1 of label 1 for prediction column `pred`, per value of `by` (None = all rows)."""
    g = F.lit("all") if by is None else F.col(by).cast("string")
    hit, lab = F.col(pred), F.col("label")
    rows = (df.groupBy(g.alias("group"))
              .agg(F.count("*").alias("rows"), F.sum(lab).alias("positives"),
                   F.sum(hit * lab).alias("tp"), F.sum(hit * (1 - lab)).alias("fp"),
                   F.sum((1 - hit) * lab).alias("fn")).collect())
    out = []
    for r in rows:
        tp, fp, fn = int(r["tp"]), int(r["fp"]), int(r["fn"])
        out.append({"group": ("all" if by is None else f"{by}={r['group']}"), "rows": r["rows"],
                    "positives": int(r["positives"]), "tp": tp, "fp": fp, "fn": fn,
                    "precision": round(tp / (tp + fp), 4) if tp + fp else None,
                    "recall": round(tp / (tp + fn), 4) if tp + fn else None, "f1": round(f1(tp, fp, fn), 4)})
    return sorted(out, key=lambda r: r["group"])


def aucs(sc: DataFrame, by: str | None) -> dict[str, dict]:
    """ROC-AUC and PR-AUC per group (None where a group has one class only)."""
    groups = [None] if by is None else [r[0] for r in sc.select(by).distinct().collect()]
    out = {}
    for g in groups:
        part = sc if g is None else sc.where(F.col(by) == g)
        key = "all" if g is None else f"{by}={g}"
        n_pos = part.agg(F.sum("label")).first()[0] or 0
        if n_pos == 0 or n_pos == part.count():
            out[key] = {"roc_auc": None, "pr_auc": None}
            continue
        ev = BinaryClassificationEvaluator(rawPredictionCol="probability", labelCol="label")
        out[key] = {m: round(ev.setMetricName(n).evaluate(part), 4)
                    for m, n in (("roc_auc", "areaUnderROC"), ("pr_auc", "areaUnderPR"))}
    return out


def evaluate(df: DataFrame, model_name: str, split_name: str, pred: str, with_auc: bool) -> list[dict]:
    df = df.withColumn("year", F.year("date"))
    rows = []
    for by in (None, "country", "year"):
        a = aucs(df, by) if with_auc else {}
        for r in confusion(df, pred, by):
            rows.append({"model": model_name, "split": split_name, **r,
                         **a.get(r["group"], {"roc_auc": None, "pr_auc": None})})
    return rows


def feature_weights(model, sample: DataFrame) -> list[dict]:
    """Importance (trees) or standardised coefficient (logistic regression) per named feature."""
    attrs = model.transform(sample.limit(1)).schema["features"].metadata["ml_attr"]["attrs"]
    names = {a["idx"]: a["name"] for kind in attrs.values() for a in kind}
    last = model.stages[-1]
    if hasattr(last, "featureImportances"):
        values, kind = last.featureImportances.toArray(), "importance"
    else:
        values, kind = last.coefficients.toArray(), "coefficient_per_sd"
    return [{"feature": names[i], "kind": kind, "value": round(float(v), 6)} for i, v in enumerate(values)]


# ---- run ----
def fit_and_evaluate(parts: dict[str, DataFrame], models: dict | None = None) -> dict:
    """P4-P8 on prepared splits. Returns metrics, weights, thresholds, train times, choice, test predictions."""
    models = models or classifiers()
    metrics, weights, info = [], [], {}
    for name in SPLITS[1:]:
        metrics += evaluate(parts[name], "persistence", name, "persistence", with_auc=False)
    final_train = parts["train"].unionByName(parts["validation"]).cache()
    best_pr, chosen, chosen_scored = -1.0, None, None
    for name, clf in models.items():
        sel = pipeline(clf.copy()).fit(parts["train"])                    # selection fit: train only
        val = scored(sel, parts["validation"]).cache()
        t, val_f1 = best_threshold(val)
        val = val.withColumn("pred", (F.col("p") >= t).cast("double"))
        metrics += evaluate(val, name, "validation", "pred", with_auc=True)
        val_pr = aucs(val, None)["all"]["pr_auc"] or 0.0
        val.unpersist()
        start = time.perf_counter()
        model = pipeline(clf.copy()).fit(final_train)                      # final fit: train + validation
        seconds = round(time.perf_counter() - start, 1)
        test = scored(model, parts["test"]).withColumn("pred", (F.col("p") >= t).cast("double")).cache()
        metrics += evaluate(test, name, "test", "pred", with_auc=True)
        weights += [{"model": name, **w} for w in feature_weights(model, parts["test"])]
        info[name] = {"threshold": t, "validation_f1": round(val_f1, 4), "validation_pr_auc": val_pr,
                      "train_seconds": seconds}
        if val_pr > best_pr:
            if chosen_scored is not None:
                chosen_scored.unpersist()
            best_pr, chosen, chosen_scored = val_pr, name, test
        else:
            test.unpersist()
    final_train.unpersist()
    predictions = chosen_scored.select(
        "country", "station_id", "date", "issued", "limit", F.col("pm25_target").alias("pm25"),
        F.col("pm25_d0").alias("pm25_issued"), "label", "persistence", F.round("p", 6).alias("probability"),
        "pred", F.lit(chosen).alias("model"))
    return {"metrics": metrics, "weights": weights, "models": info, "chosen": chosen, "predictions": predictions}


def counts(days: DataFrame, ex: DataFrame, parts: dict[str, DataFrame]) -> dict:
    d = days.agg(F.sum("n_all").alias("hours"), F.sum(F.col("n_all") - F.col("n_hours")).alias("hours_c1"),
                 F.count("*").alias("station_days"),
                 F.sum((F.col("n_hours") >= MIN_HOURS).cast("int")).alias("days_c2"),
                 F.sum(((F.col("n_hours") >= MIN_HOURS) & (F.col("lo") >= F.col("hi"))).cast("int"))
                  .alias("days_c3_stuck")).first().asDict()
    d["clean_days"] = d["days_c2"] - d["days_c3_stuck"]
    d["examples"] = ex.count()
    for name, df in parts.items():
        r = df.agg(F.count("*").alias("n"), F.sum("label").alias("pos"), F.min("date").alias("a"),
                   F.max("date").alias("b"), F.count_distinct("station_id").alias("st")).first()
        d[name] = {"rows": r["n"], "positives": int(r["pos"] or 0), "first": str(r["a"]), "last": str(r["b"]),
                   "stations": r["st"]}
    return d


def write_tables(result: dict, spark: SparkSession, views: str) -> None:
    targets = [("ml_predictions", result["predictions"], ["country"], ["station_id", "date"]),
               ("ml_metrics", spark.createDataFrame(result["metrics"], METRICS_SCHEMA), ["split"], ["model", "group"]),
               ("ml_features", spark.createDataFrame(result["weights"], FEATURES_SCHEMA), ["model"], ["feature"])]
    for name, df, parts, order in targets:
        uri = f"{views}/{name}"
        (df.repartition(*parts).sortWithinPartitions(*parts, *order).write.partitionBy(*parts)
           .mode("append" if uri.startswith("s3a://") else "overwrite").parquet(uri))


def write_report(result: dict, summary: dict, report: str) -> None:
    out = Path(report)
    out.mkdir(parents=True, exist_ok=True)
    for name, rows in (("ml_metrics.csv", result["metrics"]), ("ml_features.csv", result["weights"])):
        with (out / name).open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
    (out / "ml_summary.json").write_text(json.dumps(summary, indent=2, default=str) + "\n", encoding="utf-8")


def checksum(df: DataFrame) -> dict:
    h = F.xxhash64(*[F.col(c) for c in sorted(df.columns)]).cast("decimal(38,0)")
    r = df.agg(F.count("*").alias("rows"), F.sum(h).cast("string").alias("checksum")).first()
    return {"rows": r["rows"], "checksum": r["checksum"]}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--views", default=V.VIEWS)
    p.add_argument("--select-end", default="2023-12-31", help="last target day of the selection training set")
    p.add_argument("--train-end", default="2024-12-31", help="last target day of the final training set")
    p.add_argument("--report", help="directory for ml_metrics.csv, ml_features.csv, ml_summary.json")
    p.add_argument("--verify", action="store_true", help="read ml_predictions back: rows and checksum")
    a = p.parse_args()
    spark = N.session("aq-forecast")
    spark.sparkContext.setLogLevel("WARN")
    views = a.views.rstrip("/")
    started = time.perf_counter()
    days = station_days(V.scope(spark.read.parquet(f"{views}/hourly"), V.CORE)).cache()
    ex = examples(clean_daily(days), spark.read.parquet(f"{views}/fire_exposure")).cache()
    parts = split(ex, a.select_end, a.train_end)
    for df in parts.values():
        df.cache()
    summary = {"rules": {"ceiling": CEILING, "min_hours": MIN_HOURS, "min_days_7": MIN_DAYS_7,
                         "limit": LIMIT, "limit_source": LIMIT_SOURCE,
                         "select_end": a.select_end, "train_end": a.train_end, "seed": SEED},
               "counts": counts(days, ex, parts)}
    result = fit_and_evaluate(parts)
    write_tables(result, spark, views)
    summary.update({"models": result["models"], "chosen": result["chosen"],
                    "seconds_total": round(time.perf_counter() - started, 1)})
    if a.verify:
        summary["ml_predictions"] = checksum(spark.read.parquet(f"{views}/ml_predictions"))
    if a.report:
        write_report(result, summary, a.report)
    print("ML_STATS " + json.dumps(summary, default=str))
    spark.stop()


if __name__ == "__main__":
    main()
