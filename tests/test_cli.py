import json
from datetime import timedelta

import numpy as np

from socal_snow import cli, config, points, run
from tests.rows import row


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

    def fake_fetch_rows(valid, cells_by_area, north_by_area, http, cfg, newest_cycle=None):
        asked.append((valid, newest_cycle, sum(len(c) for c in cells_by_area.values())))

    def fake_run_area(area, data_dir, now, cfg, zones, ground_m, fetch_row, *rest, fetch_forecast):
        hour = now.replace(minute=0, second=0, microsecond=0)
        assert fetch_row(hour) is None and fetch_forecast(hour + timedelta(hours=1)) is None
        return {"area": area, "last_valid": None, "lag_h": None, "hours_added": 0, "stale": False}

    monkeypatch.setattr(points, "fetch_rows", fake_fetch_rows)
    monkeypatch.setattr(run, "run_area", fake_run_area)
    assert cli.main(["run", "--area", "baldy", "--data", str(tmp_path)]) == 0
    hour = min(valid for valid, _, _ in asked)
    assert all(newest == hour and cells == 7 for _, newest, cells in asked)


def nothing_published(valid, cells_by_area, north_by_area, http, cfg, newest_cycle=None):
    return None


def statuses(data_dir):
    with open(data_dir / "status.json", encoding="utf-8") as f:
        return json.load(f)["areas"]


def test_run_covers_every_area_by_default(tmp_path, monkeypatch):
    monkeypatch.setattr(points, "fetch_rows", nothing_published)
    cli.main(["run", "--data", str(tmp_path)])
    assert list(statuses(tmp_path)) == sorted(config.area_names(config.load_config()))
    assert len(statuses(tmp_path)) == 7


def test_run_can_be_kept_to_some_areas(tmp_path, monkeypatch):
    monkeypatch.setattr(points, "fetch_rows", nothing_published)
    cli.main(["run", "--data", str(tmp_path), "--area", "baldy", "--area", "crest"])
    assert list(statuses(tmp_path)) == ["baldy", "crest"]


def test_one_area_failing_leaves_the_others_running(tmp_path, capsys, monkeypatch):
    cfg = config.load_config()
    start = config.season_start(cfg)
    slugs = cli.load_tables("crest", cfg).zones.slugs
    for valid in (start, start + timedelta(hours=2)):
        points.append_row(tmp_path, "crest", slugs, row(valid, n=len(slugs)))
    monkeypatch.setattr(points, "fetch_rows", nothing_published)
    assert cli.main(["run", "--data", str(tmp_path)]) == 1
    assert "crest" in capsys.readouterr().err
    found = statuses(tmp_path)
    assert "no row for" in found.pop("crest")["error"]
    assert len(found) == 6 and all(s["error"] is None for s in found.values())


def test_each_hour_is_downloaded_once_for_all_areas(tmp_path, monkeypatch):
    start = config.season_start(config.load_config())
    asked = []

    def fake_fetch_rows(valid, cells_by_area, north_by_area, http, cfg, newest_cycle=None):
        asked.append(valid)
        if valid > start + timedelta(hours=2):
            return None
        return {area: row(valid, n=len(cells)) for area, cells in cells_by_area.items()}

    monkeypatch.setattr(points, "fetch_rows", fake_fetch_rows)
    assert cli.main(["run", "--data", str(tmp_path), "--max-hours", "2"]) == 0
    assert len(asked) == len(set(asked))
    assert {start + timedelta(hours=h) for h in range(3)} <= set(asked)
    assert all(s["hours_added"] == 2 for s in statuses(tmp_path).values())


def test_run_writes_an_overview_of_every_configured_area(tmp_path, monkeypatch):
    cfg = config.load_config()
    start = config.season_start(cfg)

    def fake_fetch_rows(valid, cells_by_area, north_by_area, http, cfg, newest_cycle=None):
        if valid <= start + timedelta(hours=2):
            return {area: row(valid, n=len(cells)) for area, cells in cells_by_area.items()}

    monkeypatch.setattr(points, "fetch_rows", fake_fetch_rows)
    assert cli.main(["run", "--data", str(tmp_path), "--area", "crest", "--max-hours", "2"]) == 0
    with open(tmp_path / "overview.json", encoding="utf-8") as f:
        doc = json.load(f)
    assert list(doc["areas"]) == config.area_names(cfg)
    assert doc["notice"] == config.NOTICE and doc["levels"] == {"watch": 20, "elevated": 45, "strong": 75}
    crest = doc["areas"].pop("crest")
    assert crest["valid"] == "2026-11-01T02:00Z" and list(crest["peaks"]) == cli.load_tables("crest", cfg).zones.slugs
    assert all(entry == {"valid": None} for entry in doc["areas"].values())


