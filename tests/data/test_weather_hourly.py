"""Contract for data/processed/weather_hourly.parquet (transform/weather.py).

Each test encodes a rule (W1-W4) or a mistake that would silently bias Q2/Q4 if broken.
Skipped when there is no local data (CI).
"""
import numpy as np
import pandas as pd
import pytest

from aqp.config import STUDY_END, STUDY_START, data_dir
from aqp.transform.weather import VARIABLES

DATA = data_dir()
WX = DATA / "processed" / "weather_hourly.parquet"
HOURLY = DATA / "processed" / "hourly_qc.parquet"
HOURS = int((STUDY_END - STUDY_START) / pd.Timedelta(hours=1))  # 35,064
pytestmark = pytest.mark.skipif(not WX.exists(), reason="no local data (CI): run the pipeline first")


@pytest.fixture(scope="module")
def w():
    return pd.read_parquet(WX)


def test_every_station_has_every_hour_once(w):
    assert not w.duplicated(["location_id", "utc"]).any()
    assert (w.groupby("location_id").size() == HOURS).all()
    assert w.utc.min() == STUDY_START.tz_convert("UTC")
    assert w.utc.max() == STUDY_END.tz_convert("UTC") - pd.Timedelta(hours=1)


def test_same_stations_as_the_measurements(w):
    ids = set(pd.read_parquet(HOURLY, columns=["location_id"]).location_id.unique())
    assert set(w.location_id.unique()) == ids


def test_blh_gap_filled_by_cds_exactly(w):
    # Open-Meteo BLH is empty 2024-01-01..06-30 UTC for every station: CDS fills exactly those hours
    assert w.boundary_layer_height.notna().all()
    assert set(w.blh_source.astype(str).unique()) == {"open-meteo", "cds"}
    cds = w[w.blh_source == "cds"]
    assert cds.utc.min() == pd.Timestamp("2024-01-01", tz="UTC")
    assert cds.utc.max() == pd.Timestamp("2024-06-30 23:00", tz="UTC")
    assert (cds.groupby("location_id").size() == 182 * 24).all()


def test_cds_values_are_the_raw_cds_values(w):
    pytest.importorskip("xarray")
    from aqp.ingest.era5_blh_cds import open_cds

    blh = open_cds(DATA / "raw" / "weather" / "cds")["blh"]
    s = w[w.blh_source == "cds"].sample(200, random_state=0)
    raw = [float(blh.sel(valid_time=t.tz_convert(None), latitude=la, longitude=lo))
           for t, la, lo in zip(s.utc, s.grid_lat, s.grid_lon)]
    assert np.allclose(s.boundary_layer_height, raw)


def test_nothing_else_is_empty(w):
    assert not w[list(VARIABLES)].isna().any().any()


def test_physical_ranges(w):
    assert w.relative_humidity_2m.between(0, 100).all() and w.cloud_cover.between(0, 100).all()
    assert w.wind_direction_10m.between(0, 360).all() and (w.wind_speed_10m >= 0).all()
    assert (w.precipitation >= 0).all() and (w.boundary_layer_height > 0).all()
    assert w.shortwave_radiation.between(0, 1400).all()  # below the solar constant
    assert w.surface_pressure.between(950, 1050).all()  # stations at 5-30 m above sea level
    assert w.temperature_2m.between(-5, 45).all()


def test_wind_is_m_per_s(w):
    # mistake to avoid: treating m/s as km/h (or converting twice). Hanoi 10-m wind: median about 2 m/s
    assert w.wind_speed_10m.median() < 6 and w.wind_speed_10m.max() < 40


def test_six_era5_cells(w):
    assert len(w[["grid_lat", "grid_lon"]].drop_duplicates()) == 6
    assert (w.groupby("location_id")[["grid_lat", "grid_lon"]].nunique() == 1).all().all()
