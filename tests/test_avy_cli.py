import json

import numpy as np

from socal_snow import cli, config, points
from socal_snow.avy import trainzones, treeline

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


def _found(peaks):
    return {p[0]: {"cell": i, "lat": p[3], "lon": p[4], "ground_m": 2500.0, "grid_north_deg": -9.0}
            for i, p in enumerate(peaks)}


def test_avy_cells_steps_back_a_cycle_at_a_time_until_one_is_published(tmp_path, monkeypatch):
    monkeypatch.setattr(cli, "AVY_CELLS", str(tmp_path / "cells.json"))
    asked = []

    def fake_locate(peaks, cycle, http, cfg):
        asked.append(cycle)
        if len(set(asked)) < 3:
            raise cli.hrrr.NotPublished("not yet")
        return _found(peaks)

    monkeypatch.setattr(points, "locate_cells", fake_locate)
    assert cli.main(["avy-cells"]) == 0
    cycles = sorted(set(asked), reverse=True)
    assert len(cycles) == 3
    assert cycles[0] - cycles[1] == cycles[1] - cycles[2] == cli.timedelta(hours=1)


def test_avy_cells_gives_up_after_six_cycles_and_saves_nothing(tmp_path, capsys, monkeypatch):
    cells_file = tmp_path / "cells.json"
    monkeypatch.setattr(cli, "AVY_CELLS", str(cells_file))
    asked = []

    def never(peaks, cycle, http, cfg):
        asked.append(cycle)
        raise cli.hrrr.NotPublished("not yet")

    monkeypatch.setattr(points, "locate_cells", never)
    assert cli.main(["avy-cells"]) == 1
    assert len(asked) == 6
    assert not cells_file.exists()
    assert "published" in capsys.readouterr().err


def test_avy_cells_leaves_the_file_alone_when_one_zone_cannot_be_located(tmp_path, monkeypatch):
    cells_file = tmp_path / "cells.json"
    cells_file.write_text('{"old": {}}', encoding="utf-8")
    monkeypatch.setattr(cli, "AVY_CELLS", str(cells_file))

    def fails_on_shasta(peaks, cycle, http, cfg):
        if peaks[0][2] == "shasta":
            raise ValueError("no such cell")
        return _found(peaks)

    monkeypatch.setattr(points, "locate_cells", fails_on_shasta)
    assert cli.main(["avy-cells"]) == 1
    assert cells_file.read_text(encoding="utf-8") == '{"old": {}}'


def test_cells_saves_only_the_area_asked_for(tmp_path, monkeypatch):
    cells_file = tmp_path / "cells.json"
    cells_file.write_text('{"baldy": {"kept": 1}}', encoding="utf-8")
    monkeypatch.setattr(cli, "CELLS", str(cells_file))
    monkeypatch.setattr(points, "locate_cells", lambda peaks, cycle, http, cfg: _found(peaks))
    assert cli.main(["cells", "--area", "jacinto"]) == 0
    doc = json.loads(cells_file.read_text(encoding="utf-8"))
    assert doc["baldy"] == {"kept": 1}
    assert len(doc["jacinto"]) == 3


def test_avy_treeline_writes_heights_for_every_training_zone_and_area(tmp_path, capsys, monkeypatch):
    from socal_snow import config
    from socal_snow.avy import treeline

    out = tmp_path / "treeline.json"
    monkeypatch.setattr(cli, "AVY_TREELINE", str(out))
    asked = []

    def fake_cells(pts, cache_dir, http, cfg):
        asked.append(len(pts))
        elev = np.repeat(np.arange(1550.0, 2150.0, 100.0), 1000)
        cover = np.repeat(np.array([10, 10, 10, 10, 60, 60], np.uint8), 1000)
        return elev, cover

    monkeypatch.setattr(treeline, "zone_cells", fake_cells)
    assert cli.main(["avy-treeline", "--cache", str(tmp_path)]) == 0
    doc = json.loads(out.read_text(encoding="utf-8"))
    names = list(trainzones.load_zones()) + config.area_names(config.load_config())
    assert list(doc) == sorted(names)
    assert asked[:3] == [8, 6, 4]
    assert doc["shasta"]["treeline_m"] == 1900.0
    assert doc["shasta"]["top_m"] == 2050.0
    assert doc["shasta"]["bands_m"] == {"below": 1500.0, "near": 1900.0, "above": 2025.0}
    assert doc["baldy"]["profile"]["tree_share"] == [1.0, 1.0, 1.0, 1.0, 0.0, 0.0]
    assert "shasta: treeline 1900 m" in capsys.readouterr().out


