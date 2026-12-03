"""Stage 2: rule-based quality control of the hourly table.

Nothing is deleted. Every row gets
  qc_level   ok / suspect / invalid
  qc_reasons the rules it failed, e.g. "Q4_stuck;Q8_pm25_gt_pm10"
Main analysis uses qc_level != "invalid"; the sensitivity analysis also drops "suspect".

Reads   <data>/interim/openaq_hourly.parquet, stations.csv, build_steps.csv   (stage 1)
Writes  <data>/processed/hourly_qc.parquet
        reports/qc/qc_rules.csv, qc_summary.csv, station_months.csv
        reports/data_quality.md   (human-readable report, regenerated on every run)
CLI: aqp transform qc
"""
from pathlib import Path

import numpy as np
import pandas as pd

from aqp.config import REPORTS_DIR as DOCS
from aqp.config import TZ

PM = ("pm25", "pm10")

# thresholds (justification in RULES and in the report)
RANGE_MAX = {"pm25": 1000.0, "pm10": 2000.0, "no2": 500.0, "co": 40000.0}
STUCK_PARAMS = (*PM, "no2", "co")
STUCK_HOURS = {"decimal": 4, "integer": 8}
STUCK_HOURS_CO = 8  # two stations report part of their CO on a coarse 0.1 ppm grid
CO_FLOOR = 50.0
GASES = ("no2", "co", "o3", "so2")
COMPLETENESS = 0.75
MIN_PAIRED_HOURS, MIN_REF_STATIONS = 200, 3
STATION_SCREEN_R = 0.5
INVALID_R, SUSPECT_R = 0.3, 0.5
INVALID_FACTOR, SUSPECT_FACTOR = 2.5, 1.5
SPIKE_FACTOR, SPIKE_ABS, SPIKE_CONFIRM = 3.0, 50.0, 0.5
PAIR_REL, PAIR_ABS = 1.1, 5.0
LOW_DAY, LOW_CONTEXT, LOW_RUN, LOW_MIN_HOURS, LOW_WINDOW_DAYS = 6.0, 15.0, 2, 12, 7

