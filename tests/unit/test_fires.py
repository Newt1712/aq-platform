"""Rules of transform/fires.py on hand-made points (no data, no network)."""
import numpy as np
import pandas as pd

from aqp.config import HANOI_CENTER
from aqp.transform.fires import days_table, distance_bearing, region


def test_region_on_known_places():
    places = {  # (lat, lon) -> expected region (F6)
        "Hanoi center": (*HANOI_CENTER, "rrd"),
        "Hai Phong": (20.86, 106.68, "rrd"),
        "Nam Dinh": (20.43, 106.17, "rrd"),
        "Bac Ninh": (21.19, 106.07, "rrd"),
        "Lao Cai": (22.48, 103.97, "north_mountains"),
        "Thai Nguyen": (21.59, 105.85, "north_mountains"),
        "Son La": (21.33, 103.91, "north_mountains"),
        "Vinh": (18.68, 105.68, "other"),
    }
    lat = np.array([v[0] for v in places.values()])
    lon = np.array([v[1] for v in places.values()])
    got = dict(zip(places, region(lat, lon)))
    assert got == {k: v[2] for k, v in places.items()}


def test_bearing_and_distance():
    lat0, lon0 = HANOI_CENTER
    d, b = distance_bearing(np.array([lat0 + 1, lat0, lat0 - 1]), np.array([lon0, lon0 + 1, lon0]))
    assert np.allclose(b, [0, 90, 180], atol=0.5)  # north, east, south
    assert abs(d[0] - 111.2) < 0.5  # one degree of latitude


def test_outage_is_snpp_zero_while_modis_sees_fires():
    t = pd.Timestamp("2024-03-01", tz="UTC")
    pts = pd.DataFrame({
        "sensor": ["viirs-snpp", "modis", "modis"],  # day 1 both, day 2 only MODIS, day 3 nothing
        "utc": [t, t, t + pd.Timedelta(days=1)],
        "lat": [21.0, 21.0, 21.0],
    })
    pts = pd.concat([pts, pd.DataFrame({"sensor": ["viirs-snpp"], "utc": [t + pd.Timedelta(days=3)], "lat": [21.0]})])
    d = days_table(pts).set_index("date").snpp_missing
    assert d.tolist() == [False, True, False, False]  # day 3: no fire seen by anyone is not an outage