def tree_cells(shares, cells=999):
    elev, cover = [], []
    for k, share in enumerate(shares):
        trees = round(share * cells)
        elev += [1550.0 + 100 * k] * cells
        cover += [10] * trees + [60] * (cells - trees)
    return np.array(elev), np.array(cover, np.uint8)


def run_treeline(tmp_path, monkeypatch, fake):
    out = tmp_path / "treeline.json"
    monkeypatch.setattr(cli, "AVY_TREELINE", str(out))
    monkeypatch.setattr(treeline, "zone_cells", fake)
    assert cli.main(["avy-treeline", "--cache", str(tmp_path / "tiles")]) == 0
    return json.loads(out.read_text(encoding="utf-8"))


def test_each_group_is_asked_with_its_own_points_cache_folder_and_client(tmp_path, monkeypatch):
    calls = []

    def fake(pts, cache_dir, http, cfg):
        calls.append((list(pts), cache_dir, http))
        return tree_cells([0.9, 0.6, 0.2, 0.0])

    run_treeline(tmp_path, monkeypatch, fake)
    pts, cache_dir, http = calls[0]
    assert pts[0] == (39.5948, -120.6451)                        # sac-central's Sierra Buttes, latitude first
    assert cache_dir == str(tmp_path / "tiles")
    assert (http.timeout_s, http.retries) == (30, 3)
    assert config.area_names(config.load_config())[0] == "baldy" and calls[3][0][:2] == [(34.2889, -117.6464), (34.2871, -117.6343)]


def test_heights_and_shares_are_rounded_in_the_file(tmp_path, monkeypatch):
    # 899, 609, 200 and 0 trees in 999 cells: shares 0.8999, 0.6096, 0.2002, 0
    doc = run_treeline(tmp_path, monkeypatch, lambda *a: tree_cells([0.9, 0.61, 0.2, 0.0]))
    d = doc["baldy"]
    assert d["treeline_m"] == 1689 and isinstance(d["treeline_m"], int)
    assert d["bands_m"] == {"below": 1289, "near": 1689, "above": 1819}
    assert d["profile"]["centres_m"] == [1550.0, 1650.0, 1750.0, 1850.0]
    assert d["profile"]["tree_share"] == [0.9, 0.61, 0.2, 0.0]


def test_forest_to_the_top_is_said_and_stored_without_a_treeline(tmp_path, monkeypatch, capsys):
    doc = run_treeline(tmp_path, monkeypatch, lambda *a: tree_cells([0.9, 0.9, 0.8]))
    assert doc["baldy"]["treeline_m"] is None
    assert doc["baldy"]["bands_m"] == {"below": 1350, "near": None, "above": None}
    assert "baldy: forest to the top, terrain to 1750 m" in capsys.readouterr().out


def test_norways_treelines_have_a_file_of_their_own_and_look_at_more_ground(tmp_path, monkeypatch):
    ours, norways = tmp_path / "ours.json", tmp_path / "norway.json"
    monkeypatch.setattr(cli, "AVY_TREELINE", str(ours))
    monkeypatch.setattr(cli, "AVY_NORWAY_TREELINE", str(norways))
    widths = []

    def fake(pts, cache_dir, http, cfg):
        widths.append((len(pts), cfg.treeline.half_width_m))
        return tree_cells([0.9, 0.6, 0.2, 0.0])

    monkeypatch.setattr(treeline, "zone_cells", fake)
    assert cli.main(["avy-treeline", "--set", "norway"]) == 0
    assert not ours.exists() and "jotunheimen" in json.loads(norways.read_text(encoding="utf-8"))
    assert widths[0] == (6, config.load_config().norway.half_width_m)
