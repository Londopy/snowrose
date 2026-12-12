import dataclasses
import functools
import json
import math
import os

import numpy as np
import pytest
from socal_snowpack import terrain

from socal_snow import config, terrainmap
from socal_snow.zones import build_zones

REAL = config.load_config()
# a window just past the picture's edge, so the horizons are quick to work out
CFG = dataclasses.replace(REAL, zones=dataclasses.replace(REAL.zones, half_width_m=2200.0))
ZOOM = CFG.zones.zoom
LAT, LON = 34.0, -117.0
RES = 156543.03392 * math.cos(math.radians(LAT)) / 2**ZOOM
PEAK = ("cone", "Cone", "Test area", LAT, LON, 10171)
SUMMIT = (6_500_000, 2_800_000)  # a made-up place on the world's pixel grid
TOP_M = 3100.0


def cone(angle):
    def build(lat, lon, cache_dir, zoom, half_width_m):
        half = int(half_width_m / RES)
        rr, cc = np.indices((2 * half + 1, 2 * half + 1))
        dem = TOP_M - np.hypot(rr - half, cc - half) * RES * math.tan(math.radians(angle))
        slope, aspect = terrain.slope_aspect(dem, RES)
        return dem, slope, aspect, RES, (half, half)

    return build


def here(lat, lon, cache_dir, zoom):
    return (*SUMMIT, TOP_M)


@pytest.fixture(scope="module")
def table():
    return build_zones([PEAK], "unused", CFG, build=cone(38.0))


@pytest.fixture(scope="module")
def made():
    return terrainmap.raster(PEAK, "unused", CFG, build=cone(38.0), locate=here)


def test_the_picture_is_a_square_two_kilometres_each_way_from_the_summit(made):
    pixels, _ = made
    half = round(terrainmap.REACH_M / RES)
    assert pixels.shape == (2 * half + 1, 2 * half + 1, 3) and pixels.dtype == np.uint8
    assert not pixels[..., 2].any()


def test_the_east_side_is_in_an_east_zone(made):
    pixels, _ = made
    half = pixels.shape[0] // 2
    zone = int(pixels[half, half + 60, 1]) - 1
    assert zone % 8 == 2
    # 60 pixels out on a 38-degree cone is about 370 m down from 3,100 m: the 2,600 to 2,900 m band
    assert zone // 8 == 2
    assert (int(pixels[half - 60, half, 1]) - 1) % 8 == 0  # north of the summit faces north


def test_a_pixel_holds_its_slope_in_degrees(made):
    pixels, _ = made
    half = pixels.shape[0] // 2
    assert abs(int(pixels[half, half + 60, 0]) - 38) <= 2
    assert abs(int(pixels[half + 40, half - 40, 0]) - 38) <= 2


def test_ground_the_model_does_not_judge_has_no_zone(made):
    pixels, _ = made
    half = pixels.shape[0] // 2
    # past 750 m below the summit, and past 1,500 m out
    assert pixels[half, -1, 1] == 0 and pixels[0, 0, 1] == 0
    flat, _ = terrainmap.raster(PEAK, "unused", CFG, build=cone(20.0), locate=here)
    assert not flat[..., 1].any()


def test_the_zones_in_the_picture_are_the_zone_tables_cells(made, table):
    pixels, _ = made
    counts = np.bincount(pixels[..., 1].ravel(), minlength=41)[1:]
    assert np.array_equal(counts.reshape(5, 8), table.cells[0])
    assert counts.sum() > 0


def _metres(a, b):
    north = (a[1] - b[1]) * 111_320.0
    east = (a[0] - b[0]) * 111_320.0 * math.cos(math.radians(LAT))
    return math.hypot(north, east)


def test_the_corners_put_the_summit_pixel_on_the_summit(made):
    pixels, corners = made
    top_left, top_right, bottom_right, bottom_left = corners
    assert top_left[0] < top_right[0] and top_left[1] > bottom_left[1]
    assert top_left[0] == bottom_left[0] and top_left[1] == top_right[1]
    lat, lon = terrainmap.lat_lon(np.array(SUMMIT[0]), np.array(SUMMIT[1]), ZOOM)
    # over 4 km the middle of the corners is the middle pixel's centre to well within a pixel
    middle = [(top_left[0] + bottom_right[0]) / 2, (top_left[1] + bottom_right[1]) / 2]
    assert _metres(middle, [float(lon), float(lat)]) < 8.0
    assert _metres(top_left, top_right) == pytest.approx(pixels.shape[1] * RES, rel=0.01)


