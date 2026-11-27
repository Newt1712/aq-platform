"""Contract for data/processed/features_hourly.parquet (integrate/features.py) and the fire tables.

Skipped when there is no local data (CI).
"""
import numpy as np
import pandas as pd
import pytest

from aqp.config import data_dir
from aqp.integrate.features import FIRE_AREAS, PARAMS

P = data_dir() / "processed"
FEAT = P / "features_hourly.parquet"
pytestmark = pytest.mark.skipif(not FEAT.exists(), reason="no local data (CI): run the pipeline first")


@pytest.fixture(scope="module")
def f():
    return pd.read_parquet(FEAT)


@pytest.fixture(scope="module")
def h():
    return pd.read_parquet(P / "hourly_qc.parquet")


def test_same_station_hours_as_qc_table(f, h):
    assert not f.duplicated(["location_id", "utc"]).any()
    assert len(f) == len(h[["location_id", "utc"]].drop_duplicates())
    assert str(f.utc.dt.tz) == "UTC"


def test_values_and_flags_unchanged(f, h):
    k = f.set_index(["location_id", "utc"])
    for p in PARAMS:
        x = h[h.parameter == p].set_index(["location_id", "utc"])
        y = k.loc[x.index]
        assert np.allclose(y[p].to_numpy(), x.value.to_numpy(), equal_nan=True), p
        assert (y[f"{p}_qc"].astype(str).to_numpy() == x.qc_level.astype(str).to_numpy()).all(), p


def test_every_row_has_weather_zone_cams(f):
    assert f.temperature_2m.notna().all() and f.boundary_layer_height.notna().all()
    assert f.zone.notna().all() and f.pm25_cams.notna().all()


def test_fire_counts_null_exactly_when_missing(f):
    for a in FIRE_AREAS:
        assert (f[f"fires_{a}_24h"].isna() == f.fire_missing).all(), a
        ok = f[~f.fire_missing]
        assert (ok[f"fires_{a}_up_24h"] <= ok[f"fires_{a}_24h"]).all(), a


def test_known_snpp_outages_are_missing(f):
    # data card 5.7: S-NPP empty on these UTC days while MODIS saw fires
    for day in ("2024-11-04", "2026-03-11", "2026-04-29"):
        noon = f[f.utc == pd.Timestamp(f"{day} 12:00", tz="UTC")]
        assert len(noon) and noon.fire_missing.all(), day


def test_fire_points_regions_and_outage_days():
    fp = pd.read_parquet(P / "fire_points.parquet", columns=["sensor", "region", "dist_km", "within_300km"])
    assert set(fp.region.unique()) == {"rrd", "north_mountains", "other"}
    assert (fp.within_300km == (fp.dist_km <= 300)).all()
    days = pd.read_parquet(P / "fire_days.parquet")
    assert not days.date.duplicated().any()
    assert (days.snpp_missing == ((days.n_viirs_snpp == 0) & (days.n_modis > 0))).all()


def test_tet_2025_is_flagged(f):
    d = f[(f.local_date >= pd.Timestamp("2025-01-25").date()) & (f.local_date <= pd.Timestamp("2025-02-02").date())]
    assert len(d) and (d.event == "tet_2025").all() and not d.workday.any()