RULES = pd.DataFrame([
    ("Q1_negative", "invalid", "all", "value < 0",
     "Nồng độ âm là vô lý về vật lý (thường là nhiễu thiết bị quanh 0)"),
    ("Q2_range", "invalid", "pm25, pm10, no2, co",
     f"PM2.5 > {RANGE_MAX['pm25']:.0f}, PM10 > {RANGE_MAX['pm10']:.0f}, NO₂ > {RANGE_MAX['no2']:.0f} "
     f"hoặc CO > {RANGE_MAX['co']:.0f} µg/m³",
     "PM: gấp đôi giá trị giờ lớn nhất trạm Đại sứ quán ghi được trong khung (468 µg/m³); mọi giá trị vượt đều từ "
     "trạm 2161306. Khí: ngưỡng chọn theo phân phối đo được (NO₂ phân vị 99,9 % khoảng 214; CO trên 30.000 chỉ có ở "
     "trạm 2161306), cao hơn giới hạn 1 giờ của QCVN 05:2023 (200 và 30.000) để không cắt đợt ô nhiễm thật"),
    ("Q3_incomplete_hour", "invalid", "trạm 5 phút/lần", f"n_raw < {COMPLETENESS:.0%} số bản ghi kỳ vọng trong giờ",
     "Quy ước EPA: trung bình giờ cần ≥ 45/60 phút dữ liệu"),
    ("Q4_stuck", "invalid", "pm25, pm10, no2, co",
     f"cùng một giá trị ≥ {STUCK_HOURS['decimal']} giờ liên tiếp (≥ {STUCK_HOURS['integer']} giờ nếu trạm báo số nguyên; "
     f"CO: ≥ {STUCK_HOURS_CO} giờ)",
     "PM: ở trạm báo số lẻ, chuỗi ≥ 4 giờ không xuất hiện ở trạm nào trừ 2161306; trạm Đại sứ quán báo số nguyên nên "
     "chuỗi 3–6 giờ là bình thường (dài nhất 6). NO₂: ngoài chuỗi số 0 ở trạm 2161292 và 2161306, chỉ có 9 giờ nằm "
     "trong chuỗi ≥ 4 giờ. CO: trạm 2161292 và 2161306 có một phần số liệu theo bước 0,1 ppm = 116,4 µg/m³ nên lặp "
     "vài giờ là có thể; lấy ngưỡng 8 giờ"),
    ("Q5_month_inconsistent", "invalid", "pm25, pm10",
     f"tháng của trạm so với trung vị các trạm tham chiếu: r < {INVALID_R} hoặc tỷ lệ lệch > {INVALID_FACTOR}× mức thường lệ của chính trạm",
     "Bằng chứng mạnh của lỗi thiết bị; ngưỡng phải bắt được 2 lỗi đã biết (2161292 tháng 2–3/2024, trạm 2161306)"),
    ("Q6_month_doubtful", "suspect", "pm25, pm10",
     f"r < {SUSPECT_R} hoặc tỷ lệ lệch > {SUSPECT_FACTOR}×; hoặc cả trạm không qua sàng lọc (r toàn kỳ < {STATION_SCREEN_R})",
     "Bằng chứng yếu: tỷ lệ còn đổi theo mùa và theo thành phần nhóm trạm tham chiếu, nên chỉ đánh dấu, giữ trong phân tích chính"),
    ("Q7_spike", "suspect", "pm25, pm10",
     f"> {SPIKE_FACTOR:.0f}× trung vị trượt 7 giờ và cao hơn {SPIKE_ABS:.0f} µg/m³, các trạm khác không cùng tăng",
     "Đỉnh một trạm, một giờ thường là lỗi hoặc nguồn rất cục bộ; đỉnh toàn thành phố (ví dụ pháo hoa giao thừa) không bị gắn cờ"),
    ("Q8_pm25_gt_pm10", "suspect", "cặp pm25/pm10", f"PM2.5 > {PAIR_REL} × PM10 + {PAIR_ABS:.0f} µg/m³",
     "PM2.5 là một phần của PM10; chênh nhỏ coi là nhiễu đo (một nửa số ca PM2.5 > PM10 chỉ chênh ≤ 4 µg/m³). Loại khỏi phân tích bụi thô (Q5 nghiên cứu)"),
    ("Q9_co_floor", "invalid", "co", f"CO < {CO_FLOOR:.0f} µg/m³",
     "CO luôn có nồng độ nền trong không khí ngoài trời, nên 0 hoặc vài µg/m³ là mất tín hiệu hoặc sai đơn vị (trạm "
     "2161306 báo khoảng 1,5 µg/m³ suốt 3–6/2025). Ngưỡng là phán đoán, đặt thấp hơn mức nền thường gặp; chưa trích "
     "tài liệu gốc cho mức nền"),
    ("Q10_gas_broken_station", "suspect", "no2, co, o3, so2",
     f"mọi giờ khí của trạm không qua sàng lọc PM2.5 (r toàn kỳ < {STATION_SCREEN_R})",
     "Trạm đã hỏng ở kênh PM2.5 (2161306) cũng có CO tới 77.685 µg/m³ và 16 % giờ NO₂ bằng 0; giữ trong phân tích "
     "chính nếu qua các quy tắc khác, bỏ trong sensitivity"),
    ("Q11_low_plateau", "invalid", "pm25",
     f"≥ {LOW_RUN} ngày liên tiếp có trung bình ngày ≤ {LOW_DAY:.0f} µg/m³ (từ {LOW_MIN_HOURS} giờ dùng được) trong khi trung vị "
     f"các ngày khác cách ±{LOW_WINDOW_DAYS} ngày ≥ {LOW_CONTEXT:.0f} µg/m³",
     "Ba chuỗi ở trạm Đại sứ quán (11–13/3/2016, 4–7/4/2019, 7–9/7/2023) đo 2–5 µg/m³ giữa các ngày 12–60, có cả giờ âm; "
     "CAMS (realtime và reanalysis EAC4) cùng cho thấy không khí không sạch, tỷ lệ trạm/CAMS thấp hơn mức thường lệ 5–20 lần "
     "(data card 5.29). Chỉ xét chuỗi từ 2 ngày: ngày sạch đơn lẻ có thật (24/2/2024, 26/5/2024, 7/2/2025 được nhiều trạm cùng ghi). "
     "Ngưỡng là phán đoán, đặt theo ba ca đã biết nên phải kiểm trên trạm khác: trên mạng Hà Nội 2024–2026 quy tắc không bắt giờ nào"),
], columns=["rule", "level", "applies_to", "logic", "justification"])


