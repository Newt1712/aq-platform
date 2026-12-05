"""The answer to the main question (docs/problem.md 1.3) from the numbers the analyses already wrote.

Computes no new estimate and no new verdict: it reads reports/ and puts the weather side and the human-activity
side next to each other. Writes reports/synthesis.csv and reports/synthesis.md.

Rules
  Y1 weather     Q2 contrasts (wind + boundary layer, rain; main variant), Q2 share of variance (r2_cv), DW scores
                 (M1, M2) and D2, Q4 (b) for Tet 2025.
  Y2 bounds      for every human-activity effect (Q1 weekday - weekend, Q4 (a) per event and source, Q4M): the 95 %
                 interval read as bounds. largest_drop = -ci_low when ci_low < 0: a drop larger than this does not
                 fit the data under the method. smallest_detectable_drop = -(exp(q2.5) - 1) of the stored placebo
                 estimates (Q4: reports/q4/placebo.csv `adj`; Q4M: reports/q4m/precision.csv): a true drop smaller
                 than this would not have given an interval below 0. largest_drop_any_variant = the same bound over
                 every sensitivity variant, because Q4 does not keep its sign over them (criterion 1.6.2).
  Y3 Q1 in %     the CI of the difference divided by the weekend median (APPROXIMATE: the weekend median is
                 taken as fixed).
  Y4 raw/adj     Q4 (b): raw and matched effect side by side, the diff with its CI, its verdict and criterion 1.6.2
                 for the diff over the matching variants; Q4M pooled diff the same way.
  Y5 explore     the deweathering Tet residual is shown as exploration only (made after Q4 and Q4M).
  Y6 evidence    added 2026-12-05: the checks that decide how far the human-activity side can be read, as their
                 own tables wrote them, main variant only: AC (NO2, CO during the Q4 events: did activity drop at
                 all?), CV (Covid periods at the embassy: can the method see a large, long drop?), Q3 (fires,
                 upwind and other series per region and source). Readings and verdicts are copied, never redone.
  Y7 night BLH   added 2026-12-05: NB (reports/night_blh/): the Q2 contrast with the NIGHT boundary layer next to
                 the registered one, and the regression with wind, day and night boundary layer, so that the weather
                 sentence separates wind from the boundary layer. The registered Q2 verdict is unchanged.
  Y8 advice      added 2026-12-05: recommendations, each with who, rule, number and limit: the NB warning cells
                 (reports/night_blh/recommend.csv) and the smallest detectable drop of one event and of the pooled
                 Tet periods (Y2). DS2 (reports/descriptive/scale_factor.csv) goes into the limits.
  Y9 one source  added 2026-12-05 (DS2): sizes are compared only within one source. The Tet bound of the embassy
                 is set against the embassy's own Q2 contrast, both read as drops; detectable drops are given per
                 source. The NB headline is the dry-day comparison (N6); the all-days one carries the rain shares
                 of its groups (reports/night_blh/q2_by_season.csv).

CLI: aqp analysis synthesis     (after all-tests)
"""
from pathlib import Path

import numpy as np
import pandas as pd

from aqp.analysis import verdicts as V
from aqp.config import REPORTS_DIR

SOURCES = {"hanoi_network": "mạng Hà Nội", "us_embassy": "Đại sứ quán"}
EVENTS = {"tet_2025": "Tết 2025", "le_30_4_2024": "lễ 30/4–1/5/2024"}


def pct(x) -> float:
    return float(100 * np.expm1(x))


def load(reports: Path) -> dict:
    r = lambda name: pd.read_csv(reports / name)  # noqa: E731
    return {"q1": r("q1/tests.csv"), "q2": r("q2/contrasts.csv"), "q2_var": r("q2/variance.csv"),
            "q4": r("q4/tests.csv"), "q4_matching": r("q4/matching.csv"), "q4_placebo": r("q4/placebo.csv"),
            "q4m": r("q4m/tests.csv"), "q4m_precision": r("q4m/precision.csv"),
            "dw_scores": r("deweathering/scores.csv"), "dw_tests": r("deweathering/tests.csv"),
            "dw_tet": r("deweathering/tet_residuals.csv"), "all_tests": r("all_tests.csv"),
            "ac": r("activity_check/matching.csv"), "cv": r("covid_check/periods.csv"), "q3": r("q3/tests.csv"),
            "nb_q2": r("night_blh/q2_contrast.csv"), "nb_reg": r("night_blh/regression.csv"),
            "nb_by_season": r("night_blh/q2_by_season.csv"),
            "nb_rec": r("night_blh/recommend.csv"), "ds_scale": r("descriptive/scale_factor.csv")}


def _q(all_tests: pd.DataFrame, question: str, test: str, source: str) -> float:
    m = all_tests[(all_tests.question == question) & (all_tests.test == test) & (all_tests.source == source)]
    return float(m.q_bh_all.iloc[0]) if len(m) else np.nan


# ---- Y1 ------------------------------------------------------------------------------------------------------
NB_ALL_KEY, NB_DRY_KEY = "wind_blhnight_2groups", "wind_blhnight_2groups_dry"
NB_ALL = ("Ngày gió yếu và lớp biên ban đêm thấp so với ngày ngược lại (cùng mùa; tính cả ngày mưa, nên gồm cả "
          "khác biệt về mưa)")
NB_DRY = "Ngày gió yếu và lớp biên ban đêm thấp so với ngày ngược lại, chỉ trên ngày khô (cùng mùa)"
Q2_DAY = "Ngày gió yếu và lớp biên ban ngày thấp so với ngày ngược lại (cùng mùa)"


