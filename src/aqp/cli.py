"""Command line entry point: `aqp <stage> <step>` (installed by `pip install -e .`).

Without installing: `PYTHONPATH=src python -m aqp <stage> <step>`.
Every step takes the data root from --data-dir, else AQP_DATA_DIR, else <repo>/data (config.data_dir).

  aqp ingest    openaq-locations | openaq-archive (--hanoi | <id> ...) | openaq-inventory
                     weather | cams | cams-eac4 | firms-area | firms-country | era5-blh [--check] | openaq-periods | history
  aqp profile   coverage | capture | matchability | cross-source | timestamps | missingness
  aqp transform build-hourly | qc | daily | weather | fires | history-qc
  aqp integrate features | features-daily | history-features
  aqp analysis  q1 | q2 | q3 | q4 | q6 | q4m-precision | q4m | deweathering | deweathering-eval | all-tests | synthesis | method-check
                activity-check | covid-check | panel-check | multivariate | exceedance-weather
                descriptive | missing-bounds | clean-days-check | night-blh
"""
import argparse
import importlib
import sys

from aqp.config import data_dir

# (stage, step) -> module under aqp; every module exposes run(root, ...)
STEPS = {
    ("ingest", "openaq-locations"): "ingest.openaq_locations",
    ("ingest", "openaq-archive"): "ingest.openaq_archive",
    ("ingest", "openaq-inventory"): "ingest.openaq_inventory",
    ("ingest", "openaq-periods"): "ingest.openaq_periods",
    ("ingest", "history"): "ingest.history",
    ("profile", "timestamps"): "profiling.timestamps",
    ("ingest", "weather"): "ingest.weather",
    ("ingest", "cams"): "ingest.cams",
    ("ingest", "cams-eac4"): "ingest.cams_eac4",
    ("ingest", "firms-area"): "ingest.firms_area",
    ("ingest", "firms-country"): "ingest.firms_country",
    ("ingest", "era5-blh"): "ingest.era5_blh_cds",
    ("profile", "coverage"): "profiling.coverage",
    ("profile", "capture"): "profiling.capture",
    ("profile", "matchability"): "profiling.matchability",
    ("profile", "cross-source"): "profiling.cross_source",
    ("profile", "missingness"): "profiling.missingness",
    ("transform", "build-hourly"): "transform.build_hourly",
    ("transform", "qc"): "transform.qc",
    ("transform", "daily"): "transform.daily",
    ("transform", "weather"): "transform.weather",
    ("transform", "fires"): "transform.fires",
    ("transform", "history-qc"): "transform.history_qc",
    ("integrate", "features"): "integrate.features",
    ("integrate", "features-daily"): "integrate.features_daily",
    ("integrate", "history-features"): "integrate.history_features",
    ("analysis", "q1"): "analysis.q1_cycles",
    ("analysis", "q2"): "analysis.q2_weather",
    ("analysis", "q3"): "analysis.q3_fires",
    ("analysis", "q4"): "analysis.q4_holidays",
    ("analysis", "q4m-precision"): "analysis.q4m_precision",
    ("analysis", "q4m"): "analysis.q4m_tet_years",
    ("analysis", "q6"): "analysis.q6_exceedance",
    ("analysis", "deweathering"): "analysis.deweathering",
    ("analysis", "deweathering-eval"): "analysis.deweathering_eval",
    ("analysis", "all-tests"): "analysis.all_tests",
    ("analysis", "synthesis"): "analysis.synthesis",
    ("analysis", "method-check"): "analysis.method_check",
    ("analysis", "activity-check"): "analysis.activity_check",
    ("analysis", "covid-check"): "analysis.covid_check",
    ("analysis", "panel-check"): "analysis.panel_check",
    ("analysis", "multivariate"): "analysis.multivariate",
    ("analysis", "exceedance-weather"): "analysis.exceedance_weather",
    ("analysis", "descriptive"): "analysis.descriptive",
    ("analysis", "missing-bounds"): "analysis.missing_bounds",
    ("analysis", "clean-days-check"): "analysis.clean_days_check",
    ("analysis", "night-blh"): "analysis.night_blh",
}


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="aqp", description=__doc__.splitlines()[0])
    p.add_argument("--data-dir", help="data root (default: AQP_DATA_DIR or <repo>/data)")
    stages = p.add_subparsers(dest="stage", required=True)
    subs = {}
    for stage, step in STEPS:
        if stage not in subs:
            subs[stage] = stages.add_parser(stage).add_subparsers(dest="step", required=True)
        sp = subs[stage].add_parser(step)
        if step == "openaq-archive":
            sp.add_argument("--hanoi", action="store_true", help="every reference monitor in config.HANOI_BBOX")
            sp.add_argument("ids", nargs="*", type=int, help="OpenAQ location ids")
        if step == "era5-blh":
            sp.add_argument("--check", action="store_true", help="compare with Open-Meteo, download nothing")
    return p


def main(argv: list[str] | None = None) -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    args = parser().parse_args(argv)
    mod = importlib.import_module(f"aqp.{STEPS[(args.stage, args.step)]}")
    root = data_dir(args.data_dir)
    if args.step == "openaq-archive":
        mod.run(root, ids=args.ids, hanoi=args.hanoi)
    elif args.step == "era5-blh":
        mod.run(root, check_only=args.check)
    else:
        mod.run(root)


if __name__ == "__main__":
    main()
