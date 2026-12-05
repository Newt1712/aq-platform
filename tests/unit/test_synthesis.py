"""analysis/synthesis.py on small made-up tables; needs no project data."""
import numpy as np
import pandas as pd
import pytest

from aqp.analysis import synthesis as S


def _tables() -> dict:
    q1 = pd.DataFrame({"source": ["hanoi_network"] * 2 + ["us_embassy"] * 2, "variant": ["main", "core"] * 2,
                       "test": "weekday_minus_weekend", "difference": [-2.0, -1.0, 2.0, 3.0],
                       "ci_low": [-5.0, -8.0, -4.0, -2.0], "ci_high": [4.0, 5.0, 6.0, 7.0],
                       "b_median": [20.0, 20.0, 40.0, 40.0], "verdict": "not supported"})
    m4 = pd.DataFrame({"event": "tet_2025", "source": "hanoi_network", "variant": ["main", "scheme_sens_terciles"],
                       "effect": [5.0, -10.0], "ci_low": [-20.0, -50.0], "ci_high": [40.0, 20.0],
                       "raw_effect": [-30.0, -30.0], "diff": [0.4, -0.1], "diff_ci_low": [0.1, -0.4],
                       "diff_ci_high": [0.7, 0.2]})
    q4 = pd.DataFrame({"source": "hanoi_network", "event": "tet_2025", "hypothesis": ["a_decrease", "b_adjusted_smaller"],
                       "verdict": ["not supported", "supported"]})
    placebo = pd.DataFrame({"event": "tet_2025", "source": "hanoi_network", "adj": np.linspace(-0.5, 0.5, 1001)})
    q4m = pd.DataFrame({"variant": ["main", "b"], "effect": [4.0, -2.0], "ci_low": [-18.0, -28.0],
                        "ci_high": [29.0, 30.0], "raw_effect": [-6.0, -5.0], "diff": [0.1, 0.0],
                        "diff_ci_low": [-0.04, -0.2], "diff_ci_high": [0.28, 0.2], "verdict": "not supported"})
    return {"q1": q1, "q4_matching": m4, "q4": q4, "q4_placebo": placebo, "q4m": q4m,
            "q4m_precision": pd.DataFrame({"smallest_detectable_drop_pct": [19.0]})}


def test_bounds_read_the_interval_and_the_worst_variant():
    b = S.bounds(_tables()).set_index(["origin", "source"])
    tet = b.loc[("Q4", "hanoi_network")]
    assert tet.largest_drop == 20.0 and tet.largest_rise == 40.0 and tet.largest_drop_any_variant == 50.0
    assert tet.variants_kept_sign == "not met"
    # q2.5 of an even spread over -0.5..0.5 is -0.475 on the log scale
    assert tet.smallest_detectable_drop == pytest.approx(-100 * np.expm1(-0.475), abs=0.1)
    wk = b.xs("hanoi_network", level="source")
    wk = wk[wk.index.str.startswith("Q1")].iloc[0]
    assert (wk.estimate, wk.ci_low, wk.ci_high, wk.largest_drop_any_variant) == (-10.0, -25.0, 20.0, 40.0)
    q4m = b.loc[("Q4M", "us_embassy")]
    assert (q4m.largest_drop, q4m.largest_drop_any_variant, q4m.smallest_detectable_drop) == (18.0, 28.0, 19.0)


def test_raw_against_adjusted_keeps_the_registered_verdict_and_checks_the_sign():
    rv = S.raw_vs_adjusted(_tables()).set_index("origin")
    q4 = rv.loc["Q4 (b)"]
    assert q4.verdict == "supported" and q4.diff_kept_sign == "not met"
    assert rv.loc["Q4M (kết quả phụ)"].verdict == "not supported"


