"""Contract for data/external/station_zone.csv (hand-built: urban / suburban per station, Q5 and Q7).

Rule (data card 1, decided 2026-11-27): zone follows the administrative district during the main window
(2/2024-1/2025): the 12 urban districts (quận) = urban; rural districts (huyện) and Sơn Tây = suburban.
Stations opened after the district level was abolished (1/7/2025) use their former district.
Skipped when there is no local data (CI).
"""
import numpy as np
import pandas as pd
import pytest

from aqp.config import data_dir

DATA = data_dir()
ZONE = DATA / "external" / "station_zone.csv"
STATIONS = DATA / "interim" / "stations.csv"  # pipeline output; ZONE is in git, so it alone proves nothing
pytestmark = pytest.mark.skipif(not (ZONE.exists() and STATIONS.exists()), reason="no local data (CI)")

URBAN_DISTRICTS = {"Ba Đình", "Hoàn Kiếm", "Tây Hồ", "Long Biên", "Cầu Giấy", "Đống Đa", "Hai Bà Trưng",
                   "Hoàng Mai", "Thanh Xuân", "Nam Từ Liêm", "Bắc Từ Liêm", "Hà Đông"}
HOAN_KIEM_LAKE = (21.0287, 105.8524)


@pytest.fixture(scope="module")
def z():
    zone = pd.read_csv(ZONE)
    st = pd.read_csv(STATIONS).drop_duplicates("location_id")
    return zone.merge(st[["location_id", "lat", "lon"]], on="location_id", how="outer", indicator=True)


def test_every_station_has_exactly_one_zone(z):
    # a station added to the pipeline without a zone would silently drop out of Q7
    assert (z._merge == "both").all(), z.loc[z._merge != "both", "location_id"].tolist()
    assert not z.location_id.duplicated().any()
    assert set(z.zone) == {"urban", "suburban"}
    assert z.district_source.notna().all()


def test_zone_follows_district(z):
    assert (z.zone == np.where(z.district.isin(URBAN_DISTRICTS), "urban", "suburban")).all()
    assert (z.zone == z.district_type.map({"quan": "urban", "huyen": "suburban", "thi_xa": "suburban"})).all()


def test_zone_agrees_with_distance(z):
    # independent cross-check of the hand assignment: every urban station is closer to the centre than
    # every suburban one (2026-11-27: urban <= 11.9 km, suburban >= 13.2 km)
    lat0, lon0 = HOAN_KIEM_LAKE
    km = np.hypot((z.lat - lat0) * 111.0, (z.lon - lon0) * 111.0 * np.cos(np.radians(lat0)))
    assert km[z.zone == "urban"].max() < km[z.zone == "suburban"].min()
