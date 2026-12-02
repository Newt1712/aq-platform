"""Matching (Q4M) against deweathering residuals on the same periods without an event (docs/problem.md 2.1, "MC").

A NEW analysis, made after Q4, Q4M and deweathering; it changes no verdict. Writes reports/method_check.md and
reports/method_check/{windows,summary,injection}.csv.

Rules
  M1 periods     every placebo period of the Q4M main variant (years, keys, window and keep rule of Q4M).
                 m = matched effect (log); w = mean out-of-sample M2 residual (data/processed/deweathered.parquet)
                 on exactly the matched days of the period. The real Tet periods are computed the same way.
  M2 injection   y of the period's days + ln(1 + DELTA); both estimates must move by exactly ln(1 + DELTA)
                 (max error < 1e-9), because neither method uses the period's own PM2.5 as its reference.
  M3 near Tet    centre of the period within NEAR_DAYS of that year's lunar new year day; a year with fewer than
                 MIN_NEAR such periods uses all of its periods (noted).
  M4 errors      per method on the placebo periods (true effect 0): mean, sd, rmse; all periods and near Tet;
                 correlation of m and w.
  M5 gap         g = m - w. G = mean over the years of g at Tet. Reference: one near-Tet period drawn per year,
                 mean g, DRAWS times. share = fraction of draws >= G; inside [0.025, 0.975] -> "typical for the
                 time of year", else "unusual at Tet". Periods overlap: a description, not a corrected test.

CLI: aqp analysis method-check     (after q4m and deweathering; a few minutes)
"""
from pathlib import Path

import numpy as np
import pandas as pd

from aqp.analysis import q4m_tet_years as Q
from aqp.analysis.q4_holidays import effects, pct, placebo_starts
from aqp.analysis.stats import SEED
from aqp.config import REPORTS_DIR

DELTA = -0.20
NEAR_DAYS = 21
MIN_NEAR = 5
DRAWS = 10_000
OUT = "method_check"


def residuals(root: Path) -> pd.DataFrame:
    d = pd.read_parquet(root / "processed" / "deweathered.parquet")
    d["date"] = pd.to_datetime(d.date)
    return d.set_index("date")[["y", "residual_M2"]]


def one_period(st: pd.DataFrame, res: pd.Series, start: pd.Timestamp, special: set, delta: float | None = None):
    """(m, w, matched dates) for the period starting at `start`; delta = injected change (M2)."""
    end = start + pd.Timedelta(days=2 * Q.HALF)
    if delta is not None:
        st = st.copy()
        inside = st.date.between(start, end)
        st.loc[inside, "y"] = st.loc[inside, "y"] + np.log1p(delta)
    e = effects(st, start, end, (Q.HALF,), Q.MAIN_KEYS, special)
    if e is None or not e["matched"]:
        return None
    dates = st.date.loc[e["index"]]
    r = res.reindex(dates.to_numpy())
    if delta is not None:
        r = r + np.log1p(delta)
    return e["adj"], float(r.mean()), int(r.notna().sum()), int(e["matched"])


def periods(st: pd.DataFrame, res: pd.Series, years: list, special: set, new_years: dict = Q.LUNAR_NEW_YEAR,
            delta: float | None = None) -> pd.DataFrame:
    """M1 for every kept placebo period and the real Tet of each year."""
    rows = []
    for year in years:
        start, end, day = Q.tet_period(year, new_years)
        needed = Q.matched_count(st, start, end, (Q.HALF,), Q.MAIN_KEYS, special)
        first, last = Q.placebo_range(year)
        for s in placebo_starts(2 * Q.HALF + 1, special, first, last):
            out = one_period(st, res, s, special, delta)
            if out is None or out[3] < max(Q.PLACEBO_SHARE * needed, 1):
                continue
            rows.append({"year": year, "start": s, "kind": "placebo", "m": out[0], "w": out[1], "w_days": out[2],
                         "matched": out[3], "days_from_tet": (s + pd.Timedelta(days=Q.HALF) - day).days})
        out = one_period(st, res, start, special, delta)
        rows.append({"year": year, "start": start, "kind": "tet", "m": out[0], "w": out[1], "w_days": out[2],
                     "matched": out[3], "days_from_tet": 0})
    df = pd.DataFrame(rows)
    df["g"] = df.m - df.w
    df["near_tet"] = df.days_from_tet.abs() <= NEAR_DAYS
    return df


def near_sets(df: pd.DataFrame) -> tuple:
    """M3 -> (per-year placebo frames used as the near-Tet reference, years that fell back to all periods)."""
    sets, fallback = {}, []
    for year, g in df[df.kind == "placebo"].groupby("year"):
        near = g[g.near_tet]
        if len(near) < MIN_NEAR:
            fallback.append(int(year))
            near = g
        sets[int(year)] = near
    return sets, fallback


