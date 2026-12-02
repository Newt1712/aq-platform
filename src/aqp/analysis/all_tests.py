"""Every registered test in one table, with a multiple-testing correction and success criteria 1.6.1-1.6.2.

Reads the test tables written by the analyses (it computes no new estimate) and writes
    reports/all_tests.csv          one row per registered test (main variant, both sources)
    reports/success_criteria.csv   criterion 1.6.2 (direction kept over the variants) per test
    reports/all_tests.md           both, with how to read them

Rules
  S1 rows        Q1, Q2 (contrasts), Q3, Q4 (a, b), Q4M, Q6, DW: the main variant of each test with a verdict. Q4 (c) is a
                 rule on point estimates without an interval and is listed without p. Data checks (missingness)
                 and descriptive numbers are not tests and are left out.
  S2 scale       the interval is taken on the scale the analysis computed it on: log for ratios in % (Q2, Q4 (a),
                 Q4M effect), log already for Q4 (b) and Q4M diff, the raw scale otherwise. Q6 majority is
                 measured from its null 50 %.
  S3 p value     Q3: the permutation p of its block-shuffle null (one-sided, as registered). Others: APPROXIMATE,
                 two-sided, from the 95 % interval as if normal: se = width / (2 x 1.96),
                 p = 2 (1 - Phi(|estimate| / se)). The intervals are bootstrap or placebo percentiles and may be
                 asymmetric, so p is for ranking and the correction only; the verdicts stay those of the intervals.
  S4 correction  Benjamini-Hochberg (FDR 5 %) over ALL rows with a p (docs/problem.md 2.2), and again over the
                 rows of the registered primary verdicts only.
  S5 criteria    1.6.1: every primary test of Q1, Q2, Q4, Q6 has an estimate with a 95 % interval.
                 1.6.2: verdicts.direction_check on every variant table.

CLI: aqp analysis all-tests     (after q1, q2, q3, q4, q4m, q6, deweathering)
"""
from math import erfc, sqrt
from pathlib import Path

import numpy as np
import pandas as pd

from aqp.analysis import verdicts as V
from aqp.analysis.q6_exceedance import comparable
from aqp.config import REPORTS_DIR

Z = 1.959964
FDR = 0.05
COLUMNS = ["question", "test", "source", "role", "estimate", "ci_low", "ci_high", "unit", "verdict", "scale"]


def approx_p(estimate: float, low: float, high: float) -> float:
    """S3, on the analysis scale."""
    if not all(np.isfinite([estimate, low, high])):
        return np.nan
    se = (high - low) / (2 * Z)
    if se <= 0:
        return 1.0 if estimate == 0 else 0.0
    return erfc(abs(estimate) / se / sqrt(2))


def to_scale(x, scale: str):
    """S2: % ratio -> log, otherwise unchanged."""
    return np.log1p(np.asarray(x, dtype=float) / 100) if scale == "log_pct" else np.asarray(x, dtype=float)


def bh(p: pd.Series) -> pd.Series:
    """Benjamini-Hochberg adjusted p (q values); NaN stays NaN."""
    ok = p.dropna()
    if ok.empty:
        return pd.Series(np.nan, index=p.index)
    order = ok.sort_values()
    m = len(order)
    q = (order * m / np.arange(1, m + 1)).to_numpy()
    q = np.minimum.accumulate(q[::-1])[::-1].clip(max=1.0)
    return pd.Series(q, index=order.index).reindex(p.index)


# ---- S1: rows ------------------------------------------------------------------------------------------------
def _role(source: str, primary: bool = True) -> str:
    return ("primary" if primary else "secondary") if source == "hanoi_network" else "replication"


def rows_q1(t: pd.DataFrame) -> list:
    t = t[t.variant == "main"]
    return [{"question": "Q1", "test": r.test, "source": r.source, "role": _role(r.source), "estimate": r.difference,
             "ci_low": r.ci_low, "ci_high": r.ci_high, "unit": "µg/m³", "verdict": r.verdict, "scale": "raw"}
            for r in t.itertuples()]