def _evidence_tables(no2_reading: str = "no tracer drop seen", embassy_upwind: str = "supported") -> dict:
    ac = pd.DataFrame({"tracer": ["no2", "co", "no2"], "variant": ["main", "main", "qc_ok"], "event": "tet_2025",
                       "effect": [-11.4, -35.2, -50.0], "ci_low": [-31.2, -51.3, -60.0],
                       "ci_high": [40.2, -16.2, -40.0], "reading": [no2_reading, "tracer drop measured", "x"]})
    cv = pd.DataFrame({"period": ["lockdown_2020", "lockdown_2021"], "residual_pct": [-4.3, -25.7],
                       "reference_runs": [86, 44], "share_of_runs_lower": [0.314, 0.0],
                       "reading": ["not distinguishable from normal runs", "drop of lockdown size seen"]})
    rows = []
    for source in ("hanoi_network", "us_embassy"):
        for region in ("north_mountains", "rrd"):
            for series in ("upwind", "other"):
                supported = ((region == "rrd" and series == "other")
                             or (source == "us_embassy" and region == "north_mountains" and series == "upwind"
                                 and embassy_upwind == "supported"))
                rows.append({"source": source, "region": region, "role": "main", "series": series,
                             "variant": "main", "r_max": 0.3 if supported else 0.1, "lag_max": 5, "threshold": 0.2,
                             "verdict": "supported" if supported else "not supported", "ci_low": 0.1,
                             "ci_high": 0.4})
    return {"ac": ac, "cv": cv, "q3": pd.DataFrame(rows)}


def test_evidence_copies_main_rows_and_readings_without_redoing_them():
    ev = S.evidence(_evidence_tables())
    assert (ev.origin == "AC").sum() == 2 and (ev.origin == "CV").sum() == 2 and (ev.origin == "Q3").sum() == 8
    l21 = ev.set_index("key").loc["lockdown_2021"]
    assert l21.runs_not_lower == 0 and l21.reference_runs == 44 and l21.reading == "drop of lockdown size seen"


def test_activity_sentence_follows_the_tracer_reading():
    no_drop = S._activity_sentence(S.evidence(_evidence_tables()))
    assert "không thấy giảm" in no_drop and "44/44 đoạn" in no_drop and "Đối chứng dương" in no_drop
    drop = S._activity_sentence(S.evidence(_evidence_tables(no2_reading="tracer drop measured")))
    assert "có thấy giảm" in drop and "không thấy giảm" not in drop


def test_fire_sentence_groups_sources_and_follows_the_verdicts():
    text = S._fire_sentence(S.evidence(_evidence_tables()))
    assert "cả hai nguồn: chỉ chuỗi điểm cháy **không** ở phía đầu gió" in text
    assert "Đại sứ quán: PM2.5 đi theo số điểm cháy phía đầu gió" in text
    none = S._fire_sentence(S.evidence(_evidence_tables(embassy_upwind="not supported")))
    assert "phía đầu gió, phù hợp" not in none and none.count("không chuỗi nào vượt ngưỡng") == 1


def _weather_rows(day_pct: float, day_lo: float, day_hi: float, dry: bool = True) -> pd.DataFrame:
    rows = [(S.NB_ALL, "hanoi_network", 96, 62, 113), (S.NB_ALL, "us_embassy", 94, 63, 109),
            ("Gió, mỗi lần tăng gấp đôi", "hanoi_network", -24, -34, -12),
            ("Lớp biên ban ngày, mỗi lần tăng gấp đôi", "hanoi_network", day_pct, day_lo, day_hi),
            ("Lớp biên ban đêm, mỗi lần tăng gấp đôi", "hanoi_network", -13, -17, -9)]
    if dry:
        rows += [(S.NB_DRY, "hanoi_network", 88, 53, 116), (S.NB_DRY, "us_embassy", 86, 58, 108)]
    return pd.DataFrame(rows, columns=["item", "source", "estimate", "ci_low", "ci_high"])


def _nb_tables(seasons: str = "winter spring autumn") -> dict:
    nb_q2 = pd.DataFrame({"contrast": [S.NB_ALL_KEY, S.NB_DRY_KEY], "source": "hanoi_network",
                          "seasons": ["winter spring summer autumn", seasons]})
    by_season = pd.DataFrame({"contrast": S.NB_ALL_KEY, "source": "hanoi_network",
                              "season": ["winter", "spring", "summer", "autumn"],
                              "rain_share_bad": [0.0, 0.23, 0.88, 0.27], "rain_share_good": [0.34, 0.30, 0.73, 0.57]})
    return {"nb_q2": nb_q2, "nb_by_season": by_season}