def wide(h, param, ok):
    """UTC hour x station matrix of values that passed the basic rules, on a continuous hourly index."""
    d = h[(h.parameter == param) & ok]
    W = d.pivot(index="utc", columns="location_id", values="value")
    return W.reindex(pd.date_range(W.index.min(), W.index.max(), freq="h"))


def reference(W, cols, exclude):
    """Median of the reference stations except `exclude`, only where at least MIN_REF_STATIONS report."""
    o = W[[c for c in cols if c != exclude]]
    k = o.notna().sum(axis=1)
    return o.median(axis=1).where(k >= MIN_REF_STATIONS), k


def station_months(W, network_cols):
    """Two passes: (1) screen out stations that disagree with the network overall, (2) score every
    station-month against the median of the remaining stations."""
    screen = {}
    for s in W.columns:
        nb, _ = reference(W, network_cols, s)
        screen[s] = W[s].corr(nb)
    ref_cols = [c for c in network_cols if screen.get(c, 0) >= STATION_SCREEN_R]
    out = []
    for s in W.columns:
        nb, k = reference(W, ref_cols, s)
        d = pd.DataFrame({"x": W[s], "nb": nb, "k": k})
        d["month"] = d.index.tz_convert(TZ).strftime("%Y-%m")
        has_x = d.dropna(subset=["x"])
        paired = d.dropna()
        paired = paired[(paired.x > 0) & (paired.nb > 0)]
        g = paired.groupby("month")
        m = pd.DataFrame({"hours": has_x.groupby("month").size()})
        m["paired"] = g.size()
        m["k_ref"] = g.k.median()
        if len(paired):
            m["ratio"] = g.apply(lambda t: np.exp(np.log(t.x / t.nb).median()))
            m["r"] = g.apply(lambda t: t.x.corr(t.nb))
        else:  # station never overlaps the reference (e.g. 1-2 days of data): cannot be scored
            m["ratio"] = m["r"] = np.nan
        m["paired"] = m.paired.fillna(0).astype(int)
        good = (m.paired >= MIN_PAIRED_HOURS) & (m.r >= SUSPECT_R)
        typical = m.loc[good, "ratio"].median() if good.any() else np.nan
        m["typical_ratio"] = typical
        dev = m.ratio / typical
        m["dev_factor"] = np.maximum(dev, 1 / dev)
        m["tier"] = "ok"
        m.loc[(m.r < SUSPECT_R) | (m.dev_factor > SUSPECT_FACTOR), "tier"] = "suspect"
        m.loc[(m.r < INVALID_R) | (m.dev_factor > INVALID_FACTOR), "tier"] = "invalid"
        m.loc[m.paired < MIN_PAIRED_HOURS, "tier"] = "unverifiable"
        if screen[s] < STATION_SCREEN_R:  # a station that fails the overall screen is never "ok"
            m.loc[m.tier.isin(["ok", "unverifiable"]), "tier"] = "suspect"
        m["location_id"] = s
        m["screen_r"] = screen[s]
        out.append(m.reset_index())
    return pd.concat(out, ignore_index=True), ref_cols