def rows_q2(t: pd.DataFrame) -> list:
    t = t[t.variant == "main"]
    return [{"question": "Q2", "test": r.contrast, "source": r.source, "role": _role(r.source, r.role == "primary"),
             "estimate": r.percent, "ci_low": r.ci_low, "ci_high": r.ci_high, "unit": "%", "verdict": r.verdict,
             "scale": "log_pct"} for r in t.itertuples()]


def rows_q3(t: pd.DataFrame) -> list:
    """Upwind fires, main variant; the interval is that of r at L* (the verdict is the threshold rule)."""
    t = t[(t.variant == "main") & (t.series == "upwind")]
    return [{"question": "Q3", "test": f"fires {r.region}", "source": r.source,
             "role": _role(r.source, r.role == "main"), "estimate": r.r_max, "ci_low": r.ci_low,
             "ci_high": r.ci_high, "unit": "r", "verdict": r.verdict, "scale": "raw", "p_given": r.p_perm}
            for r in t.itertuples()]


def rows_q4(t: pd.DataFrame) -> list:
    out = []
    for r in t.itertuples():
        a = r.hypothesis == "a_decrease"
        primary = r.event == "tet_2025"
        out.append({"question": "Q4", "test": f"{r.hypothesis} {r.event}", "source": r.source,
                    "role": _role(r.source, primary and r.hypothesis != "c_dose_order"),
                    "estimate": r.estimate, "ci_low": r.ci_low, "ci_high": r.ci_high,
                    "unit": "%" if a else ("log" if r.hypothesis == "b_adjusted_smaller" else ""),
                    "verdict": r.verdict, "scale": "log_pct" if a else "raw"})
    return out


def rows_q4m(t: pd.DataFrame) -> list:
    m = t[t.variant == "main"].iloc[0]
    return [{"question": "Q4M", "test": "effect", "source": "us_embassy", "role": "primary", "estimate": m.effect,
             "ci_low": m.ci_low, "ci_high": m.ci_high, "unit": "%", "verdict": m.verdict, "scale": "log_pct"},
            {"question": "Q4M", "test": "diff (adjusted - raw)", "source": "us_embassy", "role": "secondary",
             "estimate": m["diff"], "ci_low": m.diff_ci_low, "ci_high": m.diff_ci_high, "unit": "log",
             "verdict": V.from_interval(m["diff"], m.diff_ci_low, m.diff_ci_high), "scale": "raw"}]


def rows_q6(t: pd.DataFrame) -> list:
    c = comparable(t[t.variant == "main"])
    return [{"question": "Q6", "test": r.test, "source": r.source,
             "role": _role(r.source, r.role == "primary"), "estimate": r.estimate, "ci_low": r.low,
             "ci_high": r.high, "unit": "điểm %", "scale": "raw",
             "verdict": r.verdict if r.test.startswith("majority") else r.comparison} for r in c.itertuples()]


def rows_dw(t: pd.DataFrame) -> list:
    return [{"question": "DW", "test": r.test, "source": "us_embassy", "role": "primary", "estimate": r.estimate,
             "ci_low": r.ci_low, "ci_high": r.ci_high, "unit": "R²", "verdict": r.verdict, "scale": "raw"}
            for r in t.itertuples()]