def test_a_summit_cell_at_another_height_is_refused():
    def elsewhere(lat, lon, cache_dir, zoom):
        return (*SUMMIT, TOP_M - 40.0)

    with pytest.raises(ValueError, match="cone"):
        terrainmap.raster(PEAK, "unused", CFG, build=cone(38.0), locate=elsewhere)


def test_slope_facts_of_a_38_degree_cone():
    assert terrainmap.slope_facts(PEAK, "unused", CFG, build=cone(38.0)) == {"pct_30_45": 100, "pct_over_45": 0}
    assert terrainmap.slope_facts(PEAK, "unused", CFG, build=cone(50.0)) == {"pct_30_45": 0, "pct_over_45": 100}
    assert terrainmap.slope_facts(PEAK, "unused", CFG, build=cone(20.0)) == {"pct_30_45": 0, "pct_over_45": 0}


def on_cone(monkeypatch, angle):
    raster, facts = terrainmap.raster, terrainmap.slope_facts
    monkeypatch.setattr(terrainmap, "raster", functools.partial(raster, build=cone(angle), locate=here))
    monkeypatch.setattr(terrainmap, "slope_facts", functools.partial(facts, build=cone(angle)))


def test_the_command_writes_a_picture_and_facts_for_each_peak(tmp_path, monkeypatch, table, made):
    from PIL import Image

    from socal_snow import cli

    monkeypatch.setattr(cli.config, "area_names", lambda cfg: ["test"])
    monkeypatch.setattr(cli.config, "area_peaks", lambda cfg, area: [PEAK])
    monkeypatch.setattr(cli, "load_tables", lambda area, cfg: type("T", (), {"zones": table}))
    monkeypatch.setattr(cli.config, "load_config", lambda: CFG)
    on_cone(monkeypatch, 38.0)
    out, facts = tmp_path / "terrain", tmp_path / "terrain.json"
    assert cli.main(["terrain-map", "--cache", "unused", "--out", str(out), "--facts", str(facts)]) == 0
    doc = json.loads(facts.read_text())
    assert set(doc) == {"cone"} and doc["cone"]["pct_30_45"] == 100 and len(doc["cone"]["corners"]) == 4
    back = np.asarray(Image.open(out / "cone.png"))
    assert np.array_equal(back, made[0])


def test_the_command_refuses_pictures_that_do_not_match_the_zone_tables(tmp_path, monkeypatch, capsys, table):
    from socal_snow import cli

    monkeypatch.setattr(cli.config, "area_names", lambda cfg: ["test"])
    monkeypatch.setattr(cli.config, "area_peaks", lambda cfg, area: [PEAK])
    monkeypatch.setattr(cli, "load_tables", lambda area, cfg: type("T", (), {"zones": table}))
    monkeypatch.setattr(cli.config, "load_config", lambda: CFG)
    on_cone(monkeypatch, 34.0)
    assert cli.main(["terrain-map", "--cache", "unused", "--out", str(tmp_path / "t"), "--facts", str(tmp_path / "t.json")]) == 1
    assert "cone" in capsys.readouterr().err
    assert not (tmp_path / "t.json").exists()


def test_the_pictures_the_page_ships_hold_the_cells_of_the_packaged_zone_tables():
    from PIL import Image

    from socal_snow import cli

    cfg = config.load_config()
    shipped = os.path.join(os.path.dirname(__file__), "..", "site", "public", "terrain")
    seen = 0
    for area in config.area_names(cfg):
        table = cli.load_tables(area, cfg).zones
        for (slug, *_), cells in zip(config.area_peaks(cfg, area), table.cells):
            green = np.asarray(Image.open(os.path.join(shipped, f"{slug}.png")))[..., 1]
            assert np.array_equal(np.bincount(green.ravel(), minlength=cells.size + 1)[1:], cells.ravel()), slug
            seen += 1
    assert seen == 34
