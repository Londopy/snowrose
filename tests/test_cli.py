import numpy as np

from socal_snow import cli, config, points, run


def test_unknown_area_fails_and_names_the_known_ones(tmp_path, capsys):
    assert cli.main(["run", "--area", "tahoe", "--data", str(tmp_path)]) == 1
    assert "baldy" in capsys.readouterr().err


def test_run_prints_where_it_got_to(tmp_path, capsys, monkeypatch):
    seen = {}

    def fake_run_area(area, data_dir, now, cfg, zones, ground_m, fetch_row, stamp, max_hours, fetch_forecast):
        seen.update(area=area, data_dir=data_dir, peaks=len(zones.slugs), ground=len(ground_m), max_hours=max_hours,
                    tz=now.tzinfo is not None, stamp=sorted(stamp))
        return {"area": area, "last_valid": "2026-12-01T05:00Z", "lag_h": 0.3, "hours_added": 1, "stale": False}
    monkeypatch.setattr(run, "run_area", fake_run_area)
    assert cli.main(["run", "--area", "baldy", "--data", str(tmp_path), "--max-hours", "5"]) == 0
    assert capsys.readouterr().out.strip() == "baldy: 2026-12-01T05:00Z, +1 h, lag 0.3 h"
    assert seen == {"area": "baldy", "data_dir": str(tmp_path), "peaks": 7, "ground": 7, "max_hours": 5, "tz": True,
                    "stamp": ["ingest", "params", "socal_snow", "socal_snowpack"]}


def test_max_hours_defaults_to_the_config(tmp_path, monkeypatch):
    seen = []

    def fake_run_area(*args, **kw):
        seen.append(args[-1])
        return {"area": "baldy", "last_valid": None, "lag_h": None, "hours_added": 0, "stale": False}
    monkeypatch.setattr(run, "run_area", fake_run_area)
    assert cli.main(["run", "--area", "baldy", "--data", str(tmp_path)]) == 0
    assert seen == [72]


def test_a_stalled_run_exits_nonzero(tmp_path, capsys, monkeypatch):
    def fake_run_area(*args, **kw):
        return {"area": "baldy", "last_valid": "2026-12-01T05:00Z", "lag_h": 30.0, "hours_added": 0, "stale": True}

    monkeypatch.setattr(run, "run_area", fake_run_area)
    assert cli.main(["run", "--area", "baldy", "--data", str(tmp_path)]) == 1
    assert "30.0 h" in capsys.readouterr().err


def test_a_backfill_that_is_still_far_behind_exits_zero(tmp_path, monkeypatch):
    def fake_run_area(*args, **kw):
        return {"area": "baldy", "last_valid": "2026-11-04T00:00Z", "lag_h": 600.0, "hours_added": 72, "stale": True}

    monkeypatch.setattr(run, "run_area", fake_run_area)
    assert cli.main(["run", "--area", "baldy", "--data", str(tmp_path)]) == 0


def test_snowcover_archives_every_area_for_each_winter(tmp_path, capsys, monkeypatch):
    calls = []

    def fake_archive(data_dir, area, year, cells, zones, http, cfg, settings, layouts):
        calls.append((area, year, cells, zones.slugs[0], id(layouts)))
        return {"added": 3, "present": 1, "missing": 0, "no_index": 1, "skipped": 2, "unreadable": 4}

    monkeypatch.setattr(cli.snowcover, "archive_winter", fake_archive)
    monkeypatch.setattr(cli.zonecells, "cells_for", lambda peaks, zones, cache, cfg: f"cells of {peaks[0][0]}")
    args = ["snowcover", "--data", str(tmp_path), "--terrain", str(tmp_path), "--winters", "2021", "2022"]
    assert cli.main(args) == 0
    assert [(c[0], c[1]) for c in calls[:3]] == [("baldy", 2021), ("baldy", 2022), ("cucamonga", 2021)]
    assert len(calls) == 14 and calls[0][2] == "cells of baldy" and calls[0][3] == "baldy"
    assert len({c[4] for c in calls}) == 1  # one store of file headers for the whole run
    out = capsys.readouterr().out
    line = "baldy 2021-22: 3 added (1 without an index), 1 already there, 0 missing, 2 on another grid, 4 unreadable"
    assert line in out


