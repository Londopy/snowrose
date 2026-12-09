import dataclasses
import json
import math
import os
import shutil
from datetime import timedelta

import numpy as np
import pytest

from socal_snow import config, points, store
from socal_snow.run import run_area
from socal_snow.zones import Zones
from tests.rows import row

CFG = config.load_config()
START = config.season_start(CFG)
STAMP = {"socal_snowpack": "aaaa", "socal_snow": "0.1.0", "params": "bbbb"}
GROUND = np.array([2563.0, 2230.0])


def make_zones():
    cells = np.ones((2, 5, 8), np.int32)
    cells[1, 4] = 0
    horizon = np.zeros((2, 5, 8, 36), np.float32)
    horizon[cells == 0] = np.nan
    return Zones(
        slugs=["baldy", "thunder"],
        lat=np.array([34.29, 34.27]),
        lon=np.array([-117.65, -117.61]),
        summit_m=np.array([3068.0, 2616.0]),
        cells=cells,
        horizon=horizon,
    )


ZONES = make_zones()


def weather(valid):
    """A cold storm in hours 6 to 17 of the season, then clear days with a warm afternoon."""
    h = (valid - START) / timedelta(hours=1)
    storm = 6 <= h < 18
    warm = math.cos(2 * math.pi * (valid.hour - 23) / 24)
    return row(
        valid,
        n=2,
        t2m_c=-6.0 if storm else -1.0 + 5.0 * warm,
        precip_mm=2.0 if storm else 0.0,
        z0c_m=1800.0 if storm else 3300.0,
        rh0c_pct=95.0,
        u700_ms=12.0 if storm else 3.0,
        cloud_pct=90.0 if storm else 0.0,
        sw_wm2=40.0 if storm else max(0.0, 500.0 * warm),
    )


class Feed:
    """A fetch_row that answers from the formula above and remembers what it was asked for."""

    def __init__(self, none_from=None, fail_at=None):
        self.calls = []
        self.none_from = none_from
        self.fail_at = fail_at

    def __call__(self, valid):
        self.calls.append(valid)
        if self.fail_at is not None and valid == self.fail_at:
            raise OSError("example.test: got 2 of 4 bytes, after 3 tries")
        if self.none_from is not None and valid >= self.none_from:
            return None
        return weather(valid)


def go(data_dir, hours, feed=None, stamp=STAMP, max_hours=1000, now=None, forecast=None):
    now = now or START + timedelta(hours=hours)
    return run_area("baldy", data_dir, now, CFG, ZONES, GROUND, feed or Feed(), stamp, max_hours, fetch_forecast=forecast)


def tree(data_dir, *tops):
    out = {}
    for top in tops:
        for folder, _, names in os.walk(os.path.join(data_dir, top)):
            for name in names:
                path = os.path.join(folder, name)
                with open(path, "rb") as f:
                    out[os.path.relpath(path, data_dir)] = f.read()
    return out


def hour_file(data_dir, h):
    return store.hour_path(data_dir, "baldy", START + timedelta(hours=h))


