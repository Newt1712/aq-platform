"""One vocabulary for the verdicts of every registered test (docs/problem.md 2.2).

A 95 % interval that contains 0 is ABSENCE of evidence, not evidence against the hypothesis, so it never gets
the word "rejected". The decision rules registered in docs/problem.md are unchanged: "supported" is exactly
the old "not rejected"; the old "hypothesis rejected" is split into "not supported" and "contradicted".

  interval rules (the hypothesis says the estimate is on the side `direction` of 0)
    supported      the whole interval and the estimate are on the side of the hypothesis
    not supported  the interval contains 0, the estimate is on the other side, or there is no interval
    contradicted   the whole interval and the estimate are on the other side
  point rules (a rule registered on the point estimate only: Q1 season, Q6 majority, Q4 (c))
    consistent     the point estimate is on the side of the hypothesis
    inconsistent   it is not; a point rule never "supports", because it has no interval

V1 direction check (success criterion 1.6.2): the conclusion "keeps its direction" when every variant of a
   test (core tier, qc == ok, other weather groups, ...) gives an estimate of the same sign as the main one.
   A variant without an estimate is counted apart. The sign of an estimate whose interval contains 0 is the
   sign of noise as much as of an effect, so the number of such variants is reported with the check.
"""
import numpy as np
import pandas as pd

SUPPORTED, NOT_SUPPORTED, CONTRADICTED = "supported", "not supported", "contradicted"
CONSISTENT, INCONSISTENT = "consistent", "inconsistent"

LEGEND = ("**Nhãn kết luận** (dùng chung cho mọi câu hỏi, `src/aqp/analysis/verdicts.py`): `supported` = cả CI "
          "và ước lượng nằm về phía giả thuyết; `not supported` = CI chứa 0 (không đủ bằng chứng, **không** có "
          "nghĩa là giả thuyết sai); `contradicted` = cả CI nằm về phía ngược lại. Tiêu chí chỉ dựa trên điểm "
          "ước lượng: `consistent` / `inconsistent`. Ngưỡng quyết định giữ nguyên như đã đăng ký; nhãn cũ "
          "\"hypothesis rejected\" được tách thành `not supported` và `contradicted` (2026-12-02).\n")


def _finite(*values) -> bool:
    return all(v is not None and np.isfinite(v) for v in values)


def from_interval(estimate: float, low: float, high: float, direction: int = 1) -> str:
    if not _finite(estimate, low, high):
        return NOT_SUPPORTED
    e, a, b = direction * estimate, direction * low, direction * high
    lo, hi = min(a, b), max(a, b)
    if lo > 0 and e > 0:
        return SUPPORTED
    if hi < 0 and e < 0:
        return CONTRADICTED
    return NOT_SUPPORTED


def from_point(estimate: float, direction: int = 1) -> str:
    return CONSISTENT if _finite(estimate) and direction * estimate > 0 else INCONSISTENT


def combine(labels) -> str:
    """A hypothesis made of several comparisons that must ALL hold (Q6 winter)."""
    labels = list(labels)
    if labels and all(x == SUPPORTED for x in labels):
        return SUPPORTED
    return CONTRADICTED if CONTRADICTED in labels else NOT_SUPPORTED


def direction_check(df: pd.DataFrame, by: list, estimate: str, low: str, high: str, variant: str = "variant",
                    main: str = "main") -> pd.DataFrame:
    """V1: one row per group of `by`."""
    rows = []
    for key, g in df.groupby(by, sort=False, dropna=False):
        key = key if isinstance(key, tuple) else (key,)
        m = g[g[variant] == main]
        if m.empty or not _finite(m[estimate].iloc[0]):
            continue
        sign = np.sign(m[estimate].iloc[0])
        other = g[g[variant] != main]
        have = other[np.isfinite(other[estimate].astype(float))]
        flipped = have[np.sign(have[estimate]) != sign][variant].tolist()
        with_zero = have[(have[low] <= 0) & (have[high] >= 0)]
        rows.append({**dict(zip(by, key)), "main_estimate": m[estimate].iloc[0], "variants": len(other),
                     "without_estimate": len(other) - len(have), "same_sign": len(have) - len(flipped),
                     "flipped": " ".join(map(str, flipped)), "ci_contains_0": len(with_zero),
                     "criterion_1_6_2": "met" if not flipped else "not met"})
    return pd.DataFrame(rows)


def direction_lines(check: pd.DataFrame, by: list) -> str:
    """Markdown bullet lines for a report."""
    out = []
    for r in check.itertuples(index=False):
        name = " · ".join(str(getattr(r, b)) for b in by)
        state = "**đạt**" if r.criterion_1_6_2 == "met" else f"**không đạt** (đổi dấu: {r.flipped})"
        out.append(f"- {name}: {state}; {r.same_sign}/{r.variants} phương án cùng dấu với phương án chính, "
                   f"{r.ci_contains_0} phương án có CI chứa 0"
                   + (f", {r.without_estimate} không có ước lượng" if r.without_estimate else "") + ".")
    return ("**Tiêu chí thành công 1.6.2** (kết luận không đổi chiều khi đổi tầng trạm, mức QC, cách chia nhóm "
            "thời tiết; mọi phương án cùng dấu với phương án chính). Dấu của một ước lượng có CI chứa 0 có thể "
            "chỉ là nhiễu.\n\n" + "\n".join(out) + "\n")