def test_snowcover_can_be_kept_to_some_areas(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(cli.snowcover, "archive_winter",
                        lambda d, area, year, *rest: calls.append((area, year)) or dict.fromkeys(("added", "present", "missing", "no_index", "skipped", "unreadable"), 0))  # fmt: skip
    monkeypatch.setattr(cli.zonecells, "cells_for", lambda peaks, zones, cache, cfg: None)
    args = ["snowcover", "--data", str(tmp_path), "--terrain", str(tmp_path), "--winters", "2022", "--areas", "jacinto"]
    assert cli.main(args) == 0 and calls == [("jacinto", 2022)]


def test_archive_with_a_bad_time_says_what_a_time_looks_like(tmp_path, capsys):
    assert cli.main(["archive", "--data", str(tmp_path), "--from", "20 Jan 2017", "--to", "2017-01-20T05:00Z"]) == 1
    err = capsys.readouterr().err
    assert "--from" in err and "2017-01-20T00:00Z" in err


def test_archive_covers_every_area_by_default(tmp_path, capsys, monkeypatch):
    seen = {}

    def fake_archive_range(data_dir, slugs_by_area, start, end, fetch_rows):
        seen.update(areas=list(slugs_by_area), peaks=sum(len(s) for s in slugs_by_area.values()), hours=(end - start))
        return {"added": 6, "filled": 0, "present": 0, "open_gap_h": 0}

    monkeypatch.setattr(cli.archive, "archive_range", fake_archive_range)
    args = ["archive", "--data", str(tmp_path), "--from", "2017-01-20T00:00Z", "--to", "2017-01-20T05:00Z"]
    assert cli.main(args) == 0
    assert seen["areas"][0] == "baldy" and len(seen["areas"]) == 7 and seen["peaks"] == 34
    assert "6 added" in capsys.readouterr().out
    assert cli.main(args + ["--area", "jacinto"]) == 0
    assert seen["areas"] == ["jacinto"]


def test_archive_passes_each_areas_own_cells_and_grid_north(tmp_path, monkeypatch):
    seen = {}

    def fake_fetch_rows(valid, cells_by_area, north_by_area, http, cfg):
        seen.update(cells=cells_by_area, north=north_by_area)
        return None

    monkeypatch.setattr(points, "fetch_rows", fake_fetch_rows)
    args = ["archive", "--data", str(tmp_path), "--from", "2017-01-20T00:00Z", "--to", "2017-01-20T00:00Z"]
    assert cli.main(args) == 0
    cfg = config.load_config()
    for area in config.area_names(cfg):
        tables = cli.load_tables(area, cfg)
        np.testing.assert_array_equal(seen["north"][area], tables.grid_north)
        np.testing.assert_array_equal(seen["cells"][area], tables.cells)
    assert -13 < seen["north"]["baldy"][0] < -12


def test_archive_refuses_a_time_off_the_hour_or_a_backwards_range(tmp_path, capsys):
    base = ["archive", "--data", str(tmp_path)]
    assert cli.main(base + ["--from", "2017-01-20T00:30Z", "--to", "2017-01-20T05:00Z"]) == 1
    assert "on the hour" in capsys.readouterr().err
    assert cli.main(base + ["--from", "2017-01-21T00:00Z", "--to", "2017-01-20T05:00Z"]) == 1
    assert "after --to" in capsys.readouterr().err


def test_run_asks_for_forecasts_only_from_cycles_up_to_its_own_hour(tmp_path, monkeypatch):
    asked = []

    def fake_fetch_row(valid, cells, grid_north, http, cfg, newest_cycle=None):
        asked.append((valid, newest_cycle, len(cells)))

    def fake_run_area(area, data_dir, now, *rest, fetch_forecast):
        fetch_forecast(now)
        asked.append(now)
        return {"area": area, "last_valid": None, "lag_h": None, "hours_added": 0, "stale": False}

    monkeypatch.setattr(points, "fetch_row", fake_fetch_row)
    monkeypatch.setattr(run, "run_area", fake_run_area)
    assert cli.main(["run", "--area", "baldy", "--data", str(tmp_path)]) == 0
    (valid, newest, cells), now = asked
    assert valid == now and cells == 7
    assert newest == now.replace(minute=0, second=0, microsecond=0)
