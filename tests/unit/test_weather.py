"""transform/weather.py rules W1-W3, without network or local data."""
import numpy as np
import pandas as pd
import pytest

from aqp.config import STUDY_END, STUDY_START
from aqp.transform import weather as wx

FMT = "%Y-%m-%dT%H:%M"


def _doc(times):
    hourly = {"time": times, **{k: [1.0] * len(times) for k in wx.VARIABLES}}
    return {"utc_offset_seconds": 0, "hourly_units": dict(wx.VARIABLES), "hourly": hourly}


def test_units_are_checked():
    # Open-Meteo's default wind unit is km/h; a re-download without wind_speed_unit=ms must not pass silently
    doc = _doc(["2024-01-01T00:00"])
    doc["hourly_units"]["wind_speed_10m"] = "km/h"
    with pytest.raises(SystemExit, match="unexpected units"):
        wx.parse_station(doc)


def test_times_must_be_utc():
    doc = _doc(["2024-01-01T00:00"])
    doc["utc_offset_seconds"] = 7 * 3600
    with pytest.raises(SystemExit, match="not UTC"):
        wx.parse_station(doc)


def test_window_is_the_local_study_window_in_utc():
    start, end = STUDY_START.tz_convert("UTC"), STUDY_END.tz_convert("UTC")
    hour = pd.Timedelta(hours=1)
    times = [t.strftime(FMT) for t in (start - hour, start, end - hour, end)]
    w = wx.in_window(wx.parse_station(_doc(times)))
    assert list(w.utc) == [start, end - hour]  # 17:00 UTC = local midnight; the end is exclusive


def test_blh_gap_filled_from_the_station_cell_only():
    utc = list(pd.to_datetime(["2024-01-01 00:00", "2024-07-01 00:00"]).tz_localize("UTC")) * 2
    cells = {"grid_lat": [21.0, 21.0, 21.25, 21.25], "grid_lon": [105.75, 105.75, 106.0, 106.0]}
    w = pd.DataFrame({"location_id": [1, 1, 2, 2], "utc": utc, **cells,
                      "boundary_layer_height": [np.nan, 500.0, np.nan, 600.0]})
    cds = pd.DataFrame({"utc": utc, **cells, "blh_cds": [111.0, 999.0, 222.0, 999.0]})
    r = wx.fill_blh(w, cds).sort_values(["location_id", "utc"])
    assert list(r.boundary_layer_height) == [111.0, 500.0, 222.0, 600.0]  # Open-Meteo kept where present
    assert list(r.blh_source) == ["cds", "open-meteo", "cds", "open-meteo"]
    assert w.boundary_layer_height.isna().sum() == 2  # inputs are not modified


def test_without_cds_files_the_gap_stays_empty():
    w = pd.DataFrame({"utc": pd.to_datetime(["2024-01-01"]).tz_localize("UTC"), "grid_lat": [21.0],
                      "grid_lon": [105.75], "boundary_layer_height": [np.nan]})
    r = wx.fill_blh(w, pd.DataFrame(columns=["utc", "grid_lat", "grid_lon", "blh_cds"]))
    assert r.boundary_layer_height.isna().all() and r.blh_source.isna().all()