def weather(t: dict) -> pd.DataFrame:
    rows = []
    c = t["q2"][t["q2"].variant == "main"]
    names = {"wind_blh_2groups": Q2_DAY,
             "rain_1mm": "Ngày khô so với ngày mưa ≥ 1 mm (cùng mùa)",
             NB_ALL_KEY: NB_ALL, NB_DRY_KEY: NB_DRY}
    for r in c.itertuples():
        rows.append({"side": "weather", "item": names[r.contrast], "source": r.source, "estimate": r.percent,
                     "ci_low": r.ci_low, "ci_high": r.ci_high, "unit": "% cao hơn", "verdict": r.verdict,
                     "q_bh": _q(t["all_tests"], "Q2", r.contrast, r.source), "origin": "Q2"})
    for r in t["nb_q2"].itertuples():
        rows.append({"side": "weather", "item": names[r.contrast], "source": r.source, "estimate": r.percent,
                     "ci_low": r.ci_low, "ci_high": r.ci_high, "unit": "% cao hơn", "verdict": r.verdict,
                     "q_bh": np.nan, "origin": "NB (làm sau, không thay Q2)"})
    reg = t["nb_reg"][t["nb_reg"].model == "wind_day_and_night_blh"]
    terms = {"log_wind": "Gió, mỗi lần tăng gấp đôi (cùng mô hình có lớp biên ngày và đêm)",
             "log_blh": "Lớp biên ban ngày, mỗi lần tăng gấp đôi (cùng mô hình)",
             "log_blh_night": "Lớp biên ban đêm, mỗi lần tăng gấp đôi (cùng mô hình)",
             "rain_1mm": "Mưa ≥ 1 mm so với ngày khô (cùng mô hình)"}
    for r in reg[reg.term.isin(terms)].itertuples():
        rows.append({"side": "weather", "item": terms[r.term], "source": r.source, "estimate": r.pct,
                     "ci_low": r.pct_ci_low, "ci_high": r.pct_ci_high, "unit": "% thay đổi",
                     "verdict": "mô tả", "q_bh": np.nan, "origin": "NB"})
    v = t["q2_var"][t["q2_var"].variant == "main"]
    for r in v.itertuples():
        rows.append({"side": "weather", "item": "Nhóm thời tiết giải thích thêm so với trung bình mùa (R²_cv)",
                     "source": r.source, "estimate": r.r2_cv, "ci_low": r.ci_low, "ci_high": r.ci_high,
                     "unit": "R²", "verdict": "mô tả", "q_bh": np.nan, "origin": "Q2"})
    s = t["dw_scores"].set_index("model")
    for model, label in (("M1", "Thời tiết cùng ngày, mùa, cháy so với trung bình tháng (R²_cv, để riêng từng năm)"),
                         ("M2", "Thêm thời tiết 1–3 ngày trước và biến gần đúng cho nghịch nhiệt (R²_cv)")):
        rows.append({"side": "weather", "item": label, "source": "us_embassy", "estimate": s.loc[model, "r2_cv"],
                     "ci_low": s.loc[model, "ci_low"], "ci_high": s.loc[model, "ci_high"], "unit": "R²",
                     "verdict": t["dw_tests"].verdict.iloc[0 if model == "M1" else 1], "q_bh": np.nan,
                     "origin": "deweathering 2016–2025"})
    return pd.DataFrame(rows)


# ---- Y2 / Y3 -------------------------------------------------------------------------------------------------
def detectable(placebo: pd.DataFrame, event: str, source: str) -> float:
    p = placebo[(placebo.event == event) & (placebo.source == source)].adj.dropna()
    return -pct(np.quantile(p, 0.025)) if len(p) else np.nan


def bounds(t: dict) -> pd.DataFrame:
    rows = []
    q1 = t["q1"][t["q1"].test == "weekday_minus_weekend"]
    for source in SOURCES:
        g = q1[q1.source == source]
        m = g[g.variant == "main"].iloc[0]
        share = lambda x, b: 100 * x / b  # noqa: E731
        rows.append({"item": "Ngày thường so với cuối tuần", "source": source,
                     "estimate": share(m.difference, m.b_median), "ci_low": share(m.ci_low, m.b_median),
                     "ci_high": share(m.ci_high, m.b_median), "verdict": m.verdict,
                     "smallest_detectable_drop": np.nan,
                     "largest_drop_any_variant": max(0.0, -min(share(r.ci_low, r.b_median) for r in g.itertuples())),
                     "variants_kept_sign": V.direction_check(g, ["test"], "difference", "ci_low", "ci_high")
                     .criterion_1_6_2.iloc[0], "origin": "Q1 (% xấp xỉ, chia cho trung vị cuối tuần)",
                     "hypothesis": "higher"})
    m4 = t["q4_matching"]
    tests = t["q4"][t["q4"].hypothesis == "a_decrease"].set_index(["event", "source"])
    for (event, source), g in m4.groupby(["event", "source"], sort=False):
        m = g[g.variant == "main"].iloc[0]
        rows.append({"item": f"{EVENTS.get(event, event)}, sau ghép theo thời tiết", "source": source,
                     "estimate": m.effect, "ci_low": m.ci_low, "ci_high": m.ci_high,
                     "verdict": tests.loc[(event, source), "verdict"],
                     "smallest_detectable_drop": detectable(t["q4_placebo"], event, source),
                     "largest_drop_any_variant": max(0.0, -g.ci_low.min()),
                     "variants_kept_sign": V.direction_check(g, ["event"], "effect", "ci_low", "ci_high")
                     .criterion_1_6_2.iloc[0], "origin": "Q4", "hypothesis": "lower"})
    q = t["q4m"]
    m = q[q.variant == "main"].iloc[0]
    rows.append({"item": "Tết, trung bình 5 năm (2017, 2019, 2020, 2024, 2025)", "source": "us_embassy",
                 "estimate": m.effect, "ci_low": m.ci_low, "ci_high": m.ci_high, "verdict": m.verdict,
                 "smallest_detectable_drop": float(t["q4m_precision"].smallest_detectable_drop_pct.iloc[0]),
                 "largest_drop_any_variant": max(0.0, -q.ci_low.min()),
                 "variants_kept_sign": V.direction_check(q.assign(test="effect"), ["test"], "effect", "ci_low",
                                                         "ci_high").criterion_1_6_2.iloc[0],
                 "origin": "Q4M", "hypothesis": "lower"})
    df = pd.DataFrame(rows)
    df["largest_drop"] = np.maximum(0.0, -df.ci_low)
    df["largest_rise"] = np.maximum(0.0, df.ci_high)
    return df[["item", "source", "estimate", "ci_low", "ci_high", "verdict", "largest_drop", "largest_rise",
               "smallest_detectable_drop", "largest_drop_any_variant", "variants_kept_sign", "origin", "hypothesis"]]


