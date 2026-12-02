"""transform/history_qc.py on made-up records with known answers; needs no project data."""
import numpy as np
import pandas as pd

from aqp.transform import history_qc, qc

NO_EXCEPTIONS = pd.DataFrame(columns=["location_id", "sensors_id", "label", "until_archive_utc"])


def _raw(times, values, location=7441, sensor=1):
    return pd.DataFrame({"location_id": location, "sensors_id": sensor, "datetime": times, "parameter": "pm25",
                         "units": "µg/m³", "value": values})


def test_the_two_ids_become_one_station_and_sentinels_are_dropped():
    times = [f"2017-03-01T{h:02d}:00:00+07:00" for h in range(1, 7)]
    a = _raw(times, [10.0, 11.0, -999.0, 13.0, 14.0, 15.0])
    b = _raw(times[:2], [10.0, 11.0], location=2539, sensor=2)
    hourly, steps, share = history_qc.to_hourly(pd.concat([a, b]), NO_EXCEPTIONS)
    assert hourly.location_id.unique().tolist() == [7441] and len(hourly) == 5
    assert steps.set_index("step").removed["B6_HQ1_same_period"] == 2
    assert steps.set_index("step").removed["B4_sentinels"] == 1 and share == 1.0
    # the archive stamp is the end of the hour: 01:00 local is stored as the start, 00:00 local
    assert hourly.utc.iloc[0] == pd.Timestamp("2017-02-28T17:00:00Z")


def test_records_from_the_study_window_are_left_out():
    times = ["2022-10-31T23:00:00+07:00", "2022-11-01T00:00:00+07:00", "2022-11-01T01:00:00+07:00"]
    hourly, _, _ = history_qc.to_hourly(_raw(times, [10.0, 11.0, 12.0]), NO_EXCEPTIONS)
    assert hourly.value.tolist() == [10.0, 11.0]  # the third record covers 00:00-01:00 of 1 November


def test_single_station_qc_flags_range_stuck_and_unconfirmed_spikes():
    utc = pd.date_range("2018-01-01", periods=48, freq="h", tz="UTC")
    value = 20.0 + np.arange(48) % 5
    value[5] = 5000.0  # out of range
    value[10:20] = 33.0  # stuck for 10 hours (integer station needs 8)
    value[30] = 300.0  # spike with nothing to confirm it
    h = pd.DataFrame({"location_id": 7441, "source": "us_embassy", "parameter": "pm25", "unit": "µg/m³",
                      "utc": utc, "value": value, "n_raw": 1, "n_expected": 1})
    out, summary = history_qc.quality_control(h, share_integer=1.0)
    assert out.qc_level[5] == "invalid" and "Q2_range" in out.qc_reasons[5]
    assert (out.qc_level[10:20] == "invalid").all()
    assert out.qc_level[30] == "suspect" and out.qc_reasons[30] == "Q7_spike"
    assert out.qc_level[40] == "ok" and set(summary.rule) == set(history_qc.APPLIED)


def test_the_spike_rule_is_the_one_of_the_main_pipeline():
    x = pd.Series([10.0] * 12, index=pd.date_range("2018-01-01", periods=12, freq="h"))
    x.iloc[6] = 200.0
    assert len(qc.spike_hours(x, pd.Series(np.nan, index=x.index))) == 1
    assert len(qc.spike_hours(x, pd.Series(150.0, index=x.index))) == 0  # the other stations confirm it
