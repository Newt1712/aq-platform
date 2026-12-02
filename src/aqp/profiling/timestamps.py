"""Is the time label of every record what rule B6 assumes? Record by record, against the OpenAQ API.

Reads   <data>/raw/openaq/                            the archive files
        <data>/raw/openaq_api_periods/ and full/      what the API says about the same records
        <data>/external/openaq_time_convention.csv    the declared exceptions to "the stamp is the end"
        <data>/interim/stations.csv                   the stations that must be covered
Writes  reports/timestamp_check.csv                   one row per station x month: records by class
        reports/figures/timestamp_convention.png      the same, embassy against network (needs matplotlib)
No network: it compares files already on disk, so it can be rerun at any time.

Rules
  T1 class     a PM2.5 record with stamp t and value v is "end" if the API has a period that ENDS at t with v
               (within TOLERANCE) and none that STARTS at t with v, "start" for the reverse, "both" if both
               match (equal neighbours: proves nothing), "no_match" otherwise. "No data" codes (value <= -50)
               are not compared: the API does not return them. Only stamps inside
               the study window are compared.
  T2 declared  "start" for the records listed in openaq_time_convention.csv, else "end"
  T3 gate      the run FAILS (exit code 1) if any record's class is the opposite of its declared label
               (tolerance: none), or a station of the pipeline has no record whose class confirms its label

CLI: aqp ingest openaq-periods, then aqp profile timestamps
"""
import json
from pathlib import Path

import pandas as pd

from aqp.config import REPORTS_DIR, STUDY_END, STUDY_START
from aqp.ingest.openaq_periods import pm25_records, station_ids
from aqp.transform.build_hourly import SENTINEL_MAX, start_labelled

TOLERANCE = 1e-3
CLASSES = ("end", "start", "both", "no_match")


def api_periods(answers: list) -> tuple:
    """answers: `results` lists of the API. -> (value by period end, value by period start)."""
    ends, starts = {}, {}
    for results in answers:
        for m in results:
            ends[pd.Timestamp(m["period"]["datetimeTo"]["utc"])] = m["value"]
            starts[pd.Timestamp(m["period"]["datetimeFrom"]["utc"])] = m["value"]
    return ends, starts


def classify(records: pd.DataFrame, ends: dict, starts: dict) -> pd.Series:
    """T1. records: utc (archive stamp), value."""
    def one(t, v):
        e, s = ends.get(t), starts.get(t)
        is_end = e is not None and abs(e - v) <= TOLERANCE
        is_start = s is not None and abs(s - v) <= TOLERANCE
        return "both" if is_end and is_start else "end" if is_end else "start" if is_start else "no_match"

    return pd.Series([one(t, v) for t, v in zip(records.utc, records.value)], index=records.index, dtype="object")


def sampled_records(root: Path) -> tuple:
    """Archive PM2.5 records covered by an API answer on disk, with their class."""
    base = root / "raw" / "openaq_api_periods"
    answers = {}
    for path in sorted([*base.glob("location-*.json"), *base.glob("full/location-*.json")]):
        parts = path.stem.split("-")
        key = (int(parts[1]), int(parts[3] if path.parent == base else parts[2]))
        files, results = answers.setdefault(key, (set(), []))
        results.append(json.loads(path.read_text(encoding="utf-8"))["results"])
        files.add(parts[2] if path.parent == base else None)  # None: the whole history was downloaded
    frames = []
    for (station, sensor), (days, results) in answers.items():
        archive = []
        for f in sorted((root / "raw" / "openaq" / f"locationid={station}").rglob("*.csv.gz")):
            if None in days or f.name.rsplit("-", 1)[1].split(".")[0] in days:
                archive += [r for r in pm25_records(f) if int(r["sensors_id"]) == sensor]
        d = pd.DataFrame({"location_id": station, "sensors_id": sensor,
                          "utc": pd.to_datetime([r["datetime"] for r in archive], utc=True),
                          "value": pd.to_numeric([r["value"] for r in archive])})
        inside = (d.utc >= STUDY_START.tz_convert("UTC")) & (d.utc <= STUDY_END.tz_convert("UTC"))  # stamps
        d = d[(d.value > SENTINEL_MAX) & inside].drop_duplicates(["utc"])  # outside: no evidence was asked for
        d["cls"] = classify(d, *api_periods(results))
        frames.append(d)
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


def judge(records: pd.DataFrame, convention: pd.DataFrame) -> pd.DataFrame:
    """T2: add the declared label and whether the record contradicts it."""
    out = records.copy()
    out["declared"] = start_labelled(out, convention).map({True: "start", False: "end"})
    out["contradicts"] = out.cls == out.declared.map({"start": "end", "end": "start"})
    return out


