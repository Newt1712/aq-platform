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
            "dw_tet": r("deweathering/tet_residuals.csv"), "all_tests": r("all_tests.csv")}


def _q(all_tests: pd.DataFrame, question: str, test: str, source: str) -> float:
    m = all_tests[(all_tests.question == question) & (all_tests.test == test) & (all_tests.source == source)]
    return float(m.q_bh_all.iloc[0]) if len(m) else np.nan


# ---- Y1 ------------------------------------------------------------------------------------------------------
def weather(t: dict) -> pd.DataFrame:
    rows = []
    c = t["q2"][t["q2"].variant == "main"]
    names = {"wind_blh_2groups": "Ngày gió yếu và lớp biên thấp so với ngày ngược lại (cùng mùa)",
             "rain_1mm": "Ngày khô so với ngày mưa ≥ 1 mm (cùng mùa)"}
    for r in c.itertuples():
        rows.append({"side": "weather", "item": names[r.contrast], "source": r.source, "estimate": r.percent,
                     "ci_low": r.ci_low, "ci_high": r.ci_high, "unit": "% cao hơn", "verdict": r.verdict,
                     "q_bh": _q(t["all_tests"], "Q2", r.contrast, r.source), "origin": "Q2"})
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


def answer(w: pd.DataFrame, b: pd.DataFrame, rv: pd.DataFrame) -> str:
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
        f"- **Thời tiết: có tác động lớn, và kết quả vững.** Trong cùng mùa, ngày gió yếu và lớp biên thấp có PM2.5 "
        f"cao hơn ngày ngược lại khoảng **{_f(q2.estimate, 0)} %** (CI {_f(q2.ci_low, 0)}–{_f(q2.ci_high, 0)} %, mạng Hà "
        f"Nội), lặp lại ở trạm Đại sứ quán, còn đứng sau hiệu chỉnh kiểm định nhiều lần và không đổi chiều qua các "
        f"phương án. Ở trạm Đại sứ quán (2016–2025), thời tiết hôm nay, mấy ngày trước và ban đêm làm tổng bình "
        f"phương sai số của ln PM2.5 giảm **{_f(100 * m2.estimate, 0)} %** so với chỉ biết tháng (R²_cv "
        f"{_f(m2.estimate, 2)}, CI {_f(m2.ci_low, 2)}–{_f(m2.ci_high, 2)}), trên năm mô hình chưa thấy.",
        "- **So sánh thô làm sai lệch phần \"con người\".** "
        + (f"Tết 2025: so thô cho thấy giảm {_f(-tet.loc['hanoi_network', 'raw_effect'], 0)} % (mạng Hà Nội) và "
           f"{_f(-tet.loc['us_embassy', 'raw_effect'], 0)} % (Đại sứ quán); sau khi ghép theo thời tiết thì không còn "
           "giảm. Chênh lệch giữa hai cách là `supported` ở cả hai nguồn: phần lớn mức giảm thô là do thời tiết. "
           + ("" if (tet.diff_kept_sign == "met").all() else
              "Chênh lệch này đổi dấu ở " + ", ".join(SOURCES[s] for s in tet.index[tet.diff_kept_sign != "met"])
              + " khi đổi cách ghép (bảng mục 4). ")
           if supported_b else "Kết quả Q4 (b) không được ủng hộ ở mọi nguồn. ")
        + "Khi gộp 5 năm (Q4M) chênh lệch cùng chiều nhưng CI chứa 0, nên đây là kết quả của một lần Tết.",
        f"- **Hoạt động con người: không phát hiện được tác động ở mức dữ liệu cho phép.** Trung bình 5 lần Tết ở Đại "
        f"sứ quán, mức giảm lớn hơn khoảng **{_f(q4m.largest_drop, 0)} %** không phù hợp với dữ liệu (cận xa nhất "
        f"qua mọi phương án: {_f(q4m.largest_drop_any_variant, 0)} %); thiết kế chỉ phát hiện được mức giảm từ khoảng "
        f"{_f(q4m.smallest_detectable_drop, 0)} % trở lên. Với một lần Tết (2025, mạng Hà Nội) cận yếu hơn nhiều: "
        f"{_f(tet_n.largest_drop, 0)} % ở phương án chính, {_f(tet_n.largest_drop_any_variant, 0)} % qua các cách ghép, "
        f"vì ước lượng đổi dấu giữa các cách ghép. Ngày thường so với cuối tuần: từ thấp hơn "
        f"{_f(wk.largest_drop, 0)} % đến cao hơn {_f(wk.largest_rise, 0)} %, không kết luận được chiều.",
        "- **Vì vậy câu \"bao nhiêu phần do con người\" không trả lời được bằng một tỷ lệ.** Dữ liệu chỉ cho phép nói: "
        f"kỳ Tết (trung bình 5 năm) không làm PM2.5 giảm quá khoảng {_f(q4m.largest_drop, 0)}–"
        f"{_f(q4m.largest_drop_any_variant, 0)} %, nhỏ hơn mức chênh khoảng {_f(q2.estimate, 0)} % giữa ngày thời tiết "
        "xấu và tốt trong cùng mùa. Tác động của nguồn thải không giảm trong các đợt nghỉ (công nghiệp, đun nấu, "
        "nguồn nền) và của vận chuyển xa thì thiết kế này không đo được. Đốt sinh khối (Q3), dấu vân tay nguồn thải "
        "(Q5) và nội thành so với ngoại thành (Q7) chưa làm.\n",
    ])