def read(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def test_first_run_starts_at_the_season_start(tmp_path):
    status = go(tmp_path, 5)
    assert [os.path.exists(hour_file(tmp_path, h)) for h in range(1, 7)] == [True] * 5 + [False]
    assert read(tmp_path / "out" / "baldy" / "latest.json") == read(hour_file(tmp_path, 5))
    assert status["hours_added"] == 5 and status["stale"] is False and status["lag_h"] == 0
    assert status["last_valid"] == "2026-11-01T05:00Z"
    assert read(tmp_path / "status.json")["areas"]["baldy"] == status
    assert len(points.load_rows(tmp_path, "baldy", START, START + timedelta(days=1))) == 6


def test_split_runs_equal_one_run(tmp_path):
    one, three = tmp_path / "one", tmp_path / "three"
    go(one, 30)
    for hours in (10, 20, 30):
        go(three, hours)
    assert tree(one, "out", "points") == tree(three, "out", "points")
    a, b = (store.load_snapshot(d, "baldy", STAMP) for d in (one, three))
    assert a[0] == b[0]
    np.testing.assert_array_equal(a[1].swe_mm, b[1].swe_mm)


def test_rerun_with_nothing_new_changes_only_the_status(tmp_path):
    go(tmp_path, 8)
    before = tree(tmp_path, "out", "points", "state")
    feed = Feed()
    status = go(tmp_path, 8, feed, now=START + timedelta(hours=8, minutes=40))
    assert tree(tmp_path, "out", "points", "state") == before
    assert status["hours_added"] == 0 and feed.calls == []


def test_late_hrrr_stops_cleanly(tmp_path):
    status = go(tmp_path, 5, Feed(none_from=START + timedelta(hours=4)))
    assert status["hours_added"] == 3 and status["last_valid"] == "2026-11-01T03:00Z"
    assert status["lag_h"] == 2 and status["stale"] is False
    assert sorted(os.listdir(os.path.dirname(hour_file(tmp_path, 1)))) == ["01.json", "02.json", "03.json"]
    later = go(tmp_path, 10, Feed(none_from=START + timedelta(hours=4)))
    assert later["lag_h"] == 7 and later["stale"] is True


def test_nothing_published_at_all_is_stale_and_writes_no_hours(tmp_path):
    status = go(tmp_path, 5, Feed(none_from=START))
    assert status["last_valid"] is None and status["stale"] is True and status["hours_added"] == 0
    assert not os.path.exists(tmp_path / "out")


def test_cap_limits_a_catch_up(tmp_path):
    status = go(tmp_path, 100, max_hours=72)
    assert status["hours_added"] == 72 and status["last_valid"] == "2026-11-04T00:00Z"
    assert go(tmp_path, 100, max_hours=72)["hours_added"] == 28


def test_fetch_failure_keeps_finished_hours(tmp_path):
    with pytest.raises(OSError, match="example.test"):
        go(tmp_path, 8, Feed(fail_at=START + timedelta(hours=5)))
    assert [os.path.exists(hour_file(tmp_path, h)) for h in range(1, 6)] == [True] * 4 + [False]
    assert len(points.load_rows(tmp_path, "baldy", START, START + timedelta(days=1))) == 5
    feed = Feed()
    go(tmp_path, 8, feed)
    assert feed.calls[0] == START + timedelta(hours=5)
    clean = tmp_path / "clean"
    go(clean, 8)
    assert tree(tmp_path, "out", "points") == tree(clean, "out", "points")


def test_an_hour_archived_but_not_published_is_finished_next_run(tmp_path):
    go(tmp_path, 6)
    clean = tree(tmp_path, "out")
    os.remove(hour_file(tmp_path, 6))
    os.remove(tmp_path / "out" / "baldy" / "latest.json")
    feed = Feed()
    go(tmp_path, 6, feed)
    assert feed.calls == [] and tree(tmp_path, "out") == clean


def test_new_model_stamp_replays_the_archive(tmp_path):
    go(tmp_path, 30)
    before = tree(tmp_path, "out")
    newer = {**STAMP, "params": "cccc"}
    feed = Feed()
    go(tmp_path, 31, feed, stamp=newer)
    assert feed.calls == [START + timedelta(hours=31)]
    assert read(hour_file(tmp_path, 31))["model"] == newer
    after = tree(tmp_path, "out")
    latest = os.path.join("out", "baldy", "latest.json")
    assert {k: v for k, v in after.items() if k in before and k != latest} == {
        k: v for k, v in before.items() if k != latest
    }
    assert read(tmp_path / "state" / "baldy" / "latest.json")["model"] == newer
    assert store.load_snapshot(tmp_path, "baldy", STAMP) is None


def test_lost_snapshot_gives_the_same_answer(tmp_path):
    kept, lost = tmp_path / "kept", tmp_path / "lost"
    go(kept, 30)
    shutil.copytree(kept, lost)
    shutil.rmtree(lost / "state")
    go(kept, 31)
    go(lost, 31)
    with open(hour_file(kept, 31), "rb") as a, open(hour_file(lost, 31), "rb") as b:
        assert a.read() == b.read()


def test_snapshot_is_written_at_00z(tmp_path):
    go(tmp_path, 30)
    pointer = read(tmp_path / "state" / "baldy" / "latest.json")
    assert pointer["valid"] == "2026-11-02T00:00Z" and pointer["file"] == "2026-11-02.npz"
    assert os.path.exists(tmp_path / "state" / "baldy" / "2026-11-02.npz")
    valid, state = store.load_snapshot(tmp_path, "baldy", STAMP)
    assert valid == START + timedelta(hours=24) and state.hour_index == 24


def test_a_gap_in_the_archive_is_refused(tmp_path):
    go(tmp_path, 6)
    day = tmp_path / "points" / "baldy" / "2026-11-01.json"
    doc = read(day)
    del doc["hours"]["2026-11-01T03:00Z"]
    day.write_text(json.dumps(doc), encoding="utf-8")
    with pytest.raises(ValueError, match="2026-11-01T03:00Z"):
        go(tmp_path, 7, stamp={**STAMP, "params": "dddd"})


def test_record_is_labelled(tmp_path):
    go(tmp_path, 20)
    for h in (1, 12, 20):
        rec = read(hour_file(tmp_path, h))
        assert rec["notice"] == config.NOTICE and rec["schema"] == 1 and rec["model"] == STAMP
        assert rec["peaks"]["baldy"]["has_terrain"] == [1] * 40
        assert rec["peaks"]["thunder"]["has_terrain"] == [1] * 32 + [0] * 8


def test_record_shows_the_storm(tmp_path):
    go(tmp_path, 20)
    rec = read(hour_file(tmp_path, 17))
    assert rec["valid"] == "2026-11-01T17:00Z" and rec["source"] == {
        "model": "HRRR",
        "cycle": "2026-11-01T16:00Z",
        "lead_h": 1,
    }
    assert rec["index_scale"] == 100 and len(rec["aspects"]) == 8 and len(rec["band_edges_m"]) == 6
    peak = rec["peaks"]["baldy"]
    assert peak["weather"]["precip_mm"] == 2.0 and len(peak["weather"]["t_c"]) == 5
    assert peak["weather"]["wind_from_deg"] == 270 and peak["weather"]["cloud_pct"] == 90
    for key in ("storm", "wind", "wet", "persistent", "surface", "swe_mm", "snow_mm"):
        assert len(peak[key]) == 40, key
    assert all(isinstance(v, int) for v in peak["storm"] + peak["surface"])
    assert min(peak["storm"]) >= 45  # 22 mm of new snow on every aspect
    assert min(peak["snow_mm"]) == 2.0
    assert rec["surface_names"][peak["surface"][0]] in ("powder", "wind-affected")


def test_a_failed_run_still_reports_the_lag(tmp_path):
    go(tmp_path, 8)
    with pytest.raises(OSError):
        go(tmp_path, 20, Feed(fail_at=START + timedelta(hours=9)))
    status = read(tmp_path / "status.json")["areas"]["baldy"]
    assert status["last_valid"] == "2026-11-01T08:00Z" and status["lag_h"] == 12 and status["stale"] is True
    assert "example.test" in status["error"]


def test_a_peak_publishes_what_a_run_of_it_alone_gives(tmp_path):
    go(tmp_path / "both", 40)
    # one solar clock per area, so the lone peak keeps the pair's mean longitude
    alone = Zones(slugs=["thunder"], lat=ZONES.lat[1:], lon=np.array([ZONES.lon.mean()]), summit_m=ZONES.summit_m[1:],
                  cells=ZONES.cells[1:], horizon=ZONES.horizon[1:])

    class One(Feed):
        def __call__(self, valid):
            r = super().__call__(valid)
            return dataclasses.replace(r, **{f: getattr(r, f)[1:] for f in points.SOURCES})

    run_area("baldy", tmp_path / "one", START + timedelta(hours=40), CFG, alone, GROUND[1:], One(), STAMP, 1000)
    for h in (3, 20, 40):
        both = read(hour_file(tmp_path / "both", h))["peaks"]["thunder"]
        assert both == read(hour_file(tmp_path / "one", h))["peaks"]["thunder"], h


def test_a_failure_while_replaying_is_reported_too(tmp_path):
    go(tmp_path, 6)
    day = tmp_path / "points" / "baldy" / "2026-11-01.json"
    doc = read(day)
    del doc["hours"]["2026-11-01T03:00Z"]
    day.write_text(json.dumps(doc), encoding="utf-8")
    with pytest.raises(ValueError):
        go(tmp_path, 7)
    status = read(tmp_path / "status.json")["areas"]["baldy"]
    assert "2026-11-01T03:00Z" in status["error"] and status["stale"] is True


def test_a_good_run_reports_no_error(tmp_path):
    assert go(tmp_path, 3)["error"] is None


def test_before_the_season_nothing_is_fetched(tmp_path):
    feed = Feed()
    status = go(tmp_path, 0, feed, now=START - timedelta(hours=5))
    assert feed.calls == [] and not os.path.exists(tmp_path / "points")
    assert status["last_valid"] is None and status["stale"] is False and status["hours_added"] == 0


def test_status_and_snapshot_pointer_carry_the_notice(tmp_path):
    go(tmp_path, 30)
    assert read(tmp_path / "status.json")["notice"] == config.NOTICE
    assert read(tmp_path / "state" / "baldy" / "latest.json")["notice"] == config.NOTICE


def test_an_older_hour_never_replaces_latest(tmp_path):
    go(tmp_path, 6)
    newest = read(tmp_path / "out" / "baldy" / "latest.json")
    old = read(hour_file(tmp_path, 2))
    os.remove(hour_file(tmp_path, 2))
    assert store.write_hour(tmp_path, "baldy", old) is True
    assert read(tmp_path / "out" / "baldy" / "latest.json") == newest


def at(h):
    return START + timedelta(hours=h)


def no_forecast():
    return Feed(none_from=START)


def outlook_file(data_dir, name="latest.json"):
    return read(os.path.join(data_dir, "outlook", "baldy", name))


def day_path(data_dir, day):
    return os.path.join(data_dir, "days", "baldy", day + ".json")


def test_the_outlook_steps_on_from_the_newest_hour(tmp_path):
    feed = Feed()
    status = go(tmp_path, 30, forecast=feed)
    doc = outlook_file(tmp_path)
    assert doc["issued"] == status["last_valid"] == "2026-11-02T06:00Z"
    assert doc["ran_at"] == status["ran_at"] and doc["area"] == "baldy"
    assert doc["hours"] == status["outlook_h"] == 48
    assert doc["forecast"]["valid"][0] == "2026-11-02T07:00Z" and len(doc["forecast"]["valid"]) == 48
    assert feed.calls == [at(h) for h in range(31, 79)]


def test_the_outlook_leaves_the_record_alone(tmp_path):
    plain, with_outlook = tmp_path / "plain", tmp_path / "with"
    for hours in (30, 31):
        go(plain, hours)
        go(with_outlook, hours, forecast=Feed())
        assert tree(plain, "points", "state", "out") == tree(with_outlook, "points", "state", "out")


def test_a_forecast_hour_matches_the_analysis_given_the_same_weather(tmp_path):
    stopped, carried = tmp_path / "stopped", tmp_path / "carried"
    go(stopped, 30, forecast=Feed())
    go(carried, 32, forecast=no_forecast())
    first = outlook_file(stopped)["days"][0]
    assert (first["day"], first["analysed"], first["forecast"], first["complete"]) == ("2026-11-01", 22, 2, False)
    assert first["peaks"] == read(day_path(carried, "2026-11-01"))["peaks"]


def test_the_outlook_covers_every_local_day_it_reaches(tmp_path):
    go(tmp_path, 30, forecast=Feed())
    doc = outlook_file(tmp_path)
    assert [(d["day"], d["analysed"], d["forecast"]) for d in doc["days"]] == [
        ("2026-11-01", 22, 2), ("2026-11-02", 0, 24), ("2026-11-03", 0, 22)]  # fmt: skip
    baldy = doc["forecast"]["peaks"]["baldy"]
    assert len(baldy["t_c"]) == 48 and len(baldy["t_c"][0]) == 5 and len(baldy["snow_mm"][0]) == 5
    assert doc["forecast"]["lead_h"] == [1] * 48 and doc["forecast"]["cycle"][0] == "2026-11-02T06:00Z"
    assert sorted(baldy) == ["cloud_pct", "precip_mm", "snow_level_m", "snow_mm", "sw_wm2", "t_c", "wind_from_deg", "wind_ms"]


def test_a_short_forecast_gives_a_short_outlook(tmp_path):
    status = go(tmp_path, 30, forecast=Feed(none_from=at(36)))
    doc = outlook_file(tmp_path)
    assert doc["hours"] == status["outlook_h"] == 5
    assert doc["forecast"]["valid"][-1] == "2026-11-02T11:00Z"
    assert [(d["day"], d["forecast"]) for d in doc["days"]] == [("2026-11-01", 2), ("2026-11-02", 3)]


def test_no_forecast_at_all_still_publishes_today(tmp_path):
    status = go(tmp_path, 30, forecast=no_forecast())
    doc = outlook_file(tmp_path)
    assert doc["hours"] == status["outlook_h"] == 0 and doc["forecast"]["valid"] == []
    assert [(d["day"], d["analysed"], d["forecast"]) for d in doc["days"]] == [("2026-11-01", 22, 0)]


def test_a_forecast_failure_keeps_the_hours(tmp_path):
    with pytest.raises(OSError, match="example.test"):
        go(tmp_path, 30, forecast=Feed(fail_at=at(33)))
    assert all(os.path.exists(hour_file(tmp_path, h)) for h in range(1, 31))
    status = read(tmp_path / "status.json")["areas"]["baldy"]
    assert status["error"].startswith("OSError") and status["last_valid"] == "2026-11-02T06:00Z"
    assert status["outlook_h"] is None and not os.path.exists(tmp_path / "outlook")
    assert read(day_path(tmp_path, "2026-11-01"))["analysed"] == 22


def test_a_run_stopped_by_its_cap_makes_no_outlook(tmp_path):
    feed = Feed()
    status = go(tmp_path, 30, max_hours=10, forecast=feed)
    assert feed.calls == [] and status["outlook_h"] is None and not os.path.exists(tmp_path / "outlook")
    assert read(day_path(tmp_path, "2026-10-31"))["analysed"] == 8


def test_without_a_forecast_feed_nothing_new_is_written(tmp_path):
    status = go(tmp_path, 30)
    assert status["outlook_h"] is None
    assert sorted(os.listdir(tmp_path)) == ["out", "points", "state", "status.json"]


def test_finished_days_are_written_once(tmp_path):
    go(tmp_path, 60, forecast=no_forecast())
    done, today = day_path(tmp_path, "2026-11-01"), day_path(tmp_path, "2026-11-03")
    assert read(done)["complete"] is True and read(done)["analysed"] == 24
    assert (read(today)["analysed"], read(today)["complete"]) == (4, False)
    before = (open(done, "rb").read(), os.stat(done).st_mtime_ns)
    go(tmp_path, 70, forecast=no_forecast())
    assert (open(done, "rb").read(), os.stat(done).st_mtime_ns) == before
    assert read(today)["analysed"] == 14


def test_a_day_left_unfinished_is_finished_by_a_later_run(tmp_path):
    go(tmp_path, 30, forecast=no_forecast())
    assert read(day_path(tmp_path, "2026-11-01"))["complete"] is False
    go(tmp_path, 60, forecast=no_forecast())
    clean = tmp_path / "clean"
    go(clean, 60, forecast=no_forecast())
    assert tree(tmp_path, "days") == tree(clean, "days")
    assert sorted(os.listdir(tmp_path / "days" / "baldy")) == [f"2026-{d}.json" for d in ("10-31", "11-01", "11-02", "11-03")]


def test_the_seasons_first_evening_is_a_short_complete_day(tmp_path):
    go(tmp_path, 30, forecast=no_forecast())
    doc = read(day_path(tmp_path, "2026-10-31"))
    assert (doc["analysed"], doc["forecast"], doc["complete"]) == (8, 0, True)
    assert all(s[:16] == "-" * 16 and "-" not in s[16:] for s in doc["peaks"]["baldy"]["surface"])


def test_a_day_file_says_what_the_hour_files_say(tmp_path):
    go(tmp_path, 40, forecast=no_forecast())
    doc = read(day_path(tmp_path, "2026-11-01"))
    hours = [read(hour_file(tmp_path, h)) for h in range(9, 33)]
    for slug in ("baldy", "thunder"):
        peak = doc["peaks"][slug]
        assert peak["surface"][3] == "".join(str(h["peaks"][slug]["surface"][3]) for h in hours)
        assert peak["storm"][3] == max(h["peaks"][slug]["storm"][3] for h in hours)
        assert peak["weather"]["precip_mm"] == round(sum(h["peaks"][slug]["weather"]["precip_mm"] for h in hours), 2)
    assert doc["peaks"]["thunder"]["has_terrain"][32:] == [0] * 8
    assert (doc["schema"], doc["area"], doc["aspects"][0], doc["index_scale"]) == (1, "baldy", "N", 100)


def test_two_outlooks_in_one_block_keep_one(tmp_path):
    go(tmp_path, 25, forecast=Feed())
    first = outlook_file(tmp_path)
    go(tmp_path, 29, forecast=Feed())
    assert outlook_file(tmp_path, "index.json")["issued"] == ["2026-11-02T01:00Z"]
    assert outlook_file(tmp_path, os.path.join("2026-11-02", "01.json")) == first
    assert not os.path.exists(tmp_path / "outlook" / "baldy" / "2026-11-02" / "05.json")
    assert outlook_file(tmp_path)["issued"] == "2026-11-02T05:00Z"
    go(tmp_path, 37, forecast=Feed())
    assert outlook_file(tmp_path, "index.json")["issued"] == ["2026-11-02T01:00Z", "2026-11-02T13:00Z"]
    assert outlook_file(tmp_path)["issued"] == "2026-11-02T13:00Z"
    assert outlook_file(tmp_path, os.path.join("2026-11-02", "13.json")) == outlook_file(tmp_path)


def test_outlook_and_day_files_carry_the_notice_and_stamp(tmp_path):
    go(tmp_path, 30, forecast=Feed())
    for doc in (outlook_file(tmp_path), outlook_file(tmp_path, os.path.join("2026-11-02", "06.json")),
                read(day_path(tmp_path, "2026-11-01"))):  # fmt: skip
        assert doc["notice"] == config.NOTICE and doc["model"] == STAMP and doc["schema"] == 1
    assert outlook_file(tmp_path, "index.json")["notice"] == config.NOTICE


def test_the_outlook_names_the_peaks_and_the_lines(tmp_path):
    go(tmp_path, 30, forecast=Feed())
    doc = outlook_file(tmp_path)
    assert doc["levels"] == {"watch": 20, "elevated": 45, "strong": 75}
    assert doc["peaks"]["baldy"] == {"name": "Mt. Baldy (San Antonio)", "summit_ft": 10064, "cells": [1] * 40}
    assert doc["peaks"]["thunder"]["cells"] == [1] * 32 + [0] * 8 and list(doc["peaks"]) == ["baldy", "thunder"]


def test_before_the_season_no_outlook_is_asked_for(tmp_path):
    feed = Feed()
    status = go(tmp_path, 0, now=START - timedelta(hours=3), forecast=feed)
    assert feed.calls == [] and status["outlook_h"] is None and not os.path.exists(tmp_path / "outlook")


def test_a_rerun_with_no_new_hour_keeps_the_outlook_it_has(tmp_path):
    go(tmp_path, 30, forecast=Feed())
    before = tree(tmp_path, "outlook", "days")
    feed = Feed()
    status = go(tmp_path, 30, now=at(30) + timedelta(minutes=20), forecast=feed)
    assert feed.calls == [] and status["outlook_h"] == 48
    assert tree(tmp_path, "outlook", "days") == before


def test_an_empty_outlook_is_tried_again(tmp_path):
    go(tmp_path, 30, forecast=no_forecast())
    assert not os.path.exists(tmp_path / "outlook" / "baldy" / "index.json")
    status = go(tmp_path, 30, now=at(30) + timedelta(minutes=20), forecast=Feed())
    assert status["outlook_h"] == 48 and outlook_file(tmp_path)["hours"] == 48
    assert outlook_file(tmp_path, "index.json")["issued"] == ["2026-11-02T06:00Z"]
    assert outlook_file(tmp_path, os.path.join("2026-11-02", "06.json"))["hours"] == 48


def trace(valid):
    """The usual weather with a trace of precipitation that the archive rounds away."""
    plain = weather(valid)
    return dataclasses.replace(plain, precip_mm=plain.precip_mm + 0.004, t2m_c=plain.t2m_c + 0.004)


def mixed(valid):
    """Steady precipitation with the freezing level among the bands."""
    return dataclasses.replace(weather(valid), precip_mm=np.full(2, 2.0), z0c_m=np.full(2, 2700.0))


def test_a_forecast_row_is_rounded_as_the_archive_rounds_it(tmp_path):
    stopped, carried = tmp_path / "stopped", tmp_path / "carried"
    go(stopped, 30, feed=trace, forecast=trace)
    go(carried, 80, feed=trace, forecast=no_forecast())
    ahead = outlook_file(stopped)["days"][1]
    assert (ahead["day"], ahead["forecast"]) == ("2026-11-02", 24)
    assert ahead["peaks"] == read(day_path(carried, "2026-11-02"))["peaks"]


def test_forecast_snowfall_is_listed_by_band(tmp_path):
    stopped, carried = tmp_path / "stopped", tmp_path / "carried"
    go(stopped, 30, feed=mixed, forecast=mixed)
    go(carried, 40, feed=mixed)
    snow = outlook_file(stopped)["forecast"]["peaks"]["baldy"]["snow_mm"]
    assert snow[0] == read(hour_file(carried, 31))["peaks"]["baldy"]["snow_mm"][::8]
    assert snow[0][0] < snow[0][4]


def test_a_run_that_reaches_now_on_its_last_allowed_hour_makes_an_outlook(tmp_path):
    status = go(tmp_path, 30, max_hours=30, forecast=Feed())
    assert (status["hours_added"], status["outlook_h"]) == (30, 48)


def test_a_day_file_carries_the_stamp_of_its_last_hour(tmp_path):
    newer = {**STAMP, "params": "cccc"}
    go(tmp_path, 20, forecast=no_forecast())
    go(tmp_path, 40, stamp=newer, forecast=no_forecast())
    assert read(hour_file(tmp_path, 9))["model"] == STAMP
    assert read(day_path(tmp_path, "2026-11-01"))["model"] == newer


def test_a_late_analysis_dates_the_day_and_outlook_by_its_newest_hour(tmp_path):
    status = go(tmp_path, 33, feed=Feed(none_from=at(32)), now=at(33) + timedelta(minutes=20), forecast=Feed())
    doc = outlook_file(tmp_path)
    assert status["last_valid"] == doc["issued"] == "2026-11-02T07:00Z" and doc["ran_at"] == "2026-11-02T09:20Z"
    assert doc["forecast"]["valid"][0] == "2026-11-02T08:00Z"
    day = read(day_path(tmp_path, "2026-11-01"))
    assert (day["analysed"], day["complete"]) == (23, False)
    go(tmp_path, 40, forecast=no_forecast())
    day = read(day_path(tmp_path, "2026-11-01"))
    assert (day["analysed"], day["complete"]) == (24, True)


def test_a_new_model_redoes_the_outlook_even_without_a_new_hour(tmp_path):
    go(tmp_path, 30, forecast=Feed())
    newer = {**STAMP, "params": "cccc"}
    feed = Feed()
    status = go(tmp_path, 30, now=at(30) + timedelta(minutes=20), stamp=newer, forecast=feed)
    assert feed.calls and status["outlook_h"] == 48 and outlook_file(tmp_path)["model"] == newer


def test_a_run_cut_off_while_keeping_an_outlook_leaves_it_to_the_rerun(tmp_path, monkeypatch):
    real = store.write_atomic

    def cut_off(path, text):
        if os.path.join("outlook", "baldy", "2026-11-02") in str(path):
            raise OSError("cut off")
        real(path, text)

    monkeypatch.setattr(store, "write_atomic", cut_off)
    with pytest.raises(OSError, match="cut off"):
        go(tmp_path, 30, forecast=Feed())
    monkeypatch.setattr(store, "write_atomic", real)
    go(tmp_path, 30, now=at(30) + timedelta(minutes=20), forecast=Feed())
    assert outlook_file(tmp_path, "index.json")["issued"] == ["2026-11-02T06:00Z"]
    assert outlook_file(tmp_path, os.path.join("2026-11-02", "06.json")) == outlook_file(tmp_path)


def test_a_short_outlook_leaves_its_block_to_a_fuller_one(tmp_path):
    go(tmp_path, 30, forecast=Feed(none_from=at(36)))
    assert outlook_file(tmp_path)["hours"] == 5 and not os.path.exists(tmp_path / "outlook" / "baldy" / "index.json")
    go(tmp_path, 31, forecast=Feed())
    assert outlook_file(tmp_path, "index.json")["issued"] == ["2026-11-02T07:00Z"]
    assert outlook_file(tmp_path, os.path.join("2026-11-02", "07.json"))["hours"] == 48


def test_a_short_outlook_is_tried_again_within_the_hour(tmp_path):
    go(tmp_path, 30, forecast=Feed(none_from=at(36)))
    status = go(tmp_path, 30, now=at(30) + timedelta(minutes=20), forecast=Feed())
    assert status["outlook_h"] == 48 and outlook_file(tmp_path)["hours"] == 48
    assert outlook_file(tmp_path, os.path.join("2026-11-02", "06.json"))["hours"] == 48


def test_an_outlook_as_long_as_one_cycle_gives_is_kept(tmp_path):
    go(tmp_path, 30, forecast=Feed(none_from=at(30 + CFG.hrrr.max_lead_h)))
    assert outlook_file(tmp_path)["hours"] == CFG.hrrr.max_lead_h - 1
    assert outlook_file(tmp_path, "index.json")["issued"] == ["2026-11-02T06:00Z"]
    feed = Feed()
    go(tmp_path, 30, now=at(30) + timedelta(minutes=20), forecast=feed)
    assert feed.calls == []


def test_the_outlook_says_when_the_season_began(tmp_path):
    go(tmp_path, 30, forecast=Feed())
    assert outlook_file(tmp_path)["season_start"] == "2026-11-01T00:00Z"
