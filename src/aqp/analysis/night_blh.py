"""NB: the night-time boundary layer (0-6 h) next to the daytime one (9-17 h) used so far.

Made AFTER every result; it changes no registered verdict of Q2 and adds no row to all_tests.
Method fixed in docs/problem.md 2.1 ("NB") before any number below was computed in the pipeline.

Reads   <data>/processed/{daily, weather_hourly, features_daily}.parquet, reports/weather_groups.csv
        the embassy days of q4m_tet_years.load and deweathering.load (other years, same ERA5 cell)
Writes  reports/night_blh/{spearman, regression, vif, local_share, q2_contrast, q2_by_season, cells,
        other_years, stability, recommend}.csv, reports/night_blh.md

Rules
  N0 variables  blh_night = mean boundary-layer height over local hours 0-6 (all 7 needed); blh_24h = mean
                of 24 hours (all needed); central ERA5 cell as Q2. blhn_m2: 1 = <= the season median of
                blh_night over the main-period days, 2 = above.
  N1 spearman   per season and whole year: ln PM2.5 with blh_night, blh_day, blh_24h; blh_day with blh_night.
  N2 regress    as MV V3: (a) + ln blh_night next to ln blh_day; (b) ln blh_night instead of ln blh_day;
                (c) ln(wind x blh_24h) as ventilation; the local share -b of (c) with MV's corrected reading.
  N3 Q2 side    Q2 rule K3 with bad = wind <= median and blh_night <= median, good = both above.
  N4 EX         EX cells season x wind x blh_night, checked on the embassy's other years (Spearman rho >= 0.7).
  N5 recommend  per season, the cells with the highest and the lowest share above 50 (cells >= 10 days).
  N6 dry days   added after N3 (docs/problem.md 2.1, NB, N6): N3 on days with rain < 1 mm only, same groups
                and rule K3; a season below the K3 minimum stays out and is listed, never filled in. The report
                also prints the share of rainy days in each group for N3, N6 and the registered Q2 contrast.

CLI: aqp analysis night-blh
"""
from contextlib import contextmanager
from pathlib import Path

import numpy as np
import pandas as pd

from aqp.analysis import deweathering as DW
from aqp.analysis import exceedance_weather as EX
from aqp.analysis import multivariate as MV
from aqp.analysis import q1_cycles as Q1
from aqp.analysis import q2_weather as Q2
from aqp.analysis import q4m_tet_years as Q4M
from aqp.analysis.stats import REPS
from aqp.config import HANOI_CENTER, REPORTS_DIR, TZ

NIGHT_HOURS = range(0, 7)
SEASONS = MV.SEASONS
DEFINITION = "wind_blhnight_2groups"
DRY = DEFINITION + "_dry"
OUT = "night_blh"
LIMIT = "thời tiết đã đo của chính ngày đó, không phải dự báo"


def night_and_24h(hourly: pd.DataFrame) -> pd.DataFrame:
    """N0: blh_night and blh_24h per local date for the ERA5 cell nearest the centre (as q1_extras.city_weather)."""
    cells = hourly[["location_id", "grid_lat", "grid_lon"]].drop_duplicates("location_id")
    distance = (cells.grid_lat - HANOI_CENTER[0]) ** 2 + (cells.grid_lon - HANOI_CENTER[1]) ** 2
    station = cells.loc[distance.idxmin(), "location_id"]
    h = hourly[hourly.location_id == station]
    local = pd.to_datetime(h.utc, utc=True).dt.tz_convert(TZ).dt.tz_localize(None)
    f = pd.DataFrame({"date": local.dt.normalize().to_numpy(), "hour": local.dt.hour.to_numpy(),
                      "blh": h.boundary_layer_height.to_numpy()})
    night = f[f.hour.isin(NIGHT_HOURS)].groupby("date").blh.agg(["mean", "count"])
    full = f.groupby("date").blh.agg(["mean", "count"])
    return pd.DataFrame({"blh_night": night["mean"].where(night["count"] == len(NIGHT_HOURS)),
                         "blh_24h": full["mean"].where(full["count"] == 24)})