def test_wind_blh_sentence_leads_with_the_dry_day_comparison():
    text = S._wind_blh_sentence(_weather_rows(13.8, -2.6, 32.3), _nb_tables())
    assert "Chỉ xét ngày khô" in text and "**88 %**" in text and "Đại sứ quán 86 %" in text
    assert "mùa hè không đủ ngày khô" in text and "Tính cả ngày mưa (gộp đủ bốn mùa) thì là 96 %" in text
    # the rain shares of the all-days groups, largest gaps first
    assert "nhóm bất lợi ít ngày mưa hơn nhóm đối lập: mùa đông 0 % so với 34 %, mùa thu 27 % so với 57 %" in text
    assert "không còn ủng hộ" in text and text.index("**88 %**") < text.index("96 %")


def test_wind_blh_sentence_without_the_dry_day_rows_falls_back_to_all_days():
    text = S._wind_blh_sentence(_weather_rows(13.8, -2.6, 32.3, dry=False), _nb_tables())
    assert "Chỉ xét ngày khô" not in text and "cao hơn 96 %, nhưng con số đó gồm cả khác biệt về mưa" in text
    assert "vẫn đi cùng chiều" in S._wind_blh_sentence(_weather_rows(-10.0, -20.0, -2.0), _nb_tables())
    assert S._wind_blh_sentence(_weather_rows(1, 0, 2).iloc[:2], _nb_tables()) == ""  # regression missing


def test_tet_bound_is_compared_with_the_weather_of_the_same_monitor_only():
    w = pd.DataFrame({"origin": "Q2", "source": ["hanoi_network", "us_embassy"], "item": S.Q2_DAY,
                      "estimate": [39.9, 32.1], "ci_low": [11.3, 6.5], "ci_high": [64.0, 49.2]})
    q4m = pd.Series({"largest_drop": 16.6, "largest_drop_any_variant": 26.9})
    text = S._tet_vs_weather(w, q4m)
    # +32.1 % higher on bad days = 24 % lower on good days; read as drops, the CI is 6-33 %
    assert "khoảng 24 % (CI 6–33 %" in text and "chồng lên cận 17–27 %" in text and "40" not in text
    strong = w.assign(estimate=[39.9, 150.0], ci_low=[11.3, 100.0], ci_high=[64.0, 200.0])
    assert "lớn hơn mọi mức giảm của Tết" in S._tet_vs_weather(strong, q4m)
    assert S._as_drop(100.0) == pytest.approx(50.0)


def test_advice_has_rule_number_and_limit_for_every_season():
    rec = pd.DataFrame({"season": ["winter", "winter", "summer"], "cell": ["highest", "lowest", "all cells equal"],
                        "wind": ["yếu", "mạnh", "yếu"], "night_blh": ["thấp", "cao", "thấp"], "days": [36, 35, 33],
                        "share_above_50": [80.6, 5.7, 0.0], "ci_low_50": [54.8, 0.0, 0.0],
                        "ci_high_50": [100.0, 14.3, 0.0], "other_years_days": [214, 206, 176],
                        "other_years_share_above_50": [88.3, 20.9, 9.7], "limit": "thời tiết đã đo, không phải dự báo"})
    b = S.bounds(_tables())
    text = S.advice({"nb_rec": rec}, b)
    assert "mùa đông: ngày gió yếu, lớp biên ban đêm thấp có 81 %" in text and "so với 6 %" in text
    assert "mùa hè: các ô thời tiết không khác nhau" in text and "thời tiết đã đo, không phải dự báo" in text
    assert "**19 %** (Q4M)" in text  # the pooled detectable drop is read from the bounds table
    assert "ở mạng Hà Nội mới phát hiện được" in text and "không so độ lớn với nhau" in text


def test_detectable_without_placebos_is_empty():
    assert np.isnan(S.detectable(pd.DataFrame({"event": [], "source": [], "adj": []}), "tet_2025", "x"))