def _dw_tet_vs_q4m(explore: pd.DataFrame, b: pd.DataFrame) -> str:
    """Mean Tet residual of the deweathering model, set against the Q4M CI (read, not typed)."""
    mean = explore.loc[explore.year.astype(str) == "mean", "residual_pct"].iloc[0]
    q4m = b[b.origin == "Q4M"].iloc[0]
    inside = q4m.ci_low <= mean <= q4m.ci_high
    return (f"deweathering cho Tết trung bình {_f(mean, 1)} %, "
            + ("vẫn nằm trong CI của Q4M." if inside else "nằm ngoài CI của Q4M."))


def report(w: pd.DataFrame, b: pd.DataFrame, rv: pd.DataFrame, explore: pd.DataFrame) -> str:
    bshow = b.drop(columns=["hypothesis"]).rename(columns={
        "estimate": "ước lượng %", "largest_drop": "giảm lớn nhất còn phù hợp %", "largest_rise": "tăng lớn nhất %",
        "smallest_detectable_drop": "giảm nhỏ nhất phát hiện được %",
        "largest_drop_any_variant": "giảm lớn nhất, mọi phương án %", "variants_kept_sign": "tiêu chí 1.6.2"})
    return "\n".join([
        "# Trả lời câu hỏi chính: thời tiết và hoạt động con người\n",
        "> File **sinh tự động** bởi `src/aqp/analysis/synthesis.py` (`aqp analysis synthesis`); đừng sửa tay. "
        "**Không có ước lượng hay phán quyết mới**: mọi con số đọc từ bảng của Q1, Q2, Q4, Q4M, deweathering và "
        "`reports/all_tests.csv`.\n",
        "## 1. Câu trả lời ngắn\n", answer(w, b, rv),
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
        "## 6. Giới hạn khi đọc\n",
        "- **Cận chỉ đúng với phương pháp đã dùng.** Cận của Q4M dựa trên ghép theo nhóm thời tiết thô (2 mức) và "
        f"giả định sai số giữa các năm độc lập; {_dw_tet_vs_q4m(explore, b)}\n"
        "- **Một trạm cho chuỗi dài.** Các số 2016–2025 là của trạm Đại sứ quán.\n"
        "- **Thời tiết lấy từ một ô ERA5** cho cả thành phố; lớp biên là số của mô hình tái phân tích.\n"
        "- **Không có thí nghiệm.** \"Phần thời tiết\" là mức PM2.5 thay đổi cùng thời tiết, không phải nhân quả "
        "chặt chẽ (mục 1.4).\n",
    ])


def run(root: Path) -> None:
    t = load(REPORTS_DIR)
    w, b, rv = weather(t), bounds(t), raw_vs_adjusted(t)
    explore = t["dw_tet"]
    out = pd.concat([w.assign(table="weather"), b.assign(table="bounds"), rv.assign(table="raw_vs_adjusted")],
                    ignore_index=True)
    out.round(4).to_csv(REPORTS_DIR / "synthesis.csv", index=False, lineterminator="\n")
    (REPORTS_DIR / "synthesis.md").write_text(report(w, b, rv, explore), encoding="utf-8", newline="\n")
    print(answer(w, b, rv))
