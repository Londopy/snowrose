import os
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import numpy as np
import pytest

from socal_snow import config, points
from socal_snow.hindcast.archive import archive_range, winter_bounds
from tests.rows import row

START = datetime(2017, 1, 20, tzinfo=timezone.utc)
HOUR = timedelta(hours=1)
SLUGS = {"baldy": ["baldy", "harwood"], "jacinto": ["jean"]}


class Feed:
    """A fetch_rows for two areas whose 2 m temperature is the hour number; some hours can be missing."""

    def __init__(self, missing=(), fail_at=None):
        self.calls = []
        self.missing = {START + h * HOUR for h in missing}
        self.fail_at = None if fail_at is None else START + fail_at * HOUR

    def __call__(self, valid):
        self.calls.append(valid)
        if valid == self.fail_at:
            raise OSError("example.test: HTTP 503, after 3 tries")
        if valid in self.missing:
            return None
        h = (valid - START) / HOUR
        return {area: row(valid, n=len(slugs), t2m_c=h, precip_mm=1.0) for area, slugs in SLUGS.items()}


def go(data_dir, hours, feed=None, first=0):
    return archive_range(data_dir, SLUGS, START + first * HOUR, START + hours * HOUR, feed or Feed())


def archived(data_dir, area, hours):
    return points.load_rows(data_dir, area, START, START + hours * HOUR)


def test_archives_every_hour_for_every_area(tmp_path):
    counts = go(tmp_path, 30)
    assert counts == {"added": 31, "filled": 0, "present": 0, "open_gap_h": 0}
    for area, slugs in SLUGS.items():
        rows = archived(tmp_path, area, 30)
        assert [r.valid for r in rows] == [START + h * HOUR for h in range(31)]
        assert rows[7].t2m_c.shape == (len(slugs),) and rows[7].t2m_c[0] == 7.0
    assert sorted(os.listdir(tmp_path / "points" / "jacinto")) == ["2017-01-20.json", "2017-01-21.json"]


def test_second_run_fetches_nothing(tmp_path):
    go(tmp_path, 12)
    feed = Feed()
    assert go(tmp_path, 12, feed) == {"added": 0, "filled": 0, "present": 13, "open_gap_h": 0}
    assert feed.calls == []


def test_a_missing_stretch_is_filled_and_counted(tmp_path):
    counts = go(tmp_path, 10, Feed(missing=(4, 5, 6)))
    assert counts == {"added": 8, "filled": 3, "present": 0, "open_gap_h": 0}
    rows = archived(tmp_path, "baldy", 10)
    assert [r.valid for r in rows] == [START + h * HOUR for h in range(11)]
    assert [r.lead_h for r in rows[3:8]] == [1, 0, 0, 0, 1]
    assert [float(r.t2m_c[0]) for r in rows[3:8]] == [3.0, 4.0, 5.0, 6.0, 7.0]
    assert all(float(r.precip_mm[0]) == 0.0 for r in rows[4:7])


def test_a_gap_at_the_end_is_left_open(tmp_path):
    counts = go(tmp_path, 10, Feed(missing=(9, 10)))
    assert counts == {"added": 9, "filled": 0, "present": 0, "open_gap_h": 2}
    assert archived(tmp_path, "baldy", 10)[-1].valid == START + 8 * HOUR


def test_a_gap_across_two_runs_is_filled_by_the_second(tmp_path):
    go(tmp_path, 10, Feed(missing=(9, 10)))
    counts = go(tmp_path, 15, Feed(missing=(9, 10, 11)), first=11)
    assert counts == {"added": 4, "filled": 3, "present": 0, "open_gap_h": 0}
    rows = archived(tmp_path, "jacinto", 15)
    assert [r.lead_h for r in rows[8:13]] == [1, 0, 0, 0, 1]


def test_a_gap_at_the_very_start_stays_open(tmp_path):
    counts = go(tmp_path, 5, Feed(missing=(0, 1)))
    assert counts == {"added": 4, "filled": 0, "present": 0, "open_gap_h": 2}
    assert archived(tmp_path, "baldy", 5)[0].valid == START + 2 * HOUR


def test_a_failure_keeps_what_was_archived(tmp_path):
    with pytest.raises(OSError, match="example.test"):
        go(tmp_path, 10, Feed(fail_at=6))
    assert len(archived(tmp_path, "baldy", 10)) == 6
    feed = Feed()
    counts = go(tmp_path, 10, feed)
    assert feed.calls[0] == START + 6 * HOUR and counts["present"] == 6 and counts["added"] == 5


def test_winter_bounds():
    start, end = winter_bounds(2022, config.load_config())
    assert start == datetime(2022, 11, 1, tzinfo=timezone.utc)
    assert end == datetime(2023, 5, 1, tzinfo=timezone.utc)


def test_hindcast_code_is_outside_the_ingest_stamp():
    here = os.path.dirname(config.DEFAULT)
    folders = {os.path.relpath(p, here).replace(os.sep, "/").split("/")[0] for p in config._ingest_files()}
    assert "hindcast" not in folders and "points.py" in folders and "data" in folders


class AreaFeed(Feed):
    """Like Feed, but each area and peak has its own temperature: hour + 100 * area + 10 * peak."""

    def __call__(self, valid):
        rows = super().__call__(valid)
        if rows is None:
            return None
        h = (valid - START) / HOUR
        return {
            a: replace(r, t2m_c=h + 100.0 * i + 10.0 * np.arange(len(r.t2m_c))) for i, (a, r) in enumerate(rows.items())
        }


def test_each_area_is_filled_from_its_own_rows(tmp_path):
    go(tmp_path, 6, AreaFeed(missing=(2, 3)))
    rows = archived(tmp_path, "jacinto", 6)
    assert [r.lead_h for r in rows[1:5]] == [1, 0, 0, 1]
    np.testing.assert_allclose([float(r.t2m_c[0]) for r in rows[1:5]], [101.0, 102.0, 103.0, 104.0])
    assert all(r.t2m_c.shape == (1,) for r in rows)


def test_an_hour_only_one_area_has_is_fetched_again(tmp_path):
    only_baldy = {"baldy": SLUGS["baldy"]}
    archive_range(tmp_path, only_baldy, START, START + 3 * HOUR, lambda v: {"baldy": Feed()(v)["baldy"]})
    feed = Feed()
    counts = go(tmp_path, 3, feed)
    assert feed.calls == [START + h * HOUR for h in range(4)]
    assert counts["present"] == 0 and len(archived(tmp_path, "jacinto", 3)) == 4


def test_a_range_with_nothing_published_is_all_open(tmp_path):
    counts = go(tmp_path, 3, Feed(missing=(0, 1, 2, 3)))
    assert counts == {"added": 0, "filled": 0, "present": 0, "open_gap_h": 4}


def test_a_long_gap_across_two_runs_is_filled_like_one_inside_a_run(tmp_path):
    go(tmp_path, 99, Feed(missing=range(20, 100)))
    counts = go(tmp_path, 130, Feed(missing=range(20, 120)), first=100)
    assert counts["filled"] == 100 and counts["open_gap_h"] == 0
    assert [r.lead_h for r in archived(tmp_path, "baldy", 130)].count(0) == 100