def test_an_area_that_fails_keeps_its_place_in_the_overview(tmp_path, monkeypatch):
    cfg = config.load_config()
    start = config.season_start(cfg)

    def fake_fetch_rows(valid, cells_by_area, north_by_area, http, cfg, newest_cycle=None):
        if valid <= start + timedelta(hours=2):
            return {area: row(valid, n=len(cells)) for area, cells in cells_by_area.items()}

    monkeypatch.setattr(points, "fetch_rows", fake_fetch_rows)
    assert cli.main(["run", "--data", str(tmp_path), "--area", "crest", "--max-hours", "2"]) == 0
    slugs = cli.load_tables("crest", cfg).zones.slugs
    points.append_row(tmp_path, "crest", slugs, row(start + timedelta(hours=4), n=len(slugs)))
    assert cli.main(["run", "--data", str(tmp_path), "--area", "crest"]) == 1
    with open(tmp_path / "overview.json", encoding="utf-8") as f:
        assert json.load(f)["areas"]["crest"]["valid"] == "2026-11-01T02:00Z"


def test_an_area_with_a_bad_table_leaves_the_others_running(tmp_path, capsys, monkeypatch):
    load_tables = cli.load_tables

    def broken(area, cfg):
        if area == "jacinto":
            raise ValueError("hrrr_cells.json has no HRRR cell for ['san_jacinto'] in area 'jacinto'")
        return load_tables(area, cfg)

    monkeypatch.setattr(cli, "load_tables", broken)
    monkeypatch.setattr(points, "fetch_rows", nothing_published)
    assert cli.main(["run", "--data", str(tmp_path)]) == 1
    assert "jacinto: hrrr_cells.json has no HRRR cell" in capsys.readouterr().err
    assert len(statuses(tmp_path)) == 6 and "jacinto" not in statuses(tmp_path)
    with open(tmp_path / "overview.json", encoding="utf-8") as f:
        assert len(json.load(f)["areas"]) == 7


def three_hours(monkeypatch):
    start = config.season_start(config.load_config())

    def fake_fetch_rows(valid, cells_by_area, north_by_area, http, cfg, newest_cycle=None):
        if valid <= start + timedelta(hours=2):
            return {area: row(valid, n=len(cells)) for area, cells in cells_by_area.items()}

    monkeypatch.setattr(points, "fetch_rows", fake_fetch_rows)


def test_the_ensemble_runs_only_with_somewhere_to_keep_it(tmp_path, monkeypatch):
    three_hours(monkeypatch)
    data, cache = tmp_path / "data", tmp_path / "cache"
    assert cli.main(["run", "--data", str(tmp_path / "plain"), "--area", "crest", "--max-hours", "2"]) == 0
    assert not (tmp_path / "plain" / "ensemble").exists()
    assert cli.main(["run", "--data", str(data), "--area", "crest", "--max-hours", "2", "--cache", str(cache)]) == 0
    with open(data / "ensemble" / "crest" / "latest.json", encoding="utf-8") as f:
        assert json.load(f)["valid"] == "2026-11-01T02:00Z"
    assert (cache / "crest.npz").exists()


def test_a_failing_ensemble_is_named_and_leaves_the_run_published(tmp_path, capsys, monkeypatch):
    three_hours(monkeypatch)

    def broken(area, *args, **kwargs):
        raise OSError("no space left on device")

    monkeypatch.setattr(cli.ensemble, "run_area", broken)
    args = ["run", "--data", str(tmp_path), "--area", "crest", "--area", "bigbear", "--max-hours", "2", "--cache", str(tmp_path / "c")]
    assert cli.main(args) == 1
    err = capsys.readouterr().err
    assert "crest: ensemble: no space left on device" in err and "bigbear: ensemble:" in err
    found = statuses(tmp_path)
    assert all(s["error"] is None and s["last_valid"] == "2026-11-01T02:00Z" for s in found.values())
    assert (tmp_path / "out" / "crest" / "latest.json").exists()
    assert (tmp_path / "overview.json").exists()


def _observations(tmp_path, monkeypatch, body):
    from socal_snow import hrrr

    def get(self, url, start=None, end=None):
        if isinstance(body, Exception):
            raise body
        return json.dumps(body).encode()

    monkeypatch.setattr(hrrr.Http, "get", get)
    return cli.main(["observations", "--data", str(tmp_path / "data")])


def _field_report(**answers):
    base = {"id": "a1b2c3d4e5f60718", "seen_on": "2026-12-14", "time_of_day": "morning", "area": "mt_baldy",
            "route": {"slug": "baldy-bowl", "name": "Baldy Bowl", "lat": 34.283, "lon": -117.644}, "no_snow": True,
            "snow_line_ft": None, "surface": [], "aspects": [], "surface_ft": None, "instability": [], "wind": "",
            "blowing_snow": "", "traction": []}  # fmt: skip
    return {**base, **answers}


