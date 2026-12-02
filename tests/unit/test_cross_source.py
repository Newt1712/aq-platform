"""profiling/cross_source.py: rules X1-X3 on made-up hours."""
import numpy as np
import pandas as pd

from aqp.config import TZ
from aqp.profiling import cross_source as X


def hours(location, source, values, level="ok"):
    utc = pd.date_range("2024-01-01", periods=len(values), freq="h", tz="UTC")
    return pd.DataFrame({"location_id": location, "source": source, "utc": utc, "value": values, "qc_level": level})


def test_ratio_is_paired_by_hour_and_filtered_by_qc():
    emb = np.linspace(20, 80, 300)
    net = emb * 0.7
    h = pd.concat([hours(X.EMBASSY_ID, "us_embassy", emb), hours(1, "hanoi_network", net),
                   hours(2, "hanoi_network", emb[:100])])  # station 2 has too few pairs
    h.loc[(h.location_id == 1) & (h.utc == h.utc.min()), ["value", "qc_level"]] = [9999.0, "invalid"]
    out = X.source_pairs(h).set_index("filter")
    assert out.location_id.tolist() == [1, 1]
    assert out.loc["main", "paired_hours"] == 299
    assert np.isclose(out.loc["main", "ratio_median"], 0.7) and np.isclose(out.loc["main", "ratio_of_means"], 0.7)
    h.loc[h.location_id == 1, "qc_level"] = "suspect"  # usable in the main filter, dropped by "ok"
    assert X.source_pairs(h)["filter"].tolist() == ["main"]


def test_cams_uses_complete_local_days():
    utc = pd.date_range(pd.Timestamp("2024-01-02", tz=TZ).tz_convert("UTC"), periods=47, freq="h")
    got = X.cams_days(pd.DataFrame({"utc": utc, "pm25_cams": 10.0}))
    assert got.index.tolist() == [pd.Timestamp("2024-01-02").date()]  # the second local day has 23 hours


def test_cams_check_needs_enough_station_days():
    dates = pd.date_range("2024-01-01", periods=40)
    daily = pd.DataFrame({"location_id": 1, "source": "hanoi_network", "parameter": "pm25", "date": dates,
                          "value": np.arange(1.0, 41.0), "value_ok": [np.nan] * 20 + list(range(21, 41))})
    cams = pd.Series(2 * np.arange(1.0, 41.0), index=dates.date, name="cams")
    out = X.cams_check(daily, cams)
    assert out["filter"].tolist() == ["main"]  # 20 "ok" days are too few
    assert np.isclose(out.r_day.iloc[0], 1.0) and np.isclose(out.ratio_median.iloc[0], 2.0)