# ---- Y4 ------------------------------------------------------------------------------------------------------
def raw_vs_adjusted(t: dict) -> pd.DataFrame:
    m4 = t["q4_matching"]
    tests = t["q4"][t["q4"].hypothesis == "b_adjusted_smaller"].set_index(["event", "source"])
    rows = []
    for (event, source), g in m4.groupby(["event", "source"], sort=False):
        m = g[g.variant == "main"].iloc[0]
        rows.append({"item": EVENTS.get(event, event), "source": source, "raw_effect": m.raw_effect,
                     "adjusted_effect": m.effect, "diff": m["diff"], "diff_ci_low": m.diff_ci_low,
                     "diff_ci_high": m.diff_ci_high, "verdict": tests.loc[(event, source), "verdict"],
                     "diff_kept_sign": V.direction_check(g, ["event"], "diff", "diff_ci_low", "diff_ci_high")
                     .criterion_1_6_2.iloc[0], "origin": "Q4 (b)"})
    q = t["q4m"]
    m = q[q.variant == "main"].iloc[0]
    rows.append({"item": "Tết, trung bình 5 năm", "source": "us_embassy", "raw_effect": m.raw_effect,
                 "adjusted_effect": m.effect, "diff": m["diff"], "diff_ci_low": m.diff_ci_low,
                 "diff_ci_high": m.diff_ci_high, "verdict": V.from_interval(m["diff"], m.diff_ci_low, m.diff_ci_high),
                 "diff_kept_sign": V.direction_check(q.assign(test="diff"), ["test"], "diff", "diff_ci_low",
                                                     "diff_ci_high").criterion_1_6_2.iloc[0],
                 "origin": "Q4M (kết quả phụ)"})
    return pd.DataFrame(rows)


# ---- Y6 ------------------------------------------------------------------------------------------------------
TRACERS = {"no2": "NO₂", "co": "CO"}
COVID = {"lockdown_2020": "Giãn cách 1–22/4/2020", "lockdown_2021": "Giãn cách 2021",
         "school_closure_2020_rest": "Phần còn lại của đợt nghỉ học 2020"}
REGIONS = {"north_mountains": "miền núi phía Bắc (tháng 2–4)", "rrd": "đồng bằng sông Hồng (tháng 10–12)"}
FIRE_SERIES = {"upwind": "điểm cháy phía đầu gió", "other": "điểm cháy không ở phía đầu gió"}


def evidence(t: dict) -> pd.DataFrame:
    rows = []
    ac = t["ac"][t["ac"].variant == "main"]
    empty = {"lag_hours": np.nan, "threshold": np.nan, "reference_runs": np.nan, "runs_not_lower": np.nan}
    for r in ac.itertuples():
        rows.append({"item": f"{TRACERS.get(r.tracer, r.tracer)} trong {EVENTS.get(r.event, r.event)}, sau ghép",
                     "source": "hanoi_network", "estimate": r.effect, "ci_low": r.ci_low, "ci_high": r.ci_high,
                     "unit": "% thay đổi", **empty, "reading": r.reading, "origin": "AC",
                     "key": f"{r.tracer}:{r.event}"})
    for r in t["cv"].itertuples():
        rows.append({"item": f"{COVID.get(r.period, r.period)}: PM2.5 so với dự đoán của deweathering",
                     "source": "us_embassy", "estimate": r.residual_pct, "ci_low": np.nan, "ci_high": np.nan,
                     "unit": "% so với dự đoán", **empty, "reference_runs": r.reference_runs,
                     "runs_not_lower": round(r.share_of_runs_lower * r.reference_runs),
                     "reading": r.reading, "origin": "CV", "key": r.period})
    q3 = t["q3"][(t["q3"].variant == "main") & (t["q3"].role == "main")]
    for r in q3.itertuples():
        rows.append({"item": f"Cháy ở {REGIONS.get(r.region, r.region)}, {FIRE_SERIES.get(r.series, r.series)}",
                     "source": r.source, "estimate": r.r_max, "ci_low": r.ci_low, "ci_high": r.ci_high,
                     "unit": "r lớn nhất", **empty, "lag_hours": r.lag_max, "threshold": r.threshold,
                     "reading": r.verdict, "origin": "Q3", "key": f"{r.source}:{r.region}:{r.series}"})
    return pd.DataFrame(rows)


# ---- report --------------------------------------------------------------------------------------------------
def _f(v, digits: int = 1) -> str:
    return "—" if v is None or (isinstance(v, float) and np.isnan(v)) else f"{v:.{digits}f}".replace(".", ",")