def _publish_hour(tmp_path):
    from socal_snow import store

    peak = {"has_terrain": [1] * 40, "surface": [0] * 40, "swe_mm": [0.0] * 40, "snow_mm": [0.0] * 40,
            **{k: [0] * 40 for k in ("storm", "wind", "wet", "persistent")}}  # fmt: skip
    store.write_hour(str(tmp_path / "data"), "baldy", {
        "area": "baldy", "valid": "2026-12-14T17:00Z", "aspects": ["N", "NE", "E", "SE", "S", "SW", "W", "NW"],
        "band_edges_m": [2000.0, 2300.0, 2600.0, 2900.0, 3200.0, 3510.0], "index_scale": 100,
        "surface_names": ["none", "powder", "wind-affected", "firm", "ice", "soft", "wet"], "peaks": {"baldy": peak},
    })  # fmt: skip


def test_observations_publishes_counts_and_writes_nothing_else(tmp_path, monkeypatch, capsys):
    _publish_hour(tmp_path)
    before = {p for p in tmp_path.rglob("*") if p.is_file()}
    assert _observations(tmp_path, monkeypatch, {"schema": 1, "notice": "n", "reports": [_field_report(surface_ft=8000)]}) == 0
    made = json.loads((tmp_path / "data" / "observations" / "summary.json").read_text())
    assert made["reports"] == 1 and made["paired"] == 1
    assert made["snow_line"]["no_snow"] == {"scored": 1, "model_agrees": 1, "no_elevation": 0}
    assert "1 report so far" in (tmp_path / "data" / "observations" / "report.md").read_text()
    written = {p for p in tmp_path.rglob("*") if p.is_file()} - before
    assert {p.name for p in written} == {"summary.json", "report.md"}
    for path in written:
        assert "a1b2c3d4e5f60718" not in path.read_text() and "2026-12-14" not in path.read_text()
    assert capsys.readouterr().out.strip() == "observations: 1 in the export, 1 paired"


def test_a_report_taken_down_is_out_of_the_counts_at_the_next_run(tmp_path, monkeypatch):
    _publish_hour(tmp_path)
    _observations(tmp_path, monkeypatch, {"schema": 1, "notice": "n", "reports": [_field_report()]})
    assert _observations(tmp_path, monkeypatch, {"schema": 1, "notice": "n", "reports": []}) == 0
    assert json.loads((tmp_path / "data" / "observations" / "summary.json").read_text())["reports"] == 0


def test_one_odd_report_does_not_stop_the_count(tmp_path, monkeypatch):
    _publish_hour(tmp_path)
    assert _observations(tmp_path, monkeypatch, {"schema": 1, "notice": "n", "reports": [{"id": 7}, _field_report()]}) == 0
    made = json.loads((tmp_path / "data" / "observations" / "summary.json").read_text())
    assert made["reports"] == 2 and made["paired"] == 1
    assert made["unpaired"] == {"report could not be read": 1}


def test_the_summary_is_left_alone_when_nothing_in_it_changed(tmp_path, monkeypatch):
    _publish_hour(tmp_path)
    export = {"schema": 1, "notice": "n", "reports": [_field_report()]}
    _observations(tmp_path, monkeypatch, export)
    path = tmp_path / "data" / "observations" / "summary.json"
    first = path.read_text()
    monkeypatch.setattr(cli, "_now", lambda: cli.datetime(2030, 1, 1, tzinfo=cli.timezone.utc))
    _observations(tmp_path, monkeypatch, export)
    assert path.read_text() == first


def test_an_export_that_cannot_be_fetched_fails_and_touches_nothing(tmp_path, monkeypatch, capsys):
    _publish_hour(tmp_path)
    _observations(tmp_path, monkeypatch, {"schema": 1, "notice": "n", "reports": [_field_report()]})
    path = tmp_path / "data" / "observations" / "summary.json"
    before = path.read_text()
    assert _observations(tmp_path, monkeypatch, OSError("community: HTTP 503, after 2 tries")) == 1
    assert "503" in capsys.readouterr().err
    assert path.read_text() == before


def test_an_export_that_is_not_json_fails_in_words(tmp_path, monkeypatch, capsys):
    from socal_snow import hrrr

    monkeypatch.setattr(hrrr.Http, "get", lambda self, url, start=None, end=None: b"<html>check</html>")
    assert cli.main(["observations", "--data", str(tmp_path / "data")]) == 1
    assert "not JSON" in capsys.readouterr().err
