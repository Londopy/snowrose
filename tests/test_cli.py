from socal_snow import cli, run


def test_unknown_area_fails_and_names_the_known_ones(tmp_path, capsys):
    assert cli.main(["run", "--area", "tahoe", "--data", str(tmp_path)]) == 1
    assert "baldy" in capsys.readouterr().err


def test_run_prints_where_it_got_to(tmp_path, capsys, monkeypatch):
    seen = {}

    def fake_run_area(area, data_dir, now, cfg, zones, ground_m, fetch_row, stamp, max_hours):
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

    def fake_run_area(*args):
        seen.append(args[-1])
        return {"area": "baldy", "last_valid": None, "lag_h": None, "hours_added": 0, "stale": False}
    monkeypatch.setattr(run, "run_area", fake_run_area)
    assert cli.main(["run", "--area", "baldy", "--data", str(tmp_path)]) == 0
    assert seen == [72]


def test_a_stalled_run_exits_nonzero(tmp_path, capsys, monkeypatch):
    def fake_run_area(*args):
        return {"area": "baldy", "last_valid": "2026-12-01T05:00Z", "lag_h": 30.0, "hours_added": 0, "stale": True}

    monkeypatch.setattr(run, "run_area", fake_run_area)
    assert cli.main(["run", "--area", "baldy", "--data", str(tmp_path)]) == 1
    assert "30.0 h" in capsys.readouterr().err


def test_a_backfill_that_is_still_far_behind_exits_zero(tmp_path, monkeypatch):
    def fake_run_area(*args):
        return {"area": "baldy", "last_valid": "2026-11-04T00:00Z", "lag_h": 600.0, "hours_added": 72, "stale": True}

    monkeypatch.setattr(run, "run_area", fake_run_area)
    assert cli.main(["run", "--area", "baldy", "--data", str(tmp_path)]) == 0