def summary(judged: pd.DataFrame) -> pd.DataFrame:
    keys = [judged.location_id, judged.utc.dt.strftime("%Y-%m").rename("month"), judged.declared]
    t = judged.groupby(keys).cls.value_counts().unstack(fill_value=0)
    for c in CLASSES:
        if c not in t:
            t[c] = 0
    t = t[list(CLASSES)]
    t["contradictions"] = judged.groupby(keys).contradicts.sum()
    return t.reset_index().rename_axis(columns=None)


def problems(judged: pd.DataFrame, stations: list) -> list:
    """T3."""
    if judged.empty:
        return ["no evidence on disk: run `aqp ingest openaq-periods`"]
    out = []
    bad = judged[judged.contradicts]
    if len(bad):
        where = bad.groupby("location_id").utc.agg(["size", "min", "max"])
        out.append(f"{len(bad)} records contradict their declared time label:\n{where.to_string()}")
    confirmed = set(judged[judged.cls == judged.declared].location_id)
    unproven = sorted(set(stations) - confirmed)
    if unproven:
        out.append(f"stations without any record confirming their time label: {unproven}")
    return out


def figure(table: pd.DataFrame, path: Path) -> None:
    try:
        import matplotlib
    except ImportError:
        print('figure skipped: matplotlib is not installed (pip install -e ".[analysis]")')
        return
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    surface, ink, ink2 = "#fcfcfb", "#0b0b0b", "#52514e"
    plt.rcParams.update({"figure.facecolor": surface, "axes.facecolor": surface, "savefig.facecolor": surface,
                         "font.family": ["Segoe UI", "DejaVu Sans"], "text.color": ink, "axes.labelcolor": ink2,
                         "xtick.color": ink2, "ytick.color": ink2, "axes.edgecolor": "#c3c2b7",
                         "axes.spines.top": False, "axes.spines.right": False})
    months = [f"{d:%Y-%m}" for d in pd.date_range(table.month.min() + "-01", table.month.max() + "-01", freq="MS")]
    groups = {"Trạm Đại sứ quán Mỹ (7441)": table.location_id == 7441,
              "37 trạm mạng Hà Nội (gộp)": table.location_id != 7441}
    fig, axes = plt.subplots(2, 1, figsize=(11, 5.4), sharex=True, sharey=True)
    for ax, (title, mask) in zip(axes, groups.items()):
        g = table[mask].groupby("month")[["end", "start"]].sum().reindex(months)
        told = g.sum(axis=1)  # "both" and "no_match" cannot tell the two apart and are left out
        x = range(len(months))
        for column, color, label, bottom in (("end", "#2a78d6", "mốc = cuối giờ đo", 0),
                                              ("start", "#eb6834", "mốc = đầu giờ đo", g["end"] / told)):
            ax.bar(x, g[column] / told, bottom=bottom, width=0.82, color=color, label=label,
                   edgecolor=surface, linewidth=1)
        ax.set_title(title, loc="left", fontsize=11)
        ax.set_ylim(0, 1)
        ax.set_yticks([0, 0.5, 1], ["0 %", "50 %", "100 %"])
    ticks = [i for i, m in enumerate(months) if m[5:] in ("01", "04", "07", "10")]
    axes[1].set_xticks(ticks, [f"{int(months[i][5:])}/{months[i][2:4]}" for i in ticks])
    axes[0].legend(frameon=False, ncols=2, loc="lower left", bbox_to_anchor=(0.45, 1.0), fontsize=9)
    fig.suptitle("Mốc thời gian trong kho OpenAQ nghĩa là gì? Đối chiếu từng bản ghi với API (PM2.5)", x=0.01,
                 ha="left", fontsize=13)
    fig.text(0.01, 0.005, "Tỷ lệ trên các bản ghi phân biệt được hai cách hiểu. Ô trống: tháng không có mẫu.",
             fontsize=8, color=ink2)
    fig.tight_layout(rect=(0, 0.02, 1, 1))
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=150)
    plt.close(fig)


def run(root: Path) -> None:
    records = sampled_records(root)
    if records.empty:
        raise SystemExit(problems(records, [])[0])
    convention = pd.read_csv(root / "external" / "openaq_time_convention.csv")
    judged = judge(records, convention)
    table = summary(judged)
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    table.to_csv(REPORTS_DIR / "timestamp_check.csv", index=False, lineterminator="\n")
    figure(table, REPORTS_DIR / "figures" / "timestamp_convention.png")
    for name, g in judged.groupby(judged.location_id.eq(7441).map({True: "embassy", False: "network"})):
        print(f"{name}: {g.location_id.nunique()} stations, {len(g):,} records, by declared label and class:")
        print(pd.crosstab(g.declared, g.cls).to_string())
    bad = problems(judged, station_ids(root))
    if bad:
        raise SystemExit("\n".join(bad))
    print(f"all {len(station_ids(root))} stations: no record contradicts its declared time label")