def _table(df: pd.DataFrame) -> str:
    def cell(v):
        if isinstance(v, (float, np.floating)):
            return "—" if np.isnan(v) else f"{v:.2f}" if abs(v) < 10 else f"{v:.1f}"
        return SOURCES.get(v, str(v)) if isinstance(v, str) else str(v)
    rows = [" | ".join(df.columns), " | ".join("---" for _ in df.columns)]
    rows += [" | ".join(cell(v) for v in r) for r in df.itertuples(index=False)]
    return "\n".join(f"| {r} |" for r in rows) + "\n"


def answer(w: pd.DataFrame, b: pd.DataFrame, rv: pd.DataFrame, ev: pd.DataFrame, t: dict | None = None) -> str:
    """The short answer, every number read from the tables."""
    q2 = w[(w.origin == "Q2") & (w.source == "hanoi_network") & (w.unit == "% cao hơn")].iloc[0]
    m2 = w[w.item.str.startswith("Thêm thời tiết")].iloc[0]
    tet = rv[(rv.item == "Tết 2025")].set_index("source")
    q4m = b[b.origin == "Q4M"].iloc[0]
    tet_n = b[(b.origin == "Q4") & b.item.str.startswith("Tết 2025") & (b.source == "hanoi_network")].iloc[0]
    wk = b[(b.origin.str.startswith("Q1")) & (b.source == "hanoi_network")].iloc[0]
    supported_b = (tet.verdict == V.SUPPORTED).all()
    return "\n".join([
        "**Câu hỏi chính:** ô nhiễm PM2.5 ở Hà Nội xảy ra khi nào, và bao nhiêu phần do thời tiết, bao nhiêu phần do "
        "hoạt động con người?\n",
        f"- **Thời tiết: có tác động lớn, và kết quả vững.** Trong cùng mùa, ngày gió yếu và lớp biên ban ngày thấp "
        f"có PM2.5 cao hơn ngày ngược lại khoảng **{_f(q2.estimate, 0)} %** (CI {_f(q2.ci_low, 0)}–"
        f"{_f(q2.ci_high, 0)} %, mạng Hà Nội; kiểm định đã đăng ký), lặp lại ở trạm Đại sứ quán, còn đứng sau hiệu "
        f"chỉnh kiểm định nhiều lần và không đổi chiều qua các phương án. Ở trạm Đại sứ quán (2016–2025), thời tiết "
        f"hôm nay, mấy ngày trước và ban đêm làm tổng bình phương sai số của ln PM2.5 giảm "
        f"**{_f(100 * m2.estimate, 0)} %** so với chỉ biết tháng (R²_cv {_f(m2.estimate, 2)}, CI {_f(m2.ci_low, 2)}–"
        f"{_f(m2.ci_high, 2)}), trên năm mô hình chưa thấy.",
        _wind_blh_sentence(w, t),
        "- **So sánh thô làm sai lệch phần \"con người\".** "
        + (f"Tết 2025: so thô cho thấy giảm {_f(-tet.loc['hanoi_network', 'raw_effect'], 0)} % (mạng Hà Nội) và "
           f"{_f(-tet.loc['us_embassy', 'raw_effect'], 0)} % (Đại sứ quán); sau khi ghép theo thời tiết thì không còn "
           "giảm. Chênh lệch giữa hai cách là `supported` ở cả hai nguồn: phần lớn mức giảm thô đi cùng thời tiết "
           "và mức nền theo mùa (Tết 2025 rơi đúng lúc mức nền chuyển từ mùa đông sang mùa xuân, `data_card.md` "
           "5.24), không phải với việc nghỉ Tết. "
           + ("" if (tet.diff_kept_sign == "met").all() else
              "Chênh lệch này đổi dấu ở " + ", ".join(SOURCES[s] for s in tet.index[tet.diff_kept_sign != "met"])
              + " khi đổi cách ghép (bảng mục 4). ")
           if supported_b else "Kết quả Q4 (b) không được ủng hộ ở mọi nguồn. ")
        + "Khi gộp 5 năm (Q4M) chênh lệch cùng chiều nhưng CI chứa 0, nên đây là kết quả của một lần Tết.",
        f"- **Hoạt động con người: không phát hiện được tác động ở mức dữ liệu cho phép.** Trung bình 5 lần Tết ở Đại "
        f"sứ quán, mức giảm lớn hơn khoảng **{_f(q4m.largest_drop, 0)} %** không phù hợp với dữ liệu (cận xa nhất "
        f"qua mọi phương án: {_f(q4m.largest_drop_any_variant, 0)} %); thiết kế chỉ phát hiện được mức giảm từ khoảng "
        f"{_f(q4m.smallest_detectable_drop, 0)} % trở lên. Với một lần Tết ở mạng Hà Nội (2025), cận rộng: "
        f"{_f(tet_n.largest_drop, 0)} % ở phương án chính, {_f(tet_n.largest_drop_any_variant, 0)} % qua các cách ghép, "
        f"vì ước lượng đổi dấu giữa các cách ghép. Ngày thường so với cuối tuần: từ thấp hơn "
        f"{_f(wk.largest_drop, 0)} % đến cao hơn {_f(wk.largest_rise, 0)} %, không kết luận được chiều.",
        _activity_sentence(ev),
        _fire_sentence(ev),
        "- **Vì vậy câu \"bao nhiêu phần do con người\" không trả lời được bằng một tỷ lệ.** Dữ liệu chỉ cho phép nói: "
        f"ở trạm Đại sứ quán, kỳ Tết (trung bình 5 năm) không làm PM2.5 giảm quá khoảng {_f(q4m.largest_drop, 0)}–"
        f"{_f(q4m.largest_drop_any_variant, 0)} %. " + _tet_vs_weather(w, q4m) + " Ngoài ra, Tết có thể không phải một "
        "đợt giảm hoạt động đủ mạnh để kiểm câu hỏi này. "
        "Tác động của nguồn thải không giảm trong các đợt nghỉ (công nghiệp, đun nấu, nguồn nền) và của vận chuyển xa "
        "thì thiết kế này không đo được. Dấu vân tay nguồn thải (Q5) và nội thành so với ngoại thành (Q7) không làm "
        "(`problem.md` mục 4).\n",
    ])


