from datetime import datetime, timezone

import numpy as np

from socal_snow.hindcast import snowcover
from socal_snow.hindcast.scenes import Scene
from socal_snow.hindcast.zonecells import ZoneCells
from tests.tiffs import Served, make_tiff

SETTINGS = snowcover.load_settings()
URL = "https://example.test/scene/SCL.tif"
ORIGIN = (400000.0, 3800000.0)
SNOW, GROUND, CLOUD = 11, 5, 9


def scene(shape=(60, 60)):
    return Scene("S2A_11SMT_20230212_0_L2A", datetime(2023, 2, 12, 18, 44, tzinfo=timezone.utc), "11SMT", ORIGIN,
                 20.0, shape, URL)  # fmt: skip


def cells_at(pixels, peak=0, band=2, sector=4):
    """Cells at the centres of (row, col) pixels of the scene."""
    rows, cols = np.array(pixels).T
    n = len(pixels)
    return ZoneCells(np.full(n, peak), np.full(n, band), np.full(n, sector),
                     ORIGIN[0] + (cols + 0.5) * 20.0, ORIGIN[1] - (rows + 0.5) * 20.0)  # fmt: skip


def observe(classes, cells, n_peaks=1):
    http = Served({URL: make_tiff(classes, 16)})
    return snowcover.observe(scene(classes.shape), cells, n_peaks, http, SETTINGS, {}), http


def test_snow_and_clear_cells_are_counted_per_zone():
    classes = np.full((60, 60), GROUND, np.uint8)
    classes[20:23, 30:32] = SNOW
    obs, _ = observe(classes, cells_at([(r, c) for r in range(20, 25) for c in range(30, 32)]))
    assert obs.valid.shape == obs.snow.shape == (1, 5, 8)
    assert obs.valid[0, 2, 4] == 10 and obs.snow[0, 2, 4] == 6
    assert obs.valid.sum() == 10 and obs.snow.sum() == 6
    assert obs.scene_id == "S2A_11SMT_20230212_0_L2A" and obs.tile == "11SMT"


def test_cloud_shadow_and_nodata_are_not_valid():
    classes = np.full((60, 60), GROUND, np.uint8)
    for i, value in enumerate((0, 1, 2, 3, 7, 8, 9, 10)):
        classes[10, i] = value
    obs, _ = observe(classes, cells_at([(10, i) for i in range(8)] + [(11, 0)]))
    assert obs.valid.sum() == 1 and obs.snow.sum() == 0


def test_water_and_vegetation_are_clear_ground():
    classes = np.full((60, 60), CLOUD, np.uint8)
    classes[5, 5], classes[5, 6], classes[5, 7] = 4, 5, 6
    obs, _ = observe(classes, cells_at([(5, 5), (5, 6), (5, 7), (5, 8)]))
    assert obs.valid.sum() == 3 and obs.snow.sum() == 0


def test_cells_off_the_tile_are_not_valid():
    classes = np.full((60, 60), SNOW, np.uint8)
    obs, _ = observe(classes, cells_at([(59, 59), (60, 59), (59, 60), (-1, 0)]))
    assert obs.valid.sum() == 1 and obs.snow.sum() == 1


def test_a_scene_that_misses_the_area_reads_nothing():
    classes = np.full((60, 60), SNOW, np.uint8)
    obs, http = observe(classes, cells_at([(200, 200), (201, 200)]))
    assert obs.valid.sum() == 0 and http.requests == []


def test_zones_and_peaks_are_kept_apart():
    classes = np.full((60, 60), GROUND, np.uint8)
    classes[30, 30] = SNOW
    a, b = cells_at([(30, 30)], peak=0, band=1, sector=0), cells_at([(30, 30), (31, 30)], peak=1, band=3, sector=7)
    both = ZoneCells(
        *(np.concatenate([getattr(a, f), getattr(b, f)]) for f in ("peak", "band", "sector", "easting", "northing"))
    )
    obs, _ = observe(classes, both, n_peaks=2)
    assert (obs.valid[0, 1, 0], obs.snow[0, 1, 0]) == (1, 1) and (obs.valid[1, 3, 7], obs.snow[1, 3, 7]) == (2, 1)


def test_only_the_tiles_under_the_cells_are_read():
    classes = np.full((60, 60), GROUND, np.uint8)
    _, http = observe(classes, cells_at([(20, 20), (21, 21)]))
    assert len(http.requests) == 2  # the header and the one 16-pixel tile holding both cells


def test_the_header_is_read_once_per_scene():
    classes = np.full((60, 60), GROUND, np.uint8)
    http, layouts = Served({URL: make_tiff(classes, 16)}), {}
    for _ in range(2):
        snowcover.observe(scene(), cells_at([(20, 20)]), 1, http, SETTINGS, layouts)
    assert [r for r in http.requests if r[1] == 0] == [(URL, 0, 16383)]


def test_a_missing_file_gives_an_empty_observation():
    obs = snowcover.observe(scene(), cells_at([(20, 20)]), 1, Served({}), SETTINGS, {})
    assert obs.valid.sum() == 0 and obs.snow.sum() == 0 and obs.missing