def season_medians(w: pd.DataFrame) -> pd.Series:
    return w.groupby("season").blh_night.median()


def with_night(weather: pd.DataFrame, extra: pd.DataFrame) -> tuple:
    """Main-period weather days + blh_night, blh_24h, blhn_m2; and the season medians used for the groups."""
    w = weather.join(extra.reindex(weather.index))
    med = season_medians(w)
    w["blhn_m2"] = np.where(w.blh_night.isna(), np.nan, 1 + (w.blh_night > w.season.map(med)).astype(int))
    return w, med


# ---- N1 ------------------------------------------------------------------------------------------------
PAIRS = (("y", "blh_night"), ("y", "blh_day"), ("y", "blh_24h"), ("blh_day", "blh_night"))


def spearman(d: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for season in ("all", *SEASONS):
        s = d if season == "all" else d[d.season == season]
        for a, b in PAIRS:
            ok = s[a].notna() & s[b].notna()
            rows.append({"season": season, "a": a, "b": b, "rho": s.loc[ok, a].corr(s.loc[ok, b], method="spearman"),
                         "n": int(ok.sum())})
    return pd.DataFrame(rows)


# ---- N2 ------------------------------------------------------------------------------------------------
def regressions(d: pd.DataFrame, reps: int = REPS) -> tuple:
    d = d.assign(ventilation_24h=d.wind_speed * d.blh_24h)
    regs, vifs = [], []
    for kw in ({"blh": ("blh_day", "blh_night"), "model": "wind_day_and_night_blh"},
               {"blh": ("blh_night",), "model": "wind_and_night_blh"},
               {"pooled_ventilation": True, "vent": "ventilation_24h", "model": "ventilation_24h"}):
        r, v = MV.regression(d, reps=reps, **kw)
        regs.append(r)
        vifs.append(v)
    return pd.concat(regs, ignore_index=True), pd.concat(vifs, ignore_index=True)


# ---- N3 ------------------------------------------------------------------------------------------------
@contextmanager
def _definition():
    """Q2.contrast reads its groups from Q2.DEFINITIONS: add the NB groups only while computing, then remove
    them, so that Q2's own list (checked by its tests and counts) never holds a definition it does not know."""
    added = DEFINITION not in Q2.DEFINITIONS
    if added:
        Q2.DEFINITIONS[DEFINITION] = (lambda d: (d.wind_m2 == 1) & (d.blhn_m2 == 1),
                                      lambda d: (d.wind_m2 == 2) & (d.blhn_m2 == 2))
    try:
        yield
    finally:
        if added:
            Q2.DEFINITIONS.pop(DEFINITION, None)


def q2_side(w: pd.DataFrame, city: pd.Series, reps: int = REPS) -> tuple:
    with _definition():
        return Q2.contrast(w, city, DEFINITION, reps=reps)


def q2_dry(w: pd.DataFrame, city: pd.Series, reps: int = REPS) -> tuple:
    """N6: N3 on dry days only (rain < 1 mm). No season reaching the K3 minimum -> an empty row, not an error."""
    dry = w[~w.rain_1mm.astype(bool)]
    try:
        with _definition():
            total, by_season = Q2.contrast(dry, city, DEFINITION, reps=reps)
    except SystemExit:
        total = {"contrast": DEFINITION, "percent": np.nan, "ci_low": np.nan, "ci_high": np.nan, "seasons": "",
                 "bad_days": 0, "good_days": 0, "empty_replicates": 0, "verdict": "no season reaches the minimum"}
        by_season = pd.DataFrame(columns=["season", "contrast"])
    return {**total, "contrast": DRY}, by_season.assign(contrast=DRY)


# ---- N4 ------------------------------------------------------------------------------------------------
def other_years(root: Path, med: pd.Series) -> pd.DataFrame:
    """Embassy days outside the main period with blh_night of the same ERA5 cell and the main-period medians."""
    days = EX.other_year_days(Q4M.load(root))
    night = DW.load(root).blh_night
    d = days.join(night.rename("blh_night"))
    d["blhn_m2"] = np.where(d.blh_night.isna(), np.nan, 1 + (d.blh_night > d.season.map(med)).astype(int))
    return d.dropna(subset=["blhn_m2"])


def recommend(cells: pd.DataFrame, other: pd.DataFrame) -> pd.DataFrame:
    """N5."""
    rows = []
    net = cells[(cells.source == "hanoi_network") & (cells.days >= EX.MIN_DAYS)]
    key = ["season", "wind_m2", "blhn_m2"]
    oth = other.set_index(key)
    for season in SEASONS:
        s = net[net.season == season]
        if s.empty:
            continue
        top, low = s.loc[s.share_above_50.idxmax()], s.loc[s.share_above_50.idxmin()]
        picks = [("all cells equal", top)] if top.share_above_50 == low.share_above_50 else             [("highest", top), ("lowest", low)]
        for tag, r in picks:
            k = (season, r.wind_m2, r.blhn_m2)
            o = oth.loc[k] if k in oth.index else None
            rows.append({"season": season, "cell": tag, "wind": "yếu" if r.wind_m2 == "1" else "mạnh",
                         "night_blh": "thấp" if r.blhn_m2 == "1" else "cao", "days": int(r.days),
                         "share_above_50": r.share_above_50, "ci_low_50": r.ci_low_50, "ci_high_50": r.ci_high_50,
                         "other_years_days": np.nan if o is None else int(o.days),
                         "other_years_share_above_50": np.nan if o is None else o.share_above_50, "limit": LIMIT})
    return pd.DataFrame(rows)


def analyse(daily: pd.DataFrame, weather: pd.DataFrame, extra: pd.DataFrame, fires: pd.DataFrame,
            other: pd.DataFrame | None, reps: int = REPS) -> dict:
    w, med = with_night(weather, extra)
    out = {k: [] for k in ("spearman", "regression", "vif", "q2_contrast", "q2_by_season", "cells")}
    for source in Q1.MIN_STATIONS:
        d = MV.city_days(daily, w, fires, source)
        out["spearman"].append(spearman(d).assign(source=source))
        r, v = regressions(d, reps)
        out["regression"].append(r.assign(source=source))
        out["vif"].append(v.assign(source=source))
        city = Q1.city_daily(daily, source)
        total, by_season = q2_side(w, city, reps)
        dry_total, dry_by_season = q2_dry(w, city, reps)
        out["q2_contrast"].append(pd.DataFrame([total, dry_total]).assign(source=source))
        out["q2_by_season"].append(pd.concat([by_season, dry_by_season], ignore_index=True).assign(source=source))
        ex = w.assign(value=Q1.city_daily(daily, source).reindex(w.index))
        out["cells"].append(EX.cell_table(ex, keys=("wind_m2", "blhn_m2"), reps=reps).assign(source=source))
    res = {k: pd.concat(v, ignore_index=True) for k, v in out.items()}
    res["local_share"] = MV.local_share(res["regression"])
    res["medians"] = med.rename("blh_night_median").reset_index()
    if other is not None:
        o = EX.cell_table(other, keys=("wind_m2", "blhn_m2"), with_ci=False).assign(source="us_embassy_other_years")
        emb = res["cells"][res["cells"].source == "us_embassy"]
        rename = {"blhn_m2": "blh_m2"}
        res["other_years"] = o
        res["stability"] = pd.DataFrame([{"source": "us_embassy",
                                          **EX.stability(emb.rename(columns=rename), o.rename(columns=rename))}])
        res["recommend"] = recommend(res["cells"], o)
    return res


# ---- report --------------------------------------------------------------------------------------------
def _table(df: pd.DataFrame) -> str:
    def cell(v):
        return "—" if pd.isna(v) else f"{v:.2f}" if isinstance(v, float) else str(v)
    rows = [" | ".join(map(str, df.columns)), " | ".join("---" for _ in df.columns)]
    rows += [" | ".join(cell(v) for v in r) for r in df.itertuples(index=False)]
    return "\n".join(f"| {r} |" for r in rows)


RAIN_COLUMNS = ["source", "contrast", "season", "bad_days", "good_days", "rain_share_bad", "rain_share_good",
                "enough", "percent"]


def rain_table(by_season: pd.DataFrame, registered: pd.DataFrame | None) -> pd.DataFrame:
    """N6: share of rainy days (rain >= 1 mm) in the bad and good groups, per season and comparison."""
    parts = [by_season]
    if registered is not None and len(registered):
        parts.insert(0, registered)
    t = pd.concat(parts, ignore_index=True)
    return t[[c for c in RAIN_COLUMNS if c in t.columns]]


def report(res: dict, registered: pd.DataFrame | None = None) -> str:
    sp = res["spearman"]
    net = sp[sp.source == "hanoi_network"]
    wide = net.assign(pair=net.a + " ~ " + net.b).pivot(index="pair", columns="season", values="rho")
    wide = wide[["all", *SEASONS]].reset_index()
    reg = res["regression"][["source", "model", "term", "pct", "pct_ci_low", "pct_ci_high", "r2", "days"]]
    reg = reg[~reg.term.str.startswith(("season_", "wind_"))]
    q2 = res["q2_contrast"][["source", "contrast", "percent", "ci_low", "ci_high", "seasons", "bad_days",
                             "good_days", "verdict"]]
    show = ["source", "season", "wind_m2", "blhn_m2", "days", "share_above_50", "ci_low_50", "ci_high_50",
            "ratio_50", "share_above_75"]
    return f"""# NB: lớp biên ban đêm

> File **sinh tự động** bởi `src/aqp/analysis/night_blh.py`; đừng sửa tay. Cách tính chốt trong `docs/problem.md` mục 2.1 ("NB") trước khi tính trong pipeline. Làm **sau** mọi kết quả: không đổi phán quyết đã đăng ký của Q2, không vào `all_tests`.

`blh_night`: trung bình độ cao lớp biên 0–6 giờ; `blh_day`: 9–17 giờ (biến của Q2, MV, EX); `blh_24h`: trung bình 24 giờ. Cùng ô ERA5 trung tâm. `blhn_m2`: 1 = ≤ trung vị lớp biên đêm của mùa, 2 = trên.

Trung vị lớp biên đêm theo mùa (m): {", ".join(f"{r.season} {r.blh_night_median:.0f}" for r in res["medians"].itertuples())}.

## 1. Spearman (mạng Hà Nội)

{_table(wide)}

## 2. Hồi quy như MV

`wind_day_and_night_blh`: có cả hai lớp biên; `wind_and_night_blh`: thay lớp biên ngày bằng lớp biên đêm; `ventilation_24h`: thông gió theo lớp biên 24 giờ. `pct` = % thay đổi khi biến tăng gấp đôi, giữ các biến khác cố định (mùa, mưa, cháy, hướng gió; không in hệ số của biến giả).

{_table(reg)}

VIF lớn nhất: {res["vif"].vif.max():.2f} (đủ ở `reports/night_blh/vif.csv`).

Phần tại chỗ theo mô hình hộp với lớp biên 24 giờ (quy tắc đọc đã sửa của MV):

{_table(res["local_share"])}

## 3. Q2 phụ: gió × lớp biên ban đêm

Cùng thủ tục với phép so chính của Q2 (K3): xấu = gió và lớp biên đêm cùng ≤ trung vị mùa; tốt = cả hai trên. Phán quyết chính của Q2 giữ nguyên. Dòng `{DRY}` (N6, thêm sau N3): cùng phép so, chỉ trên ngày mưa < 1 mm; mùa không đủ ngày thì không vào phép gộp (cột `seasons`).

{_table(q2)}

**Tỷ lệ ngày mưa ≥ 1 mm trong hai nhóm (N6).** Nhóm xấu và nhóm tốt của phép so tính cả ngày mưa có tỷ lệ ngày mưa khác nhau, nên một phần chênh lệch của chúng là do mưa; phép so trên ngày khô bỏ phần đó. Dòng `wind_blh_2groups` là phép so chính đã đăng ký của Q2 (lớp biên ban ngày), lấy từ `reports/q2/by_season.csv`.

{_table(rain_table(res["q2_by_season"], registered))}

## 4. Tỷ lệ ngày vượt 50 µg/m³ theo gió × lớp biên ban đêm

{_table(res["cells"][show])}

Kiểm trên các năm khác của Đại sứ quán (thứ tự các ô, ρ ≥ 0,7 là ổn định):

{_table(res["stability"]) if "stability" in res else "—"}

## 5. Bảng cho khuyến nghị (mạng Hà Nội)

Mỗi mùa: ô có tỷ lệ ngày vượt 50 µg/m³ cao nhất và thấp nhất; kèm tỷ lệ của cùng ô ở các năm khác của Đại sứ quán.

{_table(res["recommend"]) if "recommend" in res else "—"}

## 6. Giới hạn khi đọc

- Mọi nhóm dùng **thời tiết đã đo** của chính ngày đó. Cảnh báo trước phải dùng dự báo thời tiết.
- Lớp biên là số của **mô hình tái phân tích ERA5** ở một ô, không phải đo bằng thiết bị.
- Hệ số là quan hệ **gắn với**, không phải nhân quả. Cơ chế phù hợp với kết quả: đêm quang mây, lặng gió thì nghịch nhiệt bức xạ giữ bụi sát mặt đất; ngày nắng thì lớp biên buổi trưa cao, nên lớp biên ban ngày không đại diện cho sự tích tụ ban đêm.
"""


def run(root: Path) -> None:
    p = root / "processed"
    daily = pd.read_parquet(p / "daily.parquet")
    hourly = pd.read_parquet(p / "weather_hourly.parquet")
    weather = Q2.weather_days(hourly, pd.read_csv(REPORTS_DIR / "weather_groups.csv"))
    fires = pd.read_parquet(p / "features_daily.parquet", columns=["local_date", "fires_up_day", "fire_missing"])
    extra = night_and_24h(hourly)
    _, med = with_night(weather, extra)
    res = analyse(daily, weather, extra, fires, other_years(root, med))
    out = REPORTS_DIR / OUT
    out.mkdir(parents=True, exist_ok=True)
    for name, df in res.items():
        df = df.round({c: 4 for c in df.select_dtypes("number").columns})
        df.to_csv(out / f"{name}.csv", index=False, lineterminator="\n")
    registered = None
    q2_seasons = REPORTS_DIR / "q2" / "by_season.csv"
    if q2_seasons.exists():
        r = pd.read_csv(q2_seasons)
        registered = r[(r.variant == "main") & (r.contrast == Q2.PRIMARY)].drop(columns=["variant"])
    (REPORTS_DIR / f"{OUT}.md").write_text(report(res, registered), encoding="utf-8", newline="\n")
    print(res["spearman"][res["spearman"].source == "hanoi_network"].round(2).to_string(index=False))
    print(res["regression"][~res["regression"].term.str.startswith(("season_", "wind_"))]
          [["source", "model", "term", "pct", "pct_ci_low", "pct_ci_high"]].round(1).to_string(index=False))
    print(res["local_share"].round(3).to_string(index=False))
    print(res["q2_contrast"].round(1).to_string(index=False))
    print(res["stability"].round(3).to_string(index=False))
    print(res["recommend"].round(1).to_string(index=False))