def _dry_seasons(t: dict | None, source: str = "hanoi_network") -> list:
    """N6: the seasons that entered the dry-day comparison (K3 minimum), as written by night_blh."""
    if not t or "nb_q2" not in t:
        return []
    m = t["nb_q2"][(t["nb_q2"].contrast == NB_DRY_KEY) & (t["nb_q2"].source == source)]
    if not len(m) or not isinstance(m.seasons.iloc[0], str):
        return []
    return m.seasons.iloc[0].split()


def _rain_note(t: dict | None, source: str = "hanoi_network", show: int = 2) -> str:
    """The seasons where the two groups of the all-days NB comparison differ most in rainy days."""
    if not t or "nb_by_season" not in t:
        return ""
    m = t["nb_by_season"]
    m = m[(m.contrast == NB_ALL_KEY) & (m.source == source)].dropna(subset=["rain_share_bad", "rain_share_good"])
    if not len(m):
        return ""
    m = m.assign(gap=m.rain_share_bad - m.rain_share_good)
    m = m.reindex(m.gap.abs().sort_values(ascending=False).index).head(show)
    fewer = m.gap.iloc[0] < 0
    return (f"nhóm bất lợi {'ít' if fewer else 'nhiều'} ngày mưa hơn nhóm đối lập: "
            + ", ".join(f"{SEASON_VI.get(r.season, r.season)} {_f(100 * r.rain_share_bad, 0)} % so với "
                        f"{_f(100 * r.rain_share_good, 0)} %" for r in m.itertuples()))


def _wind_blh_sentence(w: pd.DataFrame, t: dict | None = None) -> str:
    """Y7, Y9: wind and the boundary layer separated (NB), the dry-day comparison first; numbers from the tables."""
    def row(item: str, source: str = "hanoi_network", exact: bool = True) -> pd.Series | None:
        m = w[(w.item == item if exact else w.item.str.startswith(item)) & (w.source == source)]
        return m.iloc[0] if len(m) else None

    every, dry, dry_e = row(NB_ALL), row(NB_DRY), row(NB_DRY, "us_embassy")
    wind = row("Gió, mỗi lần", exact=False)
    day, nblh = row("Lớp biên ban ngày", exact=False), row("Lớp biên ban đêm", exact=False)
    has_dry = dry is not None and not pd.isna(dry.estimate)
    if any(r is None for r in (wind, day, nblh)) or (every is None and not has_dry):
        return ""
    ci = lambda r: f"CI {_f(r.ci_low, 1)} đến {_f(r.ci_high, 1)} %"  # noqa: E731
    day_reading = ("không còn ủng hộ vế \"lớp biên ban ngày thấp\"" if day.ci_low <= 0 <= day.ci_high or day.estimate > 0
                   else "vẫn đi cùng chiều giả thuyết")
    parts = ["- **Tách gió khỏi lớp biên (NB, làm sau mọi kết quả).** Lớp biên đo **ban đêm** (0–6 giờ) mới là biến "
             "đi cùng sự tích tụ bụi."]
    if has_dry:
        seasons = _dry_seasons(t)
        left_out = [x for x in ("winter", "spring", "summer", "autumn") if x not in seasons]
        note = ("" if not seasons or not left_out else
                ", gộp " + ", ".join(SEASON_VI.get(x, x) for x in seasons) + "; "
                + ", ".join(SEASON_VI.get(x, x) for x in left_out) + " không đủ ngày khô nên không vào phép gộp")
        emb = (f"; Đại sứ quán {_f(dry_e.estimate, 0)} %, {ci(dry_e)}"
               if dry_e is not None and not pd.isna(dry_e.estimate) else "")
        parts.append(f"Chỉ xét ngày khô (mưa < 1 mm), ngày gió yếu và lớp biên ban đêm thấp có PM2.5 cao hơn "
                     f"**{_f(dry.estimate, 0)} %** ({ci(dry)}, mạng Hà Nội{note}{emb}).")
    if every is not None:
        rain = _rain_note(t)
        parts.append(("Tính cả ngày mưa (gộp đủ bốn mùa) thì là " if has_dry
                      else "Ngày gió yếu và lớp biên ban đêm thấp cao hơn ")
                     + f"{_f(every.estimate, 0)} %, nhưng con số đó gồm cả khác biệt về mưa"
                     + (f" ({rain})" if rain else "") + ".")
    parts.append(f"Trong hồi quy giữ cả mưa, mùa, cháy và hướng gió cố định (mạng Hà Nội), mỗi lần gấp đôi: gió "
                 f"{_f(wind.estimate, 1)} % ({ci(wind)}), lớp biên đêm {_f(nblh.estimate, 1)} % ({ci(nblh)}), lớp biên "
                 f"ngày {_f(day.estimate, 1)} % ({ci(day)}), tức {day_reading}. Lớp biên ban ngày là biến đại diện kém cho "
                 "sự tích tụ ban đêm: ngày nắng thì lớp biên buổi trưa cao, nhưng đêm quang mây làm mặt đất nguội nhanh. "
                 "Kết quả phù hợp với cơ chế đêm quang mây, lặng gió có nghịch nhiệt giữ bụi sát mặt đất, nhưng không "
                 "chứng minh cơ chế đó. Phán quyết đã đăng ký của Q2 giữ nguyên.")
    return " ".join(parts)


