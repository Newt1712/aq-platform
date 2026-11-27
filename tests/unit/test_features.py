"""Rules of integrate/features.py on a hand-made 3-day world (no data, no network)."""
import pandas as pd
import pytest

from aqp.config import TZ
from aqp.integrate.features import connect, features, makeup_days

START = pd.Timestamp("2024-03-01", tz=TZ)  # a Friday
END = START + pd.Timedelta(days=3)
HOURS = pd.date_range(START.tz_convert("UTC"), END.tz_convert("UTC"), freq="h", inclusive="left")
FIRE_AT = HOURS[30]


@pytest.fixture(scope="module")
def f():
    con = connect()
    hq = pd.concat([
        pd.DataFrame({"location_id": 1, "source": "hanoi_network", "parameter": "pm25", "unit": "ug/m3",
                      "utc": HOURS, "value": 50.0, "qc_level": "ok"}),
        pd.DataFrame({"location_id": 1, "source": "hanoi_network", "parameter": "no2", "unit": "ug/m3",
                      "utc": HOURS[:10], "value": -1.0, "qc_level": "invalid"}),
    ])
    wx = pd.DataFrame({"location_id": 1, "utc": HOURS, "grid_lat": 21.0, "grid_lon": 105.75})
    for c in ("temperature_2m", "relative_humidity_2m", "dew_point_2m", "precipitation", "wind_speed_10m",
              "surface_pressure", "boundary_layer_height", "shortwave_radiation", "cloud_cover"):
        wx[c] = 1.0
    wx["wind_direction_10m"] = 0.0  # wind FROM the north every hour
    wx["blh_source"] = "open-meteo"
    fp = pd.DataFrame({  # one fire north of Hanoi (upwind), one south (downwind), one low-confidence, one MODIS
        "sensor": ["viirs-snpp", "viirs-snpp", "viirs-snpp", "modis"],
        "utc": [FIRE_AT + pd.Timedelta(minutes=20)] * 4,
        "bearing_deg": [10.0, 180.0, 10.0, 10.0], "region": ["north_mountains", "rrd", "north_mountains", "north_mountains"],
        "within_300km": [True, True, True, True], "usable": [True, True, False, True],
    })
    days = pd.DataFrame({"date": pd.date_range("2024-02-29", "2024-03-03").date})
    days["snpp_missing"] = days.date == pd.Timestamp("2024-03-03").date()  # outage on the last UTC day
    con.register("hourly_qc", hq)
    con.register("weather_hourly", wx)
    con.register("fire_points", fp)
    con.register("fire_days", days)
    con.register("station_zone", pd.DataFrame({"location_id": [1], "zone": ["urban"]}))
    con.register("events", pd.DataFrame({"event": ["test_holiday"], "date_start": [pd.Timestamp("2024-03-02").date()],
                                         "date_end": [pd.Timestamp("2024-03-02").date()]}))
    # Sunday 3/3 is worked to make up for the holiday (events.csv column makeup_workdays)
    con.register("makeup_days", makeup_days(pd.DataFrame({"makeup_workdays": ["2024-03-03", None]})))
    con.register("cams", pd.DataFrame({"utc": HOURS, "pm25_cams": 30.0}))
    return features(con, START, END).set_index("utc")


def test_spine_and_measurements(f):
    assert len(f) == len(HOURS)  # I1: one row per station-hour with a measurement
    assert f.index.tz is not None  # joins with the other tz-aware tables
    assert (f.pm25 == 50).all() and (f.pm25_cams == 30).all()  # I3: CAMS never replaces pm25
    assert (f.no2_qc.iloc[:10] == "invalid").all() and f.no2.iloc[10:].isna().all()  # invalid kept, flagged


def test_fire_window_and_upwind(f):
    at, last, after = FIRE_AT, FIRE_AT + pd.Timedelta(hours=23), FIRE_AT + pd.Timedelta(hours=24)
    assert f.loc[at, "fires_r300_24h"] == 2  # low-confidence VIIRS and MODIS are not counted
    assert f.loc[at, "fires_r300_up_24h"] == 1  # only the fire north of Hanoi is upwind of a north wind
    assert f.loc[at, "fires_north_mountains_up_24h"] == 1 and f.loc[at, "fires_rrd_up_24h"] == 0
    assert f.loc[last, "fires_r300_24h"] == 2 and f.loc[after, "fires_r300_24h"] == 0  # 24-hour window
    assert f.loc[FIRE_AT - pd.Timedelta(hours=1), "fires_r300_24h"] == 0


def test_fire_missing_is_null_not_zero(f):
    first = f.iloc[:23]
    assert first.fire_missing.all() and first.fires_r300_24h.isna().all()  # window starts before data
    outage = f[f.index.date == pd.Timestamp("2024-03-03").date()]
    assert outage.fire_missing.all() and outage.fires_r300_24h.isna().all()


def test_calendar(f):
    assert (f.local_time.iloc[0] == START.tz_localize(None)) and f.local_hour.iloc[0] == 0
    sat = f[f.local_date == pd.Timestamp("2024-03-02").date()]
    assert (sat.event == "test_holiday").all() and not sat.workday.any()
    fri = f[f.local_date == pd.Timestamp("2024-03-01").date()]
    assert fri.workday.all() and set(fri[fri.rush_hour].local_hour) == {7, 8, 17, 18}
    assert (f.season == "spring").all() and (f.season2 == "dry").all()
    sun = f[f.local_date == pd.Timestamp("2024-03-03").date()]
    assert sun.workday.all() and sun.event.isna().all()  # make-up Sunday is a working day


def test_makeup_days_without_the_column():
    assert makeup_days(pd.DataFrame({"event": ["x"]})).empty  # events.csv before the column exists
