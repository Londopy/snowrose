import json
from datetime import datetime, timedelta, timezone

import numpy as np
import pytest
from socal_snowpack.params import load_params

from socal_snow import cli, config, points
from socal_snow.avy import daytable, trainzones
from tests.rows import row

CFG = config.load_config()
PARAMS = load_params()
HOUR = timedelta(hours=1)
# 08:00Z is local midnight at UTC-8
MIDNIGHT = datetime(2019, 2, 14, 8, tzinfo=timezone.utc)
# weather days start at 07:00 local, when the rating is issued
ISSUE = MIDNIGHT + 7 * HOUR
ENTRY = {"bands_m": {"below": 1500, "near": 2350, "above": 3000}}


def archive(data, zone, slugs, hours, start=ISSUE, **kw):
    for h in range(hours):
        points.append_row(data, zone, slugs, row(start + h * HOUR, n=len(slugs), **kw))


def cells(text):
    head, *lines = text.splitlines()
    return [dict(zip(head.split(","), line.split(","))) for line in lines]


def test_bands_a_zone_does_not_reach_are_left_out():
    assert daytable.bands(ENTRY) == [("below", 1500.0), ("near", 2350.0), ("above", 3000.0)]
    assert daytable.bands({"bands_m": {"below": 2600, "near": None, "above": None}}) == [("below", 2600.0)]


def test_table_has_a_line_for_each_day_and_band(tmp_path):
    # 26 rows make 25 hours: all of the 14th and one hour of the 15th
    archive(tmp_path, "shasta", ["a"], 26, t2m_c=1.0, precip_mm=1.0)
    got = cells(daytable.table(tmp_path, "shasta", np.array([2000.0]), ENTRY, CFG, PARAMS))
    assert [(r["date"], r["band"], r["height_m"], r["hours"]) for r in got] == [
        ("2019-02-14", "below", "1500", "24"), ("2019-02-14", "near", "2350", "24"), ("2019-02-14", "above", "3000", "24"),
        ("2019-02-15", "below", "1500", "1"), ("2019-02-15", "near", "2350", "1"), ("2019-02-15", "above", "3000", "1"),
    ]
    below, near, above = got[:3]
    assert (below["rain_mm"], below["snow_mm"]) == ("24.00", "0.00")
    assert (near["rain_mm"], near["snow_mm"]) == ("12.00", "12.00")
    assert (above["rain_mm"], above["snow_mm"]) == ("0.00", "24.00")
    assert float(above["t_mean_c"]) == pytest.approx(1.0 - 6.5, abs=0.05)
    assert above["thaw_h"] == "0" and below["thaw_h"] == "24"


def test_table_reads_the_whole_archive_across_a_summer(tmp_path):
    archive(tmp_path, "shasta", ["a"], 3)
    for h in range(3):
        points.append_row(tmp_path, "shasta", ["a"], row(ISSUE + timedelta(days=300) + h * HOUR))
    got = cells(daytable.table(tmp_path, "shasta", np.array([2000.0]), {"bands_m": {"below": 1500, "near": None, "above": None}}, CFG, PARAMS))
    assert [(r["date"], r["hours"]) for r in got] == [("2019-02-14", "2"), ("2019-12-11", "2")]


def test_a_zone_with_nothing_archived_is_an_error(tmp_path):
    with pytest.raises(ValueError, match="shasta"):
        daytable.table(tmp_path, "shasta", np.array([2000.0]), ENTRY, CFG, PARAMS)


def test_table_columns_are_the_ones_the_model_will_read(tmp_path):
    archive(tmp_path, "shasta", ["a"], 3)
    head = daytable.table(tmp_path, "shasta", np.array([2000.0]), ENTRY, CFG, PARAMS).splitlines()[0]
    assert head == (
        "date,band,height_m,hours,filled_h,snow_mm,rain_mm,t_min_c,t_max_c,t_mean_c,thaw_h,"
        "wind_mean_ms,wind_max_ms,wind_u_ms,wind_v_ms,cloud,sw_wm2"
    )


def test_avy_days_without_a_zone_writes_each_zone_from_its_own_cells_and_heights(tmp_path, monkeypatch, capsys):
    zones = trainzones.load_zones()
    fake_cells, fake_heights = {}, {}
    for i, zone in enumerate(zones.values()):
        base = 1000.0 * (i + 1)
        fake_cells[zone.slug] = {
            p.slug: {"cell": 1_000_000 + k, "lat": p.lat, "lon": p.lon, "ground_m": base + 10 * k, "grid_north_deg": -11.0}
            for k, p in enumerate(zone.points)
        }
        fake_heights[zone.slug] = {"bands_m": {"below": base + 100, "near": None, "above": None}}
    (tmp_path / "cells.json").write_text(json.dumps(fake_cells), encoding="utf-8")
    (tmp_path / "treeline.json").write_text(json.dumps(fake_heights), encoding="utf-8")
    monkeypatch.setattr(cli, "AVY_CELLS", str(tmp_path / "cells.json"))
    monkeypatch.setattr(cli, "AVY_TREELINE", str(tmp_path / "treeline.json"))
    for zone in zones.values():
        archive(tmp_path / "data", zone.slug, [p.slug for p in zone.points], 5, t2m_c=1.0)

    assert cli.main(["avy-days", "--data", str(tmp_path / "data"), "--out", str(tmp_path / "out")]) == 0
    assert "shasta: 1 days, 1 of them short of 24 hours" in capsys.readouterr().out

    # the band stands 100 m above the zone's mean ground less 10 m per half the points, and the lapse is 6.5 C/km
    for i, zone in enumerate(zones.values()):
        got = cells((tmp_path / "out" / f"{zone.slug}.csv").read_text(encoding="utf-8"))
        n = len(zone.points)
        assert [(r["band"], r["height_m"]) for r in got] == [("below", str(1100 + 1000 * i))]
        mean_ground = 1000.0 * (i + 1) + 10 * (n - 1) / 2
        assert float(got[0]["t_mean_c"]) == pytest.approx(1.0 + 0.0065 * (mean_ground - (1100 + 1000 * i)), abs=0.02)