def best_lag(W, ref_cols):
    rows = []
    for s in W.columns:
        nb, _ = reference(W, ref_cols, s)
        r = {L: W[s].corr(nb.shift(L)) for L in range(-3, 4)}
        r = {L: v for L, v in r.items() if pd.notna(v)}
        if r:
            L = max(r, key=r.get)
            rows.append({"location_id": s, "best_lag_h": L, "r_lag0": r.get(0, np.nan), "r_best": r[L]})
    return pd.DataFrame(rows)


def single_series_flags(h: pd.DataFrame) -> pd.DataFrame:
    """Q1-Q4 and Q9, the rules that need one series only. `h` is sorted by station, parameter, utc and has
    value, n_raw, n_expected, share_integer."""
    flags = pd.DataFrame(index=h.index)
    flags["Q1_negative"] = h.value < 0
    flags["Q2_range"] = h.parameter.map(RANGE_MAX).lt(h.value).fillna(False)
    flags["Q3_incomplete_hour"] = (h.n_expected > 1) & (h.n_raw < np.ceil(COMPLETENESS * h.n_expected))
    new_run = (h.location_id.ne(h.location_id.shift()) | h.parameter.ne(h.parameter.shift())
               | h.value.ne(h.value.shift()) | h.utc.diff().ne(pd.Timedelta("1h")))
    run_len = h.groupby(new_run.cumsum()).value.transform("size")
    need = np.where(h.share_integer > 0.5, STUCK_HOURS["integer"], STUCK_HOURS["decimal"])
    need = np.where(h.parameter == "co", STUCK_HOURS_CO, need)
    flags["Q4_stuck"] = (run_len >= need) & h.parameter.isin(STUCK_PARAMS)
    flags["Q9_co_floor"] = (h.parameter == "co") & (h.value < CO_FLOOR)
    return flags


def low_plateau_hours(h: pd.DataFrame, usable: pd.Series) -> pd.Series:
    """Q11 for one station and one parameter (PM2.5). `h` has utc and value; `usable` marks hours that passed
    Q1-Q4. Returns, per row of `h`, whether it lies in a run of >= LOW_RUN consecutive local days whose mean is
    <= LOW_DAY while the median of the other days within +-LOW_WINDOW_DAYS days is >= LOW_CONTEXT."""
    day = h.utc.dt.tz_convert(TZ).dt.tz_localize(None).dt.normalize()
    v = h.value.where(usable)
    g = v.groupby(day)
    mean = g.mean().where(g.count() >= LOW_MIN_HOURS)
    mean = mean.reindex(pd.date_range(mean.index.min(), mean.index.max(), freq="D"))
    context = mean.where(mean > LOW_DAY).rolling(2 * LOW_WINDOW_DAYS + 1, center=True, min_periods=6).median()
    cand = ((mean <= LOW_DAY) & (context >= LOW_CONTEXT)).astype(int)
    run_id = cand.ne(cand.shift()).cumsum()
    run_len = cand.groupby(run_id).transform("size") * cand
    low_days = run_len[run_len >= LOW_RUN].index
    return day.isin(low_days).rename(None)


def spike_hours(x: pd.Series, nb: pd.Series) -> pd.Index:
    """Q7 for one station: hours far above the 7-hour rolling median that the reference `nb` does not confirm.
    x is on a continuous hourly index; without a reference (nb all NaN) no spike can be confirmed."""
    med = x.rolling(7, center=True, min_periods=4).median()
    cand = (x > SPIKE_FACTOR * med) & (x - med > SPIKE_ABS)
    confirmed = nb > SPIKE_CONFIRM * x
    return x.index[cand & ~confirmed.fillna(False)]


