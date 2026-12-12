from datetime import datetime, timedelta, timezone

import numpy as np
import pytest
from socal_snowpack.params import load_params

from socal_snow import cli, config, points
from socal_snow.avy import days
from tests.rows import row

CFG = config.load_config()
PARAMS = load_params()
HOUR = timedelta(hours=1)
# 08:00Z is local midnight at UTC-8
MIDNIGHT = datetime(2019, 2, 14, 8, tzinfo=timezone.utc)
ENTRY = {"bands_m": {"below": 1500, "near": 2350, "above": 3000}}


def archive(data, zone, slugs, hours, **kw):
    for h in range(hours):
        points.append_row(data, zone, slugs, row(MIDNIGHT + h * HOUR, n=len(slugs), **kw))


def cells(text):
    head, *lines = text.splitlines()
    return [dict(zip(head.split(","), line.split(","))) for line in lines]


def test_bands_a_zone_does_not_reach_are_left_out():
    assert days.bands(ENTRY) == [("below", 1500.0), ("near", 2350.0), ("above", 3000.0)]
    assert days.bands({"bands_m": {"below": 2600, "near": None, "above": None}}) == [("below", 2600.0)]


def test_table_has_a_line_for_each_day_and_band(tmp_path):
    # 26 rows make 25 hours: all of the 14th and one hour of the 15th
    archive(tmp_path, "shasta", ["a"], 26, t2m_c=1.0, precip_mm=1.0)
    got = cells(days.table(tmp_path, "shasta", np.array([2000.0]), ENTRY, CFG, PARAMS))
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
        points.append_row(tmp_path, "shasta", ["a"], row(MIDNIGHT + timedelta(days=300) + h * HOUR))
    got = cells(days.table(tmp_path, "shasta", np.array([2000.0]), {"bands_m": {"below": 1500, "near": None, "above": None}}, CFG, PARAMS))
    assert [(r["date"], r["hours"]) for r in got] == [("2019-02-14", "2"), ("2019-12-11", "2")]


def test_a_zone_with_nothing_archived_is_an_error(tmp_path):
    with pytest.raises(ValueError, match="shasta"):
        days.table(tmp_path, "shasta", np.array([2000.0]), ENTRY, CFG, PARAMS)


def test_avy_days_writes_a_file_per_zone_at_its_own_band_heights(tmp_path, capsys):
    from socal_snow.avy import trainzones

    slugs = [p.slug for p in trainzones.load_zones()["shasta"].points]
    archive(tmp_path / "data", "shasta", slugs, 26, precip_mm=1.0)
    assert cli.main(["avy-days", "--data", str(tmp_path / "data"), "--out", str(tmp_path / "out"), "--zone", "shasta"]) == 0
    got = cells((tmp_path / "out" / "shasta.csv").read_text(encoding="utf-8"))
    assert [(r["band"], r["height_m"]) for r in got[:3]] == [("below", "2009"), ("near", "2409"), ("above", "2809")]
    assert len(got) == 6
    assert "shasta: 2 days" in capsys.readouterr().out


def test_avy_days_names_an_unknown_zone(tmp_path, capsys):
    assert cli.main(["avy-days", "--data", str(tmp_path), "--out", str(tmp_path), "--zone", "tahoe"]) != 0
    assert "tahoe" in capsys.readouterr().err
