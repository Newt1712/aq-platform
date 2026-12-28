"""Is the exceedance model (forecast.py) really better than persistence on the test set?

Reads the view ml_predictions (test rows of the chosen model; every row also has the persistence forecast) and gives:
  difference  F1(model) - F1(persistence) on the same rows, 95 % CI by bootstrap over stations (the days of one
              station are not independent, so stations are resampled, not days)
  same alarms recall of the model at the probability threshold whose precision is closest to (and not below) that
              of persistence: with as many false alarms per alarm, how many more exceedances are caught. The
              threshold is read off the test set, so this is a description of the trade-off, not a test result
Writes reports/platform/ml_compare.csv (one row per comparison). Independent of Spark (DuckDB + numpy).
Usage: python platform/scenarios/ml_compare.py [--boot 1000] [--seed 1]
"""
import argparse
import csv
import importlib.util
import os
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "reports" / "platform" / "ml_compare.csv"


def connect():
    spec = importlib.util.spec_from_file_location("s15check", ROOT / "platform" / "scenarios" / "s15_check.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    m.load_env()
    return m.connect(), os.environ["CURATED_BUCKET"]


def f1(tp, fp, fn):
    return 2 * tp / (2 * tp + fp + fn) if tp else 0.0


def counts(y, p):
    return np.array([(p & y).sum(), (p & ~y).sum(), (~p & y).sum()])


def main() -> None:
    a = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    a.add_argument("--boot", type=int, default=1000)
    a.add_argument("--seed", type=int, default=1)
    args = a.parse_args()
    con, cur = connect()
    df = con.sql(f"""select station_id, label, persistence, pred, probability, model
                     from read_parquet('s3://{cur}/views/ml_predictions/**/*.parquet', hive_partitioning=true)
                     """).df()
    model = df["model"].iloc[0]
    y, base, pred = df["label"].values == 1, df["persistence"].values == 1, df["pred"].values == 1
    # per-station confusion counts, then bootstrap = resample stations with replacement
    codes, st = np.unique(df["station_id"].values, return_inverse=True)
    per = np.zeros((len(codes), 2, 3))
    for k, p in enumerate((pred, base)):
        for j, mask in enumerate((p & y, p & ~y, ~p & y)):
            per[:, k, j] = np.bincount(st, weights=mask, minlength=len(codes))
    rng = np.random.default_rng(args.seed)
    diffs = []
    for _ in range(args.boot):
        s = per[rng.integers(0, len(codes), len(codes))].sum(axis=0)
        diffs.append(f1(*s[0]) - f1(*s[1]))
    lo, hi = np.percentile(diffs, [2.5, 97.5])
    tot = per.sum(axis=0)
    rows = [{"comparison": "f1_difference", "model": model, "rows": len(df), "stations": len(codes),
             "model_value": round(f1(*tot[0]), 4), "persistence_value": round(f1(*tot[1]), 4),
             "difference": round(f1(*tot[0]) - f1(*tot[1]), 4), "ci95_low": round(lo, 4), "ci95_high": round(hi, 4),
             "threshold": None, "note": f"bootstrap over stations, {args.boot} draws, seed {args.seed}"}]
    tp, fp, fn = counts(y, base)
    base_prec, base_rec = tp / (tp + fp), tp / (tp + fn)
    best = None
    for t in np.round(np.arange(0.05, 0.96, 0.01), 2):
        tp, fp, fn = counts(y, df["probability"].values >= t)
        if tp + fp and tp / (tp + fp) >= base_prec:
            best = (t, tp / (tp + fp), tp / (tp + fn))
            break
    if best:
        rows.append({"comparison": "recall_at_persistence_precision", "model": model, "rows": len(df),
                     "stations": len(codes), "model_value": round(best[2], 4), "persistence_value": round(base_rec, 4),
                     "difference": round(best[2] - base_rec, 4), "ci95_low": None, "ci95_high": None,
                     "threshold": best[0],
                     "note": f"model precision {best[1]:.4f} vs persistence {base_prec:.4f}; threshold read off test"})
    with OUT.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    for r in rows:
        print("ML_COMPARE", r)


if __name__ == "__main__":
    main()