def errors(df: pd.DataFrame, sets: dict) -> pd.DataFrame:
    """M4."""
    p = df[df.kind == "placebo"].dropna(subset=["m", "w"])
    near = pd.concat(sets.values()).dropna(subset=["m", "w"])
    rows = []
    for label, part in (("all placebo periods", p), ("near Tet", near)):
        for method in ("m", "w"):
            x = part[method].to_numpy()
            rows.append({"periods": label, "method": "matching" if method == "m" else "deweathering", "n": len(x),
                         "mean_pct": pct(x.mean()), "sd_log": float(x.std(ddof=1)),
                         "rmse_log": float(np.sqrt(np.mean(x ** 2))),
                         "corr_m_w": float(np.corrcoef(part.m, part.w)[0, 1])})
    return pd.DataFrame(rows)


def gap(df: pd.DataFrame, sets: dict, draws: int = DRAWS, seed: int = SEED) -> dict:
    """M5."""
    tet = df[df.kind == "tet"].set_index("year")
    years = sorted(sets)
    G = float(tet.loc[years, "g"].mean())
    rng = np.random.default_rng(seed)
    sims = np.mean([rng.choice(sets[y].g.dropna().to_numpy(), size=draws) for y in years], axis=0)
    share = float((sims >= G).mean())
    q = np.quantile(sims, [0.025, 0.5, 0.975])
    return {"tet_gap_log": G, "tet_matching_pct": pct(tet.loc[years, "m"].mean()),
            "tet_deweathering_pct": pct(tet.loc[years, "w"].mean()), "reference_q2_5": float(q[0]),
            "reference_median": float(q[1]), "reference_q97_5": float(q[2]), "share_of_draws_at_or_above": share,
            "reading": "typical for the time of year" if 0.025 <= share <= 0.975 else "unusual at Tet"}


def injection(base: pd.DataFrame, shifted: pd.DataFrame, delta: float = DELTA) -> pd.DataFrame:
    """M2: how far each method is from moving by exactly ln(1 + delta)."""
    key = ["year", "start", "kind"]
    j = base.merge(shifted, on=key, suffixes=("", "_inj"))
    k = np.log1p(delta)
    return pd.DataFrame([{"method": name, "delta_pct": 100 * delta, "periods": len(j),
                          "max_abs_error": float(np.nanmax(np.abs(j[f"{c}_inj"] - j[c] - k))),
                          "same_matched_days": bool((j.matched == j.matched_inj).all())}
                         for name, c in (("matching", "m"), ("deweathering", "w"))])


def _table(df: pd.DataFrame) -> str:
    def cell(v):
        if isinstance(v, (float, np.floating)):
            return "—" if np.isnan(v) else f"{v:.3g}"
        return str(v)
    rows = [" | ".join(df.columns), " | ".join("---" for _ in df.columns)]
    rows += [" | ".join(cell(v) for v in r) for r in df.itertuples(index=False)]
    return "\n".join(f"| {r} |" for r in rows) + "\n"


