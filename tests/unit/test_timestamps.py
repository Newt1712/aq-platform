"""profiling/timestamps.py (T1-T3) and the declared exceptions of build_hourly B6, on made-up records."""
import pandas as pd

from aqp.profiling import timestamps as T
from aqp.transform.build_hourly import period_start, start_labelled

CONVENTION = pd.DataFrame({"location_id": [7441], "sensors_id": [1], "label": ["start"],
                           "until_archive_utc": ["2024-06-12T17:00:00Z"]})


def utc(*hours):
    return pd.to_datetime([f"2024-06-12T{h:02d}:00:00Z" for h in hours], utc=True)


def api(*periods):
    return [[{"value": v, "period": {"datetimeFrom": {"utc": f"2024-06-12T{a:02d}:00:00Z"},
                                     "datetimeTo": {"utc": f"2024-06-12T{a + 1:02d}:00:00Z"}}}
             for a, v in periods]]


def test_declared_exception_keeps_the_stamp_and_the_change_does_not_duplicate_an_hour():
    # the real case: stamps 17:00 (start convention) and 18:00 (end convention) are the same hour
    raw = pd.DataFrame({"location_id": 7441, "sensors_id": 1, "parameter": "pm25",
                        "utc": utc(15, 16, 17, 18, 19), "value": [60.0, 80.0, 99.0, 99.0, 42.0]})
    start = period_start(raw, start_labelled(raw, CONVENTION))
    assert start.tolist() == utc(15, 16, 17, 17, 18).tolist()
    assert len(raw.assign(utc=start).drop_duplicates(["utc", "value"])) == 4
    other = raw.assign(location_id=1)
    assert not start_labelled(other, CONVENTION).any()  # only the declared sensor


def test_classes():
    rec = pd.DataFrame({"utc": utc(10, 11, 12, 13), "value": [5.0, 7.0, 7.0, 1.0]})
    ends, starts = T.api_periods(api((9, 5.0), (10, 7.0), (11, 7.0), (12, 7.0)))
    # 10:00 -> period ending at 10 has 5; 11: ends 7 and starts 7; 12: both; 13: neither value matches
    assert T.classify(rec, ends, starts).tolist() == ["end", "both", "both", "no_match"]
    only_start = T.api_periods(api((10, 5.0)))
    assert T.classify(rec.iloc[:1], *only_start).tolist() == ["start"]


def judged(cls, location=1, hour=10):
    rec = pd.DataFrame({"location_id": location, "sensors_id": 1, "utc": utc(*[hour] * len(cls)), "value": 1.0,
                        "cls": cls})
    return T.judge(rec, CONVENTION)


def test_one_contradiction_fails_the_gate():
    assert T.problems(judged(["end"] * 50), [1]) == []
    assert "contradict" in T.problems(judged(["end"] * 50 + ["start"]), [1])[0]
    assert T.problems(judged(["start"], 7441, 10), [7441]) == []  # declared start, before the change
    assert "contradict" in T.problems(judged(["start"], 7441, 19), [7441])[0]  # after it, "start" is wrong


def test_a_station_without_a_confirming_record_fails_the_gate():
    out = T.problems(judged(["both", "no_match"]), [1, 2])
    assert len(out) == 1 and "[1, 2]" in out[0]
    assert "no evidence" in T.problems(pd.DataFrame(), [1])[0]