def collect(tables: dict) -> pd.DataFrame:
    rows = (rows_q1(tables["q1"]) + rows_q2(tables["q2"]) + rows_q3(tables["q3"]) + rows_q4(tables["q4"])
            + rows_q4m(tables["q4m"]) + rows_q6(tables["q6"]) + rows_dw(tables["dw"]))
    given = pd.DataFrame(rows).reindex(columns=["p_given"]).p_given.astype(float)
    df = pd.DataFrame(rows)[COLUMNS]
    p = []
    for r, g in zip(df.itertuples(), given):
        e, lo, hi = (to_scale(v, r.scale) for v in (r.estimate, r.ci_low, r.ci_high))
        p.append(g if np.isfinite(g) else approx_p(float(e), float(lo), float(hi)) if "dose" not in r.test
                 else np.nan)
    df["p_approx"] = p
    df["q_bh_all"] = bh(df.p_approx)
    primary = df.role == "primary"
    df["q_bh_primary"] = bh(df.p_approx.where(primary))
    df["below_fdr_all"] = df.q_bh_all < FDR
    return df


# ---- S5: criteria --------------------------------------------------------------------------------------------
def criteria(tables: dict) -> pd.DataFrame:
    parts = [
        ("Q1", V.direction_check(tables["q1"], ["source", "test"], "difference", "ci_low", "ci_high")),
        ("Q2", V.direction_check(tables["q2"], ["source", "role"], "percent", "ci_low", "ci_high")
         .rename(columns={"role": "test"})),
        ("Q3", V.direction_check(tables["q3"][(tables["q3"].series == "upwind") & (tables["q3"].role == "main")],
                                 ["source", "region"], "r_ref", "ci_low", "ci_high").rename(columns={"region": "test"})),
        ("Q4", V.direction_check(tables["q4_matching"], ["event", "source"], "effect", "ci_low", "ci_high")
         .rename(columns={"event": "test"})),
        ("Q4M", V.direction_check(tables["q4m"].assign(test="effect", source="us_embassy"), ["source", "test"],
                                  "effect", "ci_low", "ci_high")),
        ("Q6", V.direction_check(comparable(tables["q6"]), ["source", "test"], "estimate", "low", "high")),
    ]
    return pd.concat([c.assign(question=q) for q, c in parts], ignore_index=True)[
        ["question", "test", "source", "main_estimate", "variants", "same_sign", "without_estimate", "flipped",
         "ci_contains_0", "criterion_1_6_2"]]


def criterion_1(df: pd.DataFrame) -> pd.DataFrame:
    p = df[df.question.isin(["Q1", "Q2", "Q4", "Q6"]) & (df.role == "primary") & ~df.test.str.contains("dose")]
    have = p[["estimate", "ci_low", "ci_high"]].apply(np.isfinite).all(axis=1)
    return pd.DataFrame([{"question": q, "primary_tests": int((p.question == q).sum()),
                          "with_ci": int(have[p.question == q].sum())} for q in ["Q1", "Q2", "Q4", "Q6"]])


# ---- report --------------------------------------------------------------------------------------------------
def _table(df: pd.DataFrame) -> str:
    def cell(v):
        if isinstance(v, (float, np.floating)):
            return "—" if np.isnan(v) else f"{v:.2f}" if abs(v) >= 1 else f"{v:.3g}"
        return str(v)
    rows = [" | ".join(df.columns), " | ".join("---" for _ in df.columns)]
    rows += [" | ".join(cell(v) for v in r) for r in df.itertuples(index=False)]
    return "\n".join(f"| {r} |" for r in rows) + "\n"


