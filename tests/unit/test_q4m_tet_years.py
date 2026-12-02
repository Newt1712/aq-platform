"""analysis/q4m_tet_years.py on made-up days with known answers; needs no project data."""
import numpy as np
import pandas as pd
import pytest

from aqp.analysis import q4m_tet_years as m

NEW_YEARS = {2017: "2017-01-28", 2019: "2019-02-05"}
EXPECTED = {"primary_expected": (2017, 2019), "partial_expected": ()}


def _days(effect: float = 0.7, windy_factor: float = 0.8, seed: int = 0) -> pd.DataFrame:
    """Embassy days around two Tets. Windy days are cleaner; Tet days are mostly windy and `effect` times lower."""
    rng = np.random.default_rng(seed)
    parts = []
    for year in NEW_YEARS:
        dates = pd.date_range(f"{year - 1}-08-01", f"{year}-05-31")
        start, end, _ = m.tet_period(year, NEW_YEARS)
        tet = (dates >= start) & (dates <= end)
        wind = rng.integers(1, 3, len(dates))
        wind[tet] = np.where(rng.random(tet.sum()) < 0.8, 2, 1)
        value = 40 * np.exp(rng.normal(0, 0.15, len(dates))) * np.where(wind == 2, windy_factor, 1.0)
        value = value * np.where(tet, effect, 1.0)
        parts.append(pd.DataFrame({"location_id": m.STATION, "source": "us_embassy", "local_date": dates.date,
                                   "pm25": value, "pm25_ok": value, "wind_steadiness": 0.9, "wind_m2": wind,
                                   "rain_1mm": False, "blh_m2": 1, "fire_m2": 1}))
    return pd.concat(parts, ignore_index=True)


def test_special_days_cover_the_period_the_week_before_and_new_year():
    s = m.special_days(NEW_YEARS)
    start, end, _ = m.tet_period(2017, NEW_YEARS)
    assert start in s and end in s and start - pd.Timedelta(days=7) in s
    assert start - pd.Timedelta(days=8) not in s and pd.Timestamp("2017-01-01") in s


def test_matched_count_from_flags_equals_the_matching_itself():
    st = m.prepare(_days())
    special = m.special_days(NEW_YEARS)
    start, end, _ = m.tet_period(2017, NEW_YEARS)
    real = m.effects(st, start, end, (m.HALF,), m.MAIN_KEYS, special)
    assert m.matched_count(st, start, end, (m.HALF,), m.MAIN_KEYS, special) == real["matched"] == 8


def test_pooled_interval_and_detectable_drop():
    assert m.pooled_interval(-0.3, [np.zeros(50), np.zeros(50)], draws=500) == (-0.3, -0.3)
    out = m.detectable([np.full(60, -0.2), np.full(60, -0.2)], draws=500)
    assert out["smallest_detectable_drop_pct"] == pytest.approx(100 * (1 - np.exp(-0.2)))
    assert m.verdict(-0.5, -0.1, -0.3) == "supported"
    assert m.verdict(-0.5, 0.1, -0.3) == "not supported"
    assert m.verdict(0.1, 0.5, 0.3) == "contradicted"


def test_missing_fire_key_stops_instead_of_dropping_it():
    with pytest.raises(SystemExit, match="wait"):
        m.prepare(_days().drop(columns="fire_m2"))


def test_years_must_be_the_registered_ones():
    with pytest.raises(SystemExit, match="registered"):
        m.selected_years(_days(), m.special_days(NEW_YEARS), NEW_YEARS, primary_expected=(2017,),
                         partial_expected=())


@pytest.fixture
def two_variants(monkeypatch):
    """main and one sensitivity: the other variants run the same code and only slow the test down."""
    full = m.variants
    monkeypatch.setattr(m, "variants", lambda primary, partial: full(primary, partial)[:2])
    # a shorter placebo range (still >= MIN_YEAR_PLACEBOS per year): same code, fewer runs
    monkeypatch.setattr(m, "placebo_range", lambda year: (pd.Timestamp(year - 1, 12, 1), pd.Timestamp(year, 3, 31)))


def test_all_registered_variants_are_defined():
    names = [v[0] for v in m.variants([2017, 2019, 2020, 2024, 2025], [2018, 2023])]
    assert names == ["main", "a_unseen_years", "b_without_2020", "c_without_2025", "d_with_partial_years",
                     "e_window_21", "f_no_fire_key", "g_qc_ok", "h_steady_wind"]
    years = dict((v[0], v[1]) for v in m.variants([2017, 2019, 2020, 2024, 2025], [2018, 2023]))
    assert years["a_unseen_years"] == [2017, 2019, 2020] and 2020 not in years["b_without_2020"]
    assert years["d_with_partial_years"] == [2017, 2018, 2019, 2020, 2023, 2024, 2025]


def test_end_to_end_recovers_the_effect_and_the_raw_bias(two_variants):
    days = _days()
    prec = m.precision(days, NEW_YEARS, draws=2000, **EXPECTED)
    p = prec["precision"]
    assert list(p.year) == [2017, 2019] and (p.placebos >= m.MIN_YEAR_PLACEBOS).all()
    assert not prec["placebo"].empty and "smallest_detectable_drop_pct" in p
    res = m.analyse(days, p, NEW_YEARS, draws=2000, **EXPECTED)
    main = res["tests"].set_index("variant").loc["main"]
    assert main.effect == pytest.approx(-30, abs=6)  # effect 0.7
    assert main.raw_effect < main.effect  # Tet days are windy: the raw comparison makes the drop look larger
    assert main["diff"] > 0 and main.verdict == "supported"
    # with no Tet effect the hypothesis is not supported
    null = m.analyse(_days(effect=1.0), m.precision(_days(effect=1.0), NEW_YEARS, draws=2000, **EXPECTED)["precision"],
                     NEW_YEARS, draws=2000, **EXPECTED)
    assert null["tests"].set_index("variant").loc["main"].verdict != "supported"


def test_analysis_refuses_a_precision_file_that_no_longer_matches(two_variants):
    days = _days()
    p = m.precision(days, NEW_YEARS, draws=2000, **EXPECTED)["precision"]
    p.loc[0, "placebos"] += 1
    with pytest.raises(SystemExit, match="differs"):
        m.analyse(days, p, NEW_YEARS, draws=2000, **EXPECTED)
