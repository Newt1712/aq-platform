"""The hour-label convention: `utc` is the START of the hour (build_hourly B6, weather W5)."""
import numpy as np
import pandas as pd

from aqp.transform.build_hourly import period_start
from aqp.transform.weather import start_labelled


def records(sensor, stamps):
    return pd.DataFrame({"location_id": 1, "sensors_id": sensor, "parameter": "pm25",
                         "utc": pd.to_datetime(stamps, utc=True)})


def test_archive_stamp_is_the_end_of_the_period():
    # station 7441: the archive's 13:00+07:00 is the API period 05:00 -> 06:00 UTC
    hourly = records(1, ["2024-06-02T05:00", "2024-06-02T06:00", "2024-06-02T09:00"])  # with a gap
    five = records(2, ["2024-06-02T05:00", "2024-06-02T05:05", "2024-06-02T05:10"])
    single = records(3, ["2024-06-02T08:00"])
    raw = pd.concat([five, single, hourly], ignore_index=True).sample(frac=1, random_state=0)
    got = raw.assign(start=period_start(raw)).sort_values(["sensors_id", "utc"])
    shift = (got.utc - got.start).dt.total_seconds() / 60
    assert shift.tolist() == [60, 60, 60, 5, 5, 5, 60]
    # the five-minute record stamped on the full hour belongs to the hour that ends there
    assert got.loc[got.sensors_id == 2, "start"].min() == pd.Timestamp("2024-06-02 04:55", tz="UTC")


def test_accumulated_weather_moves_to_the_start_label():
    utc = pd.to_datetime(["2024-01-01 00:00", "2024-01-01 01:00", "2024-01-01 02:00", "2024-01-01 05:00"], utc=True)
    w = pd.DataFrame({"utc": utc, "precipitation": [1.0, 2.0, 3.0, 4.0], "shortwave_radiation": [10.0, 20, 30, 40],
                      "temperature_2m": [15.0, 16, 17, 18]})
    out = start_labelled(w)
    assert np.array_equal(out.precipitation, [2.0, 3.0, np.nan, np.nan], equal_nan=True)  # no 03:00 -> unknown
    assert np.array_equal(out.shortwave_radiation, [20.0, 30.0, np.nan, np.nan], equal_nan=True)
    assert out.temperature_2m.tolist() == [15.0, 16, 17, 18]  # instantaneous values keep their label
    assert w.precipitation.tolist() == [1.0, 2.0, 3.0, 4.0]  # the input is not modified