def report(df: pd.DataFrame, crit: pd.DataFrame, c1: pd.DataFrame) -> str:
    n, n_sup = len(df), int((df.verdict == V.SUPPORTED).sum())
    with_p = df.p_approx.notna()
    below = int(df.below_fdr_all.sum())
    lost = df[(df.verdict == V.SUPPORTED) & with_p & ~df.below_fdr_all]
    kept = int((crit.criterion_1_6_2 == "met").sum())
    show = df.drop(columns=["scale"])
    return "\n".join([
        "# Mọi kiểm định đã đăng ký, hiệu chỉnh kiểm định nhiều lần và tiêu chí thành công\n",
        "> File **sinh tự động** bởi `src/aqp/analysis/all_tests.py` (`aqp analysis all-tests`); đừng sửa tay. "
        "Không tính ước lượng mới: chỉ đọc bảng kiểm định của từng câu hỏi.\n",
        V.LEGEND,
        "## 1. Mọi kiểm định (phương án chính)\n",
        f"{n} kiểm định, {n_sup} `supported`. `role`: **primary** = phán quyết đã đăng ký; **secondary** = kết quả "
        "phụ hoặc ca thứ hai; **replication** = lặp lại trên trạm Đại sứ quán.\n",
        "`p_approx` của Q3 là p hoán vị của null xáo khối (một phía, như đăng ký); của các câu khác là **xấp xỉ**: "
        "suy từ CI 95 % như thể phân phối chuẩn, trên thang mà phân tích tính CI (log cho "
        "tỷ lệ %). CI là phân vị bootstrap hoặc placebo, có thể lệch hai phía, nên p chỉ dùng để xếp hạng và hiệu "
        "chỉnh; **phán quyết vẫn là của CI**. `q_bh_all`: Benjamini–Hochberg trên mọi dòng có p; `q_bh_primary`: "
        f"chỉ trên các phán quyết chính. FDR {FDR:.0%}.\n",
        _table(show),
        "## 2. Sau hiệu chỉnh\n",
        f"- {below}/{int(with_p.sum())} kiểm định có `q_bh_all` < {FDR:.0%}.",
        ("- Kiểm định `supported` mà **không** còn dưới FDR sau hiệu chỉnh: "
         + ", ".join(f"{r.question} {r.test} ({r.source})" for r in lost.itertuples()) + "."
         if len(lost) else "- Mọi kiểm định `supported` vẫn dưới FDR sau hiệu chỉnh."),
        "- Hiệu chỉnh không đổi được kết luận của các kiểm định `not supported`: chúng đã không đủ bằng chứng "
        "trước khi hiệu chỉnh.\n",
        "## 3. Tiêu chí thành công 1.6.1: có con số và CI 95 %\n", _table(c1),
        "## 4. Tiêu chí thành công 1.6.2: kết luận không đổi chiều\n",
        "Đạt khi mọi phương án (tầng core, `qc == ok`, cách chia nhóm thời tiết, các khóa ghép khác…) cho ước lượng "
        "cùng dấu với phương án chính. Dấu của một ước lượng có CI chứa 0 có thể chỉ là nhiễu, nên cột "
        "`ci_contains_0` đi kèm. Q4M không thuộc tiêu chí 1.6 (làm sau), ghi để tham khảo.\n",
        f"{kept}/{len(crit)} dòng đạt.\n", _table(crit),
    ])


def load(reports: Path) -> dict:
    r = lambda name: pd.read_csv(reports / name)  # noqa: E731
    return {"q1": r("q1/tests.csv"), "q2": r("q2/contrasts.csv"), "q3": r("q3/tests.csv"), "q4": r("q4/tests.csv"),
            "q4_matching": r("q4/matching.csv"), "q4m": r("q4m/tests.csv"), "q6": r("q6/tests.csv"),
            "dw": r("deweathering/tests.csv")}


def run(root: Path) -> None:
    tables = load(REPORTS_DIR)
    df, crit = collect(tables), criteria(tables)
    c1 = criterion_1(df)
    df.round(6).to_csv(REPORTS_DIR / "all_tests.csv", index=False, lineterminator="\n")
    crit.round(4).to_csv(REPORTS_DIR / "success_criteria.csv", index=False, lineterminator="\n")
    (REPORTS_DIR / "all_tests.md").write_text(report(df, crit, c1), encoding="utf-8", newline="\n")
    print(df[["question", "test", "source", "role", "verdict", "p_approx", "q_bh_all"]].round(4).to_string(index=False))
    print(crit[["question", "test", "source", "criterion_1_6_2", "flipped"]].to_string(index=False))
