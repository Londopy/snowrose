import json

import numpy as np

from socal_snow import cli, points
from socal_snow.avy import trainzones

RANGE = ["--from", "2017-01-20T00:00Z", "--to", "2017-01-20T05:00Z"]


def fake_cells(path):
    doc = {}
    n = 0
    for zone in trainzones.load_zones().values():
        doc[zone.slug] = {}
        for p in zone.points:
            n += 1
            doc[zone.slug][p.slug] = {"cell": 1000 + n, "lat": p.lat, "lon": p.lon, "ground_m": 2000.0 + n,
                                      "grid_north_deg": -10.0 - n}
    path.write_text(json.dumps(doc), encoding="utf-8")
    return doc


def test_avy_archive_covers_every_training_zone_with_its_own_cells(tmp_path, capsys, monkeypatch):
    cells_file = tmp_path / "cells.json"
    doc = fake_cells(cells_file)
    monkeypatch.setattr(cli, "AVY_CELLS", str(cells_file))
    seen = {}

    def fake_fetch_rows(valid, cells_by_area, north_by_area, http, cfg):
        seen.update(cells=cells_by_area, north=north_by_area)
        return None

    monkeypatch.setattr(points, "fetch_rows", fake_fetch_rows)
    assert cli.main(["avy-archive", "--data", str(tmp_path / "out")] + RANGE) == 0
    assert list(seen["cells"]) == list(trainzones.load_zones())
    for zone in trainzones.load_zones().values():
        np.testing.assert_array_equal(seen["cells"][zone.slug], [doc[zone.slug][p.slug]["cell"] for p in zone.points])
        np.testing.assert_array_equal(
            seen["north"][zone.slug], [doc[zone.slug][p.slug]["grid_north_deg"] for p in zone.points]
        )
    assert "0 added" in capsys.readouterr().out


def test_avy_archive_takes_one_zone_and_names_the_known_ones_for_a_wrong_one(tmp_path, capsys, monkeypatch):
    cells_file = tmp_path / "cells.json"
    fake_cells(cells_file)
    monkeypatch.setattr(cli, "AVY_CELLS", str(cells_file))
    seen = {}

    def fake_archive_range(data_dir, slugs_by_area, start, end, fetch_rows):
        seen.update(slugs=slugs_by_area)
        return {"added": 6, "filled": 0, "present": 0, "open_gap_h": 0}

    monkeypatch.setattr(cli.archive, "archive_range", fake_archive_range)
    assert cli.main(["avy-archive", "--data", str(tmp_path), "--zone", "shasta"] + RANGE) == 0
    assert seen["slugs"] == {"shasta": ["shasta", "gray-butte", "mt-eddy", "ash-creek-butte"]}
    assert cli.main(["avy-archive", "--data", str(tmp_path), "--zone", "baldy"] + RANGE) == 1
    assert "esac" in capsys.readouterr().err


def test_avy_archive_without_cells_says_which_command_finds_them(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(cli, "AVY_CELLS", str(tmp_path / "missing.json"))
    assert cli.main(["avy-archive", "--data", str(tmp_path)] + RANGE) == 1
    assert "avy-cells" in capsys.readouterr().err


def test_avy_archive_refuses_a_backwards_range(tmp_path, capsys):
    args = ["avy-archive", "--data", str(tmp_path), "--from", "2017-01-21T00:00Z", "--to", "2017-01-20T05:00Z"]
    assert cli.main(args) == 1
    assert "after --to" in capsys.readouterr().err


def test_avy_cells_writes_a_cell_for_every_point_of_every_zone(tmp_path, capsys, monkeypatch):
    cells_file = tmp_path / "cells.json"
    monkeypatch.setattr(cli, "AVY_CELLS", str(cells_file))

    def fake_locate(peaks, cycle, http, cfg):
        return {p[0]: {"cell": i, "lat": p[3], "lon": p[4], "ground_m": 2500.0, "grid_north_deg": -9.0}
                for i, p in enumerate(peaks)}

    monkeypatch.setattr(points, "locate_cells", fake_locate)
    assert cli.main(["avy-cells"]) == 0
    doc = json.loads(cells_file.read_text(encoding="utf-8"))
    for zone in trainzones.load_zones().values():
        assert list(doc[zone.slug]) == sorted(p.slug for p in zone.points)
    assert "castle-peak: cell" in capsys.readouterr().out