def report(df: pd.DataFrame, err: pd.DataFrame, g: dict, inj: pd.DataFrame, fallback: list, y_gap: float) -> str:
    tet = df[df.kind == "tet"][["year", "matched", "w_days", "m", "w", "g"]].assign(
        matching_pct=lambda t: t.m.map(pct), deweathering_pct=lambda t: t.w.map(pct))
    near = err[err.periods == "near Tet"].set_index("method")
    better = near.rmse_log.idxmin()
    by_year = (df[df.kind == "placebo"].groupby(["year", "near_tet"])
               .agg(periods=("g", "size"), m_mean=("m", "mean"), w_mean=("w", "mean"), g_mean=("g", "mean"))
               .reset_index())
    far = by_year[~by_year.near_tet].set_index("year").w_mean
    far_m = by_year[~by_year.near_tet].set_index("year").m_mean
    return "\n".join([
        "# So hai phương pháp trên đợt không có sự kiện: ghép theo nhóm và phần dư deweathering\n",
        "> File **sinh tự động** bởi `src/aqp/analysis/method_check.py` (`aqp analysis method-check`); đừng sửa tay. "
        "Cách tính chốt trong `docs/problem.md` mục 2.1 (\"MC\") trước khi tính. Làm **sau** Q4, Q4M và "
        "deweathering; không đổi phán quyết nào.\n",
        "Trạm Đại sứ quán, 5 năm của Q4M. Mỗi đợt 9 ngày: `m` = ước lượng ghép, `w` = phần dư trung bình của "
        "deweathering trên **đúng các ngày ghép được** (thang log). Trên đợt placebo, sự thật là 0, nên mọi giá trị "
        "khác 0 là sai số.\n",
        "## 1. Kết luận\n",
        f"- **Cấy tác động không phân biệt được hai phương pháp:** cấy {100 * DELTA:.0f} % vào mọi đợt thì cả hai dịch "
        f"đúng ln(1 {DELTA:+.2f}) (sai lệch lớn nhất {inj.max_abs_error.max():.1e}), vì cả hai không dùng PM2.5 của "
        "chính đợt làm mốc.",
        f"- **Ở thời điểm Tết, {('phương pháp ghép' if better == 'matching' else 'deweathering')} có RMSE thấp hơn** "
        f"(ghép {near.loc['matching', 'rmse_log']:.3f}, deweathering {near.loc['deweathering', 'rmse_log']:.3f} trên "
        "thang log). "
        f"Độ lệch trung bình: ghép {near.loc['matching', 'mean_pct']:+.1f} %, deweathering "
        f"{near.loc['deweathering', 'mean_pct']:+.1f} %. Tương quan giữa hai phương pháp: "
        f"{near.loc['matching', 'corr_m_w']:.2f}.",
        f"- **Khoảng cách ở Tết:** ghép {g['tet_matching_pct']:+.1f} %, deweathering {g['tet_deweathering_pct']:+.1f} % "
        f"(trên cùng các ngày ghép được), khoảng cách {g['tet_gap_log']:+.3f} (log). Đợt thường cùng thời điểm trong "
        f"năm cho khoảng cách trung vị {g['reference_median']:+.3f} (95 %: {g['reference_q2_5']:+.3f} đến "
        f"{g['reference_q97_5']:+.3f}); {100 * g['share_of_draws_at_or_above']:.1f} % số lần rút ≥ khoảng cách ở Tết → "
        f"**{'khoảng cách ở Tết là mức thường gặp ở thời điểm này trong năm, không phải dấu hiệu riêng của Tết' if g['reading'] == 'typical for the time of year' else 'khoảng cách ở Tết lớn bất thường so với đợt thường cùng thời điểm'}**.",
        (f"- Năm dùng mọi đợt vì có dưới {MIN_NEAR} đợt gần Tết: {', '.join(map(str, fallback))}." if fallback
         else f"- Năm nào cũng có ít nhất {MIN_NEAR} đợt gần Tết (tâm đợt cách mùng 1 ≤ {NEAR_DAYS} ngày)."),
        f"- **Phần dư deweathering có mức nền riêng từng năm:** trung bình `w` trên các đợt xa Tết từ "
        f"{far.min():+.3f} đến {far.max():+.3f} (log) tùy năm (bảng mục 4), vì mô hình không học năm đang đoán; ghép "
        f"chỉ so trong ±42 ngày nên trung bình `m` chỉ từ {far_m.min():+.3f} đến {far_m.max():+.3f}. Vì vậy phần dư "
        "Tết của deweathering nên đọc so với các đợt cùng năm, không đọc thẳng như một mức thay đổi.",
        f"- Kiểm tra dữ liệu: ln PM2.5 của hai bảng lệch nhau tối đa {y_gap:.1e} trên các ngày chung.\n",
        "## 2. Sai số trên đợt placebo (sự thật = 0)\n", _table(err),
        "## 3. Tết thật (cùng cách tính)\n", _table(tet),
        "## 4. Từng năm (đợt placebo)\n", _table(by_year),
        "## 5. Kiểm tra cấy tác động\n", _table(inj),
        "## 6. Giới hạn khi đọc\n",
        "- **Các đợt chồng nhau** (bắt đầu cách nhau một ngày), nên số đợt không phải số quan sát độc lập; phần 1 là mô "
        "tả, không phải kiểm định đã hiệu chỉnh.\n"
        "- **Đợt gần Tết không chứa chính kỳ Tết và 7 ngày trước đó**, nên phần lớn nằm sau Tết hoặc trước khoảng "
        "loại trừ.\n"
        "- **RMSE thấp hơn trên đợt thường không chứng minh phương pháp đó đúng ở Tết:** nó chỉ nói sai số khi không "
        "có sự kiện. Một phương pháp vẫn có thể phản ứng khác với chính Tết (ví dụ ngày đối chứng của Tết bị ảnh "
        "hưởng bởi giao thông trước và sau Tết).\n",
    ])


def run(root: Path) -> None:
    days = Q.load(root)
    special = Q.special_days()
    primary, _, _ = Q.selected_years(days, special)
    st = Q.prepare(days)
    dw = residuals(root)
    both = st.set_index("date").y.to_frame("q").join(dw.y.rename("d"), how="inner").dropna()
    y_gap = float((both.q - both.d).abs().max())
    res = dw.residual_M2
    base = periods(st, res, primary, special)
    shifted = periods(st, res, primary, special, delta=DELTA)
    inj = injection(base, shifted)
    sets, fallback = near_sets(base)
    err, g = errors(base, sets), gap(base, sets)
    out = REPORTS_DIR / OUT
    out.mkdir(parents=True, exist_ok=True)
    windows = base.assign(start=base.start.dt.strftime("%Y-%m-%d")).round(6)
    windows.to_csv(out / "windows.csv", index=False, lineterminator="\n")
    summary = pd.concat([err, pd.DataFrame([g]).assign(periods="tet gap")], ignore_index=True).round(6)
    summary.to_csv(out / "summary.csv", index=False, lineterminator="\n")
    inj.to_csv(out / "injection.csv", index=False, lineterminator="\n")
    text = report(base, err, g, inj, fallback, y_gap)
    (REPORTS_DIR / "method_check.md").write_text(text, encoding="utf-8", newline="\n")
    print(err.round(4).to_string(index=False))
    print(g)
    print(inj.to_string(index=False))