def _as_drop(percent_higher: float) -> float:
    """'bad is p % higher than good' read as 'good is d % lower than bad', the scale of a Tet drop."""
    return float(100 * (1 - 1 / (1 + percent_higher / 100)))


def _tet_vs_weather(w: pd.DataFrame, q4m: pd.Series) -> str:
    """Y9: the Tet bound of the embassy against the embassy's own weather contrast, both as drops."""
    same = " Không so với số của mạng Hà Nội, vì độ lớn của một hiệu ứng phụ thuộc nguồn đo (mục 8)."
    e = w[(w.origin == "Q2") & (w.source == "us_embassy") & (w.item == Q2_DAY)]
    if not len(e):
        return same.strip()
    e = e.iloc[0]
    d, lo, hi = _as_drop(e.estimate), _as_drop(e.ci_low), _as_drop(e.ci_high)
    t_lo, t_hi = q4m.largest_drop, q4m.largest_drop_any_variant
    head = (f"Ở cùng trạm, trong cùng mùa, ngày thời tiết tốt có PM2.5 thấp hơn ngày thời tiết xấu khoảng {_f(d, 0)} % "
            f"(CI {_f(lo, 0)}–{_f(hi, 0)} %, phép so chính của Q2). ")
    if lo > t_hi:
        tail = (f"Cả khoảng này lớn hơn mọi mức giảm của Tết còn phù hợp với dữ liệu ({_f(t_lo, 0)}–{_f(t_hi, 0)} %), "
                "nên ở trạm này thời tiết đi cùng biến động lớn hơn kỳ nghỉ.")
    else:
        tail = (f"Khoảng này chồng lên cận {_f(t_lo, 0)}–{_f(t_hi, 0)} % của Tết, nên không nói được thời tiết tác động "
                "mạnh hơn kỳ nghỉ.")
    return head + tail + same


def _ev(ev: pd.DataFrame, key: str) -> pd.Series | None:
    m = ev[ev.key == key]
    return m.iloc[0] if len(m) else None


def _activity_sentence(ev: pd.DataFrame) -> str:
    """Y6: did activity drop at Tet 2025 (AC), and can the method see a large drop (CV)."""
    no2, co = _ev(ev, "no2:tet_2025"), _ev(ev, "co:tet_2025")
    l20, l21 = _ev(ev, "lockdown_2020"), _ev(ev, "lockdown_2021")
    parts = ["- **Tết có thật sự là một đợt giảm hoạt động mạnh không?**"]
    if no2 is not None:
        seen = no2.reading != "no tracer drop seen"
        parts.append(f"Dịp Tết 2025, NO₂ (dấu hiệu giao thông) sau ghép thay đổi {_f(no2.estimate, 1)} % "
                     f"(CI {_f(no2.ci_low, 1)} đến {_f(no2.ci_high, 1)} %): "
                     + ("có thấy giảm." if seen else "không thấy giảm, nên Tết chưa kiểm được giả thuyết "
                                                     "\"hoạt động giảm thì PM2.5 giảm\"."))
    if co is not None:
        parts.append(f"CO thay đổi {_f(co.estimate, 1)} % (CI {_f(co.ci_low, 1)} đến {_f(co.ci_high, 1)} %).")
    if l21 is not None:
        runs, lower = int(l21.reference_runs), int(l21.reference_runs - l21.runs_not_lower)
        seen = l21.reading == "drop of lockdown size seen"
        parts.append(f"**Đối chứng dương:** đợt giãn cách 2021 ở Đại sứ quán có PM2.5 thấp hơn dự đoán của "
                     f"deweathering {_f(-l21.estimate, 1)} %, thấp hơn {lower}/{runs} đoạn cùng độ dài trong năm"
                     + (": phương pháp thấy được một đợt giảm hoạt động lớn và kéo dài." if seen else "."))
    if l20 is not None:
        parts.append(f"Đợt 1–22/4/2020 chỉ {_f(l20.estimate, 1)} %, không phân biệt được với các đoạn thường.")
    return " ".join(parts)


def _fire_sentence(ev: pd.DataFrame) -> str:
    """Y6: Q3, per region, as its tests read."""
    texts = {"upwind": "PM2.5 đi theo số điểm cháy phía đầu gió, phù hợp với khói được gió đưa tới",
             "other": "chỉ chuỗi điểm cháy **không** ở phía đầu gió vượt ngưỡng, gợi ý cháy và PM2.5 cùng tăng "
                      "theo một yếu tố chung (mùa, thời tiết) hơn là do khói bay tới",
             "none": "không chuỗi nào vượt ngưỡng ở phương án chính"}
    parts = ["- **Cháy (Q3, bản gọn).**"]
    for region, label in REGIONS.items():
        found = {}
        for source in SOURCES:
            up, other = _ev(ev, f"{source}:{region}:upwind"), _ev(ev, f"{source}:{region}:other")
            if up is None or other is None:
                continue
            row = up if up.reading == V.SUPPORTED else other if other.reading == V.SUPPORTED else None
            kind = "upwind" if row is up else "other" if row is other else "none"
            detail = "" if row is None else f"r {_f(row.estimate, 2)}, trễ {int(row.lag_hours)} giờ"
            found.setdefault(kind, []).append((SOURCES[source], detail))
        bits = []
        for kind, items in found.items():
            who = " và ".join(s for s, _ in items) if len(items) < len(SOURCES) else "cả hai nguồn"
            details = "; ".join(f"{s} {d}" for s, d in items if d)
            bits.append(f"{who}: {texts[kind]}" + (f" ({details})" if details else ""))
        parts.append(f"Vùng {label}: " + "; ".join(bits) + ".")
    return " ".join(parts)


