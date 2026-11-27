"""Command line entry point: `aqp <stage> <step>` (installed by `pip install -e .`).

Without installing: `PYTHONPATH=src python -m aqp <stage> <step>`.
Every step takes the data root from --data-dir, else AQP_DATA_DIR, else <repo>/data (config.data_dir).

  aqp ingest    openaq-locations | openaq-archive (--hanoi | <id> ...) | openaq-inventory
                     weather | cams | firms-area | firms-country | era5-blh [--check]
  aqp profile   coverage | capture
  aqp transform build-hourly | qc | daily | weather | fires
  aqp integrate features | features-daily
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
    ("ingest", "weather"): "ingest.weather",
    ("ingest", "cams"): "ingest.cams",
    ("ingest", "firms-area"): "ingest.firms_area",
    ("ingest", "firms-country"): "ingest.firms_country",
    ("ingest", "era5-blh"): "ingest.era5_blh_cds",
    ("profile", "coverage"): "profiling.coverage",
    ("profile", "capture"): "profiling.capture",
    ("transform", "build-hourly"): "transform.build_hourly",
    ("transform", "qc"): "transform.qc",
    ("transform", "daily"): "transform.daily",
    ("transform", "weather"): "transform.weather",
    ("transform", "fires"): "transform.fires",
    ("integrate", "features"): "integrate.features",
    ("integrate", "features-daily"): "integrate.features_daily",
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