def md_table(df, floatfmt="{:,.2f}"):
    def fmt(v):
        if isinstance(v, (float, np.floating)):
            return "" if pd.isna(v) else floatfmt.format(v)
        if isinstance(v, (int, np.integer)):
            return f"{v:,}"
        return str(v)
    head = "| " + " | ".join(map(str, df.columns)) + " |\n|" + "---|" * len(df.columns) + "\n"
    return head + "".join("| " + " | ".join(fmt(v) for v in row) + " |\n" for row in df.itertuples(index=False))


def run(root: Path) -> None:
    h = pd.read_parquet(root / "interim" / "openaq_hourly.parquet")
    reg = pd.read_csv(root / "interim" / "stations.csv")
    steps = pd.read_csv(root / "interim" / "build_steps.csv")
    h["parameter"] = h.parameter.astype(str)
    h["utc"] = h.utc.astype("datetime64[ns, UTC]")  # one resolution everywhere, so joins on time are exact
    h = (h.merge(reg[["location_id", "parameter", "share_integer", "name"]], on=["location_id", "parameter"], how="left")
           .sort_values(["location_id", "parameter", "utc"]).reset_index(drop=True))
    flags = pd.DataFrame(False, index=h.index, columns=RULES.rule)

    # ---- Q1-Q4, Q9: rules on a single series ----
    single = single_series_flags(h)
    flags[single.columns] = single
    basic_ok = ~flags[["Q1_negative", "Q2_range", "Q3_incomplete_hour", "Q4_stuck"]].any(axis=1)

    # ---- Q5-Q7: consistency with other stations (PM only; gases are local, see open issues) ----
    h["month"] = h.utc.dt.tz_convert(TZ).dt.strftime("%Y-%m")
    sm_all, lags = [], []
    for p in PM:
        W = wide(h, p, basic_ok)
        network_cols = [c for c in W.columns
                        if reg.loc[reg.location_id == c, "source"].iloc[0] == "hanoi_network"]
        sm, ref_cols = station_months(W, network_cols)
        sm["parameter"] = p
        sm_all.append(sm)
        if p == "pm25":
            lags = best_lag(W, ref_cols)
        # spikes
        sp = []
        for s in W.columns:
            nb, _ = reference(W, ref_cols, s)
            hit = spike_hours(W[s], nb)
            sp.append(pd.DataFrame({"location_id": s, "utc": hit}))
        sp = pd.concat(sp)
        key = h[["location_id", "utc"]].assign(parameter=h.parameter)
        flags["Q7_spike"] |= (key.merge(sp.assign(parameter=p, _hit=True), on=["location_id", "utc", "parameter"],
                                         how="left")["_hit"].fillna(False).to_numpy())
    sm = pd.concat(sm_all, ignore_index=True)
    tiers = h[["location_id", "parameter", "month"]].merge(
        sm[["location_id", "parameter", "month", "tier"]], on=["location_id", "parameter", "month"], how="left")["tier"]
    flags["Q5_month_inconsistent"] = (tiers == "invalid").to_numpy()
    flags["Q6_month_doubtful"] = (tiers == "suspect").to_numpy()

    # ---- Q8: PM2.5 must not exceed PM10 (beyond measurement noise) ----
    pair = h[h.parameter.isin(PM) & basic_ok].pivot_table(index=["location_id", "utc"], columns="parameter",
                                                          values="value").dropna()
    bad = pair[pair.pm25 > PAIR_REL * pair.pm10 + PAIR_ABS].reset_index()[["location_id", "utc"]]
    flags["Q8_pm25_gt_pm10"] = (h[["location_id", "utc"]].merge(bad.assign(_hit=True), on=["location_id", "utc"], how="left")
                                ["_hit"].fillna(False).to_numpy() & h.parameter.isin(PM).to_numpy())

    # ---- Q10: gases of a station that fails the PM2.5 screen ----
    screen = sm[sm.parameter == "pm25"].drop_duplicates("location_id")
    broken = screen.location_id[screen.screen_r < STATION_SCREEN_R]
    flags["Q10_gas_broken_station"] = (h.location_id.isin(broken) & h.parameter.isin(GASES)).to_numpy()

    # ---- Q11: runs of near-zero days at one station (PM2.5; needs no other station) ----
    for _, idx in h[h.parameter == "pm25"].groupby("location_id").groups.items():
        idx = list(idx)
        flags.loc[idx, "Q11_low_plateau"] = low_plateau_hours(h.loc[idx], basic_ok[idx]).to_numpy()

    # ---- levels ----
    flags = flags.astype(bool)
    invalid_rules = RULES.rule[RULES.level == "invalid"].tolist()
    suspect_rules = RULES.rule[RULES.level == "suspect"].tolist()
    h["qc_level"] = np.select([flags[invalid_rules].any(axis=1), flags[suspect_rules].any(axis=1)],
                              ["invalid", "suspect"], "ok")
    reasons = pd.Series("", index=h.index)
    for rule in RULES.rule:
        reasons = reasons.mask(flags[rule], reasons + ";" + rule)
    h["qc_reasons"] = reasons.str.lstrip(";")
    out = h[["location_id", "source", "parameter", "unit", "utc", "value", "n_raw", "n_expected", "qc_level", "qc_reasons"]]
    (root / "processed").mkdir(parents=True, exist_ok=True)
    out.to_parquet(root / "processed" / "hourly_qc.parquet", index=False)

    # ---- summaries ----
    (DOCS / "qc").mkdir(parents=True, exist_ok=True)
    summ = flags.groupby(h.parameter).sum().T
    summ["all"] = summ.sum(axis=1)
    summ = summ.reset_index().rename(columns={"index": "rule"})
    level_tab = pd.crosstab(h.parameter, h.qc_level)
    RULES.to_csv(DOCS / "qc" / "qc_rules.csv", index=False, lineterminator="\n")
    summ.to_csv(DOCS / "qc" / "qc_summary.csv", index=False, lineterminator="\n")
    sm.round(3).to_csv(DOCS / "qc" / "station_months.csv", index=False, lineterminator="\n")
    write_report(h, reg, steps, summ, level_tab, sm, lags)
    print(level_tab.to_string())
    print("\nrules x parameter:\n", summ.to_string(index=False))