SEASON_VI = {"winter": "mùa đông", "spring": "mùa xuân", "summer": "mùa hè", "autumn": "mùa thu"}


def advice(t: dict, b: pd.DataFrame) -> str:
    """Y8: recommendations, each with who, rule, number and limit."""
    rec = t["nb_rec"]
    lines = []
    warn = []
    for s in ("winter", "autumn", "spring", "summer"):
        g = rec[rec.season == s].set_index("cell")
        if "highest" in g.index:
            hi = g.loc["highest"]
            lo = g.loc["lowest"] if "lowest" in g.index else None
            warn.append(f"{SEASON_VI[s]}: ngày gió {hi.wind}, lớp biên ban đêm {hi.night_blh} có "
                        f"{_f(hi.share_above_50, 0)} % số ngày trên 50 µg/m³ (CI {_f(hi.ci_low_50, 0)}–"
                        f"{_f(hi.ci_high_50, 0)} %, {int(hi.days)} ngày; các năm khác ở Đại sứ quán "
                        f"{_f(hi.other_years_share_above_50, 0)} %)"
                        + (f", so với {_f(lo.share_above_50, 0)} % ở ngày gió {lo.wind}, lớp biên đêm {lo.night_blh}"
                           if lo is not None else ""))
        elif len(g):
            warn.append(f"{SEASON_VI[s]}: các ô thời tiết không khác nhau ({_f(g.share_above_50.max(), 0)} % số "
                        "ngày trên 50 µg/m³), nên không có quy tắc cảnh báo")
    limit = rec.limit.iloc[0] if len(rec) else ""
    lines.append("- **Cảnh báo ô nhiễm (cơ quan môi trường, trường học, người có bệnh hô hấp).** Quy tắc: ưu tiên cảnh "
                 "báo ngày gió yếu và lớp biên ban đêm thấp trong mùa đông và mùa thu. Số liệu (mạng Hà Nội): "
                 + "; ".join(warn) + f". **Giới hạn:** {limit}; muốn dùng thật phải kiểm lại trên thời tiết dự báo. "
                 "Mùa xuân chỉ có ít ngày và tỷ lệ khác nhiều giữa các năm.")
    tet = b[(b.origin == "Q4") & b.item.str.startswith("Tết 2025")].set_index("source")
    pooled = b[b.origin == "Q4M"]
    single = [f"khoảng **{_f(tet.loc[s, 'smallest_detectable_drop'], 0)} %** ở {SOURCES[s]}"
              for s in ("us_embassy", "hanoi_network")
              if s in tet.index and not pd.isna(tet.loc[s, "smallest_detectable_drop"])]
    if single and len(pooled):
        lines.append("- **Đánh giá chính sách (ví dụ vùng phát thải thấp).** Quy tắc: với dữ liệu kiểu này, một đợt "
                     "đơn lẻ (Tết 2025) phải làm PM2.5 giảm " + " và ".join(single) + " mới phát hiện được; gộp 5 đợt "
                     f"ở trạm Đại sứ quán thì khoảng **{_f(pooled.smallest_detectable_drop.iloc[0], 0)} %** (Q4M). Nên "
                     "lên kế hoạch đo trước: đủ trạm trong và ngoài vùng, nhiều đợt, có đối chứng theo thời tiết; và "
                     "kiểm NO₂ để biết hoạt động có giảm thật không (mục 1). **Giới hạn:** tính từ placebo của chính dự "
                     "án; số của hai nguồn không so độ lớn với nhau (mục 8); một thành phố.")
    return "\n".join(lines) + "\n"


def _scale_limit(t: dict) -> str:
    """DS2: how much the size of an effect depends on the source."""
    s = t["ds_scale"].set_index("item")
    if "predicted from Bland-Altman slope" not in s.index:
        return ""
    p = s.loc["predicted from Bland-Altman slope"]
    q2 = s.loc["Q2 weak wind + low BLH"] if "Q2 weak wind + low BLH" in s.index else None
    return ("- **Độ lớn của một hiệu ứng phụ thuộc nguồn đo.** Theo độ dốc Bland–Altman, một chênh lệch đo bằng mạng "
            f"Hà Nội lớn khoảng {_f(p.factor, 2)} lần (CI {_f(p.ci_low, 2)}–{_f(p.ci_high, 2)}) chênh lệch đo bằng "
            "trạm Đại sứ quán"
            + (f"; với Q2 tỷ số thực tế là {_f(q2.factor, 2)}" if q2 is not None else "")
            + ". So **chiều** của hiệu ứng giữa hai nguồn thì được, so **độ lớn** thì không; không nguồn nào là "
            "chuẩn.\n")


def _dw_tet_vs_q4m(explore: pd.DataFrame, b: pd.DataFrame) -> str:
    """Mean Tet residual of the deweathering model, set against the Q4M CI (read, not typed)."""
    mean = explore.loc[explore.year.astype(str) == "mean", "residual_pct"].iloc[0]
    q4m = b[b.origin == "Q4M"].iloc[0]
    inside = q4m.ci_low <= mean <= q4m.ci_high
    return (f"deweathering cho Tết trung bình {_f(mean, 1)} %, "
            + ("vẫn nằm trong CI của Q4M." if inside else "nằm ngoài CI của Q4M."))