def test_avy_days_names_an_unknown_zone(tmp_path, capsys):
    assert cli.main(["avy-days", "--data", str(tmp_path), "--out", str(tmp_path), "--zone", "tahoe"]) != 0
    assert "tahoe" in capsys.readouterr().err


def test_avy_days_says_when_a_zone_has_no_treeline_heights(tmp_path, monkeypatch, capsys):
    (tmp_path / "treeline.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(cli, "AVY_TREELINE", str(tmp_path / "treeline.json"))
    assert cli.main(["avy-days", "--data", str(tmp_path), "--out", str(tmp_path), "--zone", "shasta"]) != 0
    assert "avy-treeline" in capsys.readouterr().err


def test_other_files_in_a_zone_folder_are_not_days(tmp_path):
    archive(tmp_path, "shasta", ["a"], 3)
    (tmp_path / "points" / "shasta" / "notes.json").write_text("{}", encoding="utf-8")
    assert len(cells(daytable.table(tmp_path, "shasta", np.array([2000.0]), ENTRY, CFG, PARAMS))) == 3


def test_a_value_that_rounds_to_zero_has_no_minus_sign(tmp_path):
    archive(tmp_path, "shasta", ["a"], 3, u700_ms=-0.001)
    got = cells(daytable.table(tmp_path, "shasta", np.array([2000.0]), ENTRY, CFG, PARAMS))
    assert got[0]["wind_u_ms"] == "0.00"


def test_table_days_run_from_the_issue_hour(tmp_path):
    assert CFG.avy.day_start_h == 7
    # 32 rows from local midnight make 31 hours: 7 before 07:00 on the 14th, then 24
    archive(tmp_path, "shasta", ["a"], 32, start=MIDNIGHT, precip_mm=1.0)
    got = cells(daytable.table(tmp_path, "shasta", np.array([2000.0]), {"bands_m": {"below": 1500, "near": None, "above": None}}, CFG, PARAMS))
    assert [(r["date"], r["hours"]) for r in got] == [("2019-02-13", "7"), ("2019-02-14", "24")]


def test_avy_days_writes_the_socal_areas_from_their_own_cells(tmp_path, monkeypatch, capsys):
    cfg = config.load_config()
    fake_cells, fake_heights = {}, {}
    for i, area in enumerate(config.area_names(cfg)):
        slugs = [p[0] for p in config.area_peaks(cfg, area)]
        ground = 1000.0 + 100 * i
        fake_cells[area] = {s: {"cell": 1, "lat": 34.0, "lon": -117.0, "ground_m": ground, "grid_north_deg": 0.0} for s in slugs}
        fake_heights[area] = {"bands_m": {"below": ground + 200, "near": None, "above": None}}
        archive(tmp_path / "data", area, slugs, 25, t2m_c=0.0)
    (tmp_path / "cells.json").write_text(json.dumps(fake_cells), encoding="utf-8")
    (tmp_path / "treeline.json").write_text(json.dumps(fake_heights), encoding="utf-8")
    monkeypatch.setattr(cli, "CELLS", str(tmp_path / "cells.json"))
    monkeypatch.setattr(cli, "AVY_TREELINE", str(tmp_path / "treeline.json"))
    assert cli.main(["avy-days", "--set", "socal", "--data", str(tmp_path / "data"), "--out", str(tmp_path / "out")]) == 0
    for i, area in enumerate(config.area_names(cfg)):
        (got,) = cells((tmp_path / "out" / f"{area}.csv").read_text(encoding="utf-8"))
        assert (got["date"], got["hours"], got["height_m"]) == ("2019-02-14", "24", str(1200 + 100 * i))
        assert float(got["t_mean_c"]) == pytest.approx(-0.0065 * 200, abs=0.01)


def test_avy_days_takes_only_names_from_the_chosen_set(tmp_path, capsys):
    argv = ["avy-days", "--data", str(tmp_path), "--out", str(tmp_path)]
    assert cli.main([*argv, "--set", "socal", "--zone", "shasta"]) != 0
    assert "shasta" in capsys.readouterr().err
    assert cli.main([*argv, "--zone", "baldy"]) != 0
    assert "baldy" in capsys.readouterr().err


def test_avy_days_can_move_every_band(tmp_path, monkeypatch):
    slugs = [p.slug for p in trainzones.load_zones()["shasta"].points]
    archive(tmp_path / "data", "shasta", slugs, 25, t2m_c=0.0)
    (tmp_path / "treeline.json").write_text(json.dumps({"shasta": {"bands_m": {"below": 2000, "near": 2400, "above": None}}}), encoding="utf-8")
    monkeypatch.setattr(cli, "AVY_TREELINE", str(tmp_path / "treeline.json"))
    temps = {}
    for shift in ("0", "-150"):
        out = tmp_path / f"out{shift}"
        assert cli.main(["avy-days", "--zone", "shasta", "--data", str(tmp_path / "data"), "--out", str(out), "--shift-m", shift]) == 0
        got = cells((out / "shasta.csv").read_text(encoding="utf-8"))
        assert [float(r["height_m"]) for r in got] == [2000 + float(shift), 2400 + float(shift)]
        temps[shift] = float(got[0]["t_mean_c"])
    assert temps["-150"] - temps["0"] == pytest.approx(0.0065 * 150, abs=0.02)