def write_report(h, reg, steps, summ, level_tab, sm, lags):
    names = reg.drop_duplicates("location_id").set_index("location_id").name.str.replace(r"-\d+$", "", regex=True)
    L = ["# Báo cáo chất lượng dữ liệu (Data Quality Report)\n",
         "> File này được **sinh tự động** bởi `src/aqp/transform/qc.py`; đừng sửa tay. "
         "Chạy lại: `aqp transform build-hourly && aqp transform qc && python -m pytest`\n",
         "Phạm vi: Hà Nội, 01/11/2022 → 31/10/2026 (giờ địa phương), dữ liệu OpenAQ theo giờ. "
         "Nguyên tắc: **không xóa** dữ liệu gốc; mỗi dòng có `qc_level` (ok / suspect / invalid) và `qc_reasons`. "
         "Phân tích chính dùng `qc_level != invalid`; sensitivity analysis bỏ thêm `suspect`.\n",
         "## 1. Số bản ghi qua từng bước (stage 1: raw → hourly)\n", md_table(steps),
         "\n## 2. Quy tắc QC\n", md_table(RULES),
         "\n## 3. Số giờ bị gắn cờ theo quy tắc và chất\n",
         "Một giờ có thể vi phạm nhiều quy tắc, nên tổng theo quy tắc lớn hơn số giờ bị gắn cờ.\n\n", md_table(summ),
         "\n**Kết quả theo mức:**\n\n", md_table(level_tab.reset_index())]

    # validation on known faults
    def tier(lid, p, month):
        t = sm[(sm.location_id == lid) & (sm.parameter == p) & (sm.month == month)]
        return t.tier.iloc[0] if len(t) else "không có"
    k306 = sm[(sm.location_id == 2161306) & (sm.parameter == "pm25")].tier.value_counts()
    val = pd.DataFrame([
        ("2161292 PM2.5, 2/2024", "invalid", tier(2161292, "pm25", "2024-02"),
         "đối chiếu với trạm Đại sứ quán và 6 trạm lân cận (2026-11-23): tỷ lệ 0,24"),
        ("2161292 PM2.5, 3/2024", "invalid", tier(2161292, "pm25", "2024-03"), "tỷ lệ 0,43"),
        ("2161306 PM2.5, mọi tháng", "invalid hoặc suspect, không tháng nào ok",
         ", ".join(f"{k}: {v}" for k, v in k306.items()), "giá trị tới 4.988 µg/m³; r với các trạm khác 0,19 trên số thô, 0,47 sau khi bỏ giá trị vượt ngưỡng và chuỗi đứng yên"),
    ], columns=["Lỗi đã biết", "Mức mong đợi", "Quy tắc cho ra", "Bằng chứng gốc"])
    other = sm[(sm.parameter == "pm25") & (sm.tier != "unverifiable") & ~sm.location_id.isin([2161306])
               & ~((sm.location_id == 2161292) & sm.month.isin(["2024-02", "2024-03"]))]
    L += ["\n## 4. Kiểm chứng quy tắc trên các lỗi đã biết\n",
          "Một bộ quy tắc QC cũng là một \"mô hình phát hiện lỗi\", nên phải được kiểm tra trên những ca đã biết đáp án.\n\n",
          md_table(val),
          f"\nVới các tháng còn lại (PM2.5, {len(other)} tháng-trạm kiểm được): "
          f"{(other.tier == 'invalid').sum()} invalid, {(other.tier == 'suspect').sum()} suspect, "
          f"{(other.tier == 'ok').sum()} ok.\n"]

    flagged = sm[sm.tier.isin(["invalid", "suspect"])].copy()
    flagged["station"] = flagged.location_id.map(names)
    flagged["location_id"] = flagged.location_id.astype(str)
    flagged["k_ref"] = flagged.k_ref.round().astype("Int64")
    flagged = flagged[["parameter", "location_id", "station", "month", "paired", "k_ref", "r", "ratio", "dev_factor", "tier"]]
    L += ["\n## 5. Tháng-trạm bị gắn cờ (so với trung vị các trạm tham chiếu)\n",
          f"Trạm bị loại khỏi nhóm tham chiếu ở lượt 1 (r toàn kỳ < {STATION_SCREEN_R}): "
          + ", ".join(f"{p}: " + ", ".join(f"{int(s)} {names.get(s, '')} (r = {r:.2f})"
                                          for s, r in sm[(sm.parameter == p) & (sm.screen_r < STATION_SCREEN_R)]
                                          .drop_duplicates("location_id")[["location_id", "screen_r"]].itertuples(index=False))
                      for p in PM) + "\n\n",
          md_table(flagged.sort_values(["parameter", "location_id", "month"]))]

    # impact on PM2.5
    pm = h[h.parameter == "pm25"].copy()
    pm["day"] = pm.utc.dt.tz_convert(TZ).dt.date

    def valid_days(d):
        return int((d.groupby(["location_id", "day"]).size() >= 18).sum())
    imp = []
    for src, d in pm.groupby("source"):
        keep = d[d.qc_level != "invalid"]
        strict = d[d.qc_level == "ok"]
        imp.append({"source": src, "giờ": len(d), "invalid": int((d.qc_level == "invalid").sum()),
                    "suspect": int((d.qc_level == "suspect").sum()),
                    "ngày-trạm hợp lệ (trước QC)": valid_days(d), "(phân tích chính)": valid_days(keep),
                    "(sensitivity)": valid_days(strict),
                    "TB trước QC": d.value.mean(), "TB phân tích chính": keep.value.mean()})
    L += ["\n## 6. Ảnh hưởng của QC lên PM2.5\n",
          "Ngày hợp lệ = ngày có ≥ 18/24 giờ. TB = trung bình mọi giờ, µg/m³.\n\n", md_table(pd.DataFrame(imp))]

    lag_txt = ""
    if len(lags):
        lg = lags[(lags.best_lag_h != 0) & (lags.r_best - lags.r_lag0 > 0.02)].copy()
        lg["station"] = lg.location_id.map(names)
        lg["location_id"] = lg.location_id.astype(str)
        lag_txt = md_table(lg[["location_id", "station", "best_lag_h", "r_lag0", "r_best"]])
    L += ["\n## 7. Vấn đề còn mở\n",
          "- **Lệch giờ giữa các trạm:** các trạm dưới đây tương quan với nhóm tham chiếu cao hơn khi dịch thời gian. "
          "Bảng dưới chỉ là **cờ**, không phải bằng chứng trạm sai giờ: phép đo phụ thuộc nhóm tham chiếu (ít trạm thì một trạm lệch "
          "làm trạm khác trông như lệch ngược). Kết luận cho từng trạm: data card 5.19, 5.20. Không dịch dữ liệu; phân tích theo "
          "giờ trong ngày chạy thêm sensitivity bỏ các trạm lệch trong thời gian dài.\n\n" + lag_txt,
          "\n- **Nhãn giờ:** `utc` là đầu giờ đo. Quy ước mốc trong kho OpenAQ được đổi ở bước 1 (quy tắc B6, bảng ngoại lệ "
          "`openaq_time_convention.csv`) và được kiểm từng bản ghi bằng `aqp profile timestamps` (`reports/timestamp_check.csv`).\n",
          "- **Trạm Đại sứ quán 11/2022–12/2023 không kiểm chéo được:** chưa có mạng trạm Hà Nội, nên chỉ áp dụng được Q1–Q4 và Q7 (đỉnh nhọn không xác nhận được nên chỉ ở mức suspect).\n",
          "- **Nhóm tham chiếu thay đổi theo thời gian:** từ giữa 2025 chỉ còn 3–4 trạm; tỷ lệ so với trung vị tham chiếu "
          "vì vậy không hoàn toàn so được giữa các giai đoạn. Đây là lý do Q6 chỉ ở mức suspect.\n",
          "- **NO₂ và CO:** áp Q1–Q4, Q9 (CO) và Q10. **Không** áp phép so theo tháng với trạm khác (Q5, Q6): khí cục bộ hơn "
          "bụi, mức nền mỗi trạm khác nhau, và khi thử với CO phép so không xác định được tháng nào sai (trạm 2161310: tỷ lệ "
          "so với mạng thường là khoảng 7 lần, nên các tháng khớp mạng lại bị coi là lệch). Vẫn còn các đợt dịch mức nền "
          "theo tháng (ví dụ CO trạm 2161305 tháng 2–4/2024 cao gấp 2,7–5 lần mức thường của trạm so với mạng), nên phân "
          "tích tương quan phải tính **trong từng trạm-tháng**.\n",
          "- **O₃, SO₂:** mới có Q1, Q3, Q10; không dùng trong các câu hỏi chính. O₃ có nhiều giờ âm nhẹ (nhiễu quanh 0 về đêm).\n",
          "- **Q3 loại khoảng 20% số giờ của 3 trạm 5 phút/lần** (chỉ 13.314/29.759 giờ PM2.5 đủ 12 bản ghi). "
          "Theo đúng quy ước EPA; nếu cần thêm dữ liệu giai đoạn 2025–2026 thì chạy sensitivity với ngưỡng 50%.\n"]
    (DOCS / "data_quality.md").write_text("\n".join(L), encoding="utf-8", newline="\n")