def report(w: pd.DataFrame, b: pd.DataFrame, rv: pd.DataFrame, explore: pd.DataFrame, ev: pd.DataFrame,
           t: dict) -> str:
    bshow = b.drop(columns=["hypothesis"]).rename(columns={
        "estimate": "ước lượng %", "largest_drop": "giảm lớn nhất còn phù hợp %", "largest_rise": "tăng lớn nhất %",
        "smallest_detectable_drop": "giảm nhỏ nhất phát hiện được %",
        "largest_drop_any_variant": "giảm lớn nhất, mọi phương án %", "variants_kept_sign": "tiêu chí 1.6.2"})
    return "\n".join([
        "# Trả lời câu hỏi chính: thời tiết và hoạt động con người\n",
        "> File **sinh tự động** bởi `src/aqp/analysis/synthesis.py` (`aqp analysis synthesis`); đừng sửa tay. "
        "**Không có ước lượng hay phán quyết mới**: mọi con số đọc từ bảng của Q1, Q2, Q3, Q4, Q4M, deweathering, "
        "AC, CV và `reports/all_tests.csv`.\n",
        "## 1. Câu trả lời ngắn\n", answer(w, b, rv, ev, t),
        V.LEGEND,
        "## 2. Phía thời tiết\n",
        "`q_bh`: Benjamini–Hochberg trên mọi kiểm định (`reports/all_tests.md`). Hai số R²_cv không so trực tiếp "
        "được với nhau: khác trạm, khác giai đoạn, khác mốc (mùa so với tháng) và khác cách chia.\n", _table(w),
        "## 3. Phía hoạt động con người: đọc CI thành cận\n",
        "Âm là giảm. **Giảm lớn nhất còn phù hợp** = −cận dưới của CI 95 %: mức giảm lớn hơn không phù hợp với dữ "
        "liệu theo phương pháp đó. **Giảm nhỏ nhất phát hiện được**: tính từ phân bố placebo đã lưu; một mức giảm "
        "thật nhỏ hơn số này gần như không thể cho CI nằm dưới 0. **Mọi phương án**: cận xa nhất qua các phương án "
        "sensitivity; khi ước lượng đổi dấu giữa các phương án (tiêu chí 1.6.2 `not met`), chỉ nên tin cận này. Dòng "
        "Q1 là % xấp xỉ (chia CI của chênh lệch µg/m³ cho trung vị cuối tuần). Giả thuyết của Q1 là ngày thường "
        "**cao hơn**, của Q4, Q4M là **giảm**.\n", _table(bshow),
        "## 4. So thô và sau ghép theo thời tiết\n",
        "`diff` = (sau ghép − so thô) trên thang log; dương = so thô làm mức giảm trông lớn hơn thực tế. "
        "`diff_kept_sign`: tiêu chí 1.6.2 cho `diff` qua các cách ghép.\n", _table(rv),
        "## 5. Thăm dò (không phán quyết)\n",
        "Phần dư ngày Tết của mô hình deweathering (làm sau Q4 và Q4M). Khác chiều với ghép theo nhóm (Q4M), nên chỉ "
        "dùng để minh họa rằng ước lượng phụ thuộc phương pháp.\n", _table(explore),
        "## 6. Bằng chứng bổ sung: hoạt động có giảm không, phương pháp thấy được gì, cháy\n",
        "Chép nguyên từ `reports/activity_check/matching.csv` (AC, phương án chính), `reports/covid_check/periods.csv` "
        "(CV) và `reports/q3/tests.csv` (Q3, phương án chính); cột `reading` là cách đọc hoặc phán quyết của chính "
        "phân tích đó. Các phép kiểm này làm sau Q4 và Q4M.\n", _table(ev.drop(columns=["key"])),
        "## 7. Khuyến nghị\n",
        "Mỗi khuyến nghị gồm đối tượng, quy tắc, số liệu và giới hạn; số đọc từ `reports/night_blh/recommend.csv` "
        "(NB) và từ bảng mục 3.\n", advice(t, b),
        "## 8. Giới hạn khi đọc\n",
        "- **Cận chỉ đúng với phương pháp đã dùng.** Cận của Q4M dựa trên ghép theo nhóm thời tiết thô (2 mức) và "
        f"giả định sai số giữa các năm độc lập; {_dw_tet_vs_q4m(explore, b)}\n"
        "- **Một trạm cho chuỗi dài.** Các số 2016–2025 là của trạm Đại sứ quán.\n"
        "- **Thời tiết lấy từ một ô ERA5** cho cả thành phố; lớp biên là số của mô hình tái phân tích.\n"
        + _scale_limit(t) +
        "- **Không có thí nghiệm.** \"Phần thời tiết\" là mức PM2.5 thay đổi cùng thời tiết, không phải nhân quả "
        "chặt chẽ (mục 1.4).\n",
    ])


def run(root: Path) -> None:
    t = load(REPORTS_DIR)
    w, b, rv = weather(t), bounds(t), raw_vs_adjusted(t)
    explore = t["dw_tet"]
    ev = evidence(t)
    out = pd.concat([w.assign(table="weather"), b.assign(table="bounds"), rv.assign(table="raw_vs_adjusted"),
                     ev.drop(columns=["key"]).assign(table="evidence")], ignore_index=True)
    out.round(4).to_csv(REPORTS_DIR / "synthesis.csv", index=False, lineterminator="\n")
    (REPORTS_DIR / "synthesis.md").write_text(report(w, b, rv, explore, ev, t), encoding="utf-8", newline="\n")
    print(answer(w, b, rv, ev, t))
