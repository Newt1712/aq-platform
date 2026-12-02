"""ingest/history.py: no network, no project data."""
from datetime import timedelta

from aqp.config import DOWNLOAD_START
from aqp.ingest import firms_area, history


def test_history_stays_out_of_the_raw_folders_of_the_study_window(tmp_path):
    ext = history.extension_root(tmp_path)
    assert ext != tmp_path and (tmp_path / "raw") not in (ext / "raw").parents


def test_history_ends_the_day_before_the_study_downloads_start():
    assert history.HISTORY_END + timedelta(days=1) == DOWNLOAD_START


def test_fire_calls_cover_every_history_day_once():
    covered = [day + timedelta(days=i)
               for day, days, _ in firms_area.chunks(DOWNLOAD_START, history.HISTORY_START, history.HISTORY_END)
               for i in range(days)]
    n = (history.HISTORY_END - history.HISTORY_START).days + 1
    assert len(covered) == n == len(set(covered))
    assert covered[0] == history.HISTORY_START and covered[-1] == history.HISTORY_END
