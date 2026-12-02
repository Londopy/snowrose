import json
from datetime import datetime, timezone

import numpy as np
import pytest

from socal_snow import config
from socal_snow.hindcast import snowcover
from socal_snow.hindcast.scenes import Scene
from socal_snow.hindcast.utm import to_utm
from socal_snow.hindcast.zonecells import ZoneCells
from tests.tiffs import Served, make_tiff

SETTINGS = snowcover.load_settings()
URL = "https://example.test/scene/SCL.tif"
ORIGIN = (400000.0, 3800000.0)
SNOW, GROUND, CLOUD = 11, 5, 9


GREEN_URL, SWIR_URL = "https://example.test/scene/B03.tif", "https://example.test/scene/B11.tif"


def scene(shape=(60, 60), offset=0):
    return Scene("S2A_11SMT_20230212_0_L2A", datetime(2023, 2, 12, 18, 44, tzinfo=timezone.utc), "11SMT", ORIGIN,
                 20.0, shape, URL, GREEN_URL, SWIR_URL, offset)  # fmt: skip


def bands(shape, snow_at=()):
    """Green at 10 m and short-wave infrared at 20 m: dull ground everywhere, snow where asked."""
    green, swir = np.full(shape, 1500, np.uint16), np.full(shape, 3000, np.uint16)
    for r, c in snow_at:
        green[r, c], swir[r, c] = 8000, 800
    return {GREEN_URL: make_tiff(np.repeat(np.repeat(green, 2, axis=0), 2, axis=1), 32), SWIR_URL: make_tiff(swir, 16)}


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


def test_the_index_is_counted_beside_the_classification():
    classes = np.full((60, 60), GROUND, np.uint8)
    classes[20:23, 30:32] = SNOW
    # the index sees snow on five of the six cells the classification does, and on one it calls ground
    by_index = [(20, 30), (20, 31), (21, 30), (21, 31), (22, 30), (24, 31)]
    http = Served({URL: make_tiff(classes, 16)} | bands(classes.shape, by_index))
    cells = cells_at([(r, c) for r in range(20, 25) for c in range(30, 32)])
    obs = snowcover.observe(scene(), cells, 1, http, SETTINGS, {})
    assert (obs.valid[0, 2, 4], obs.snow[0, 2, 4], obs.index[0, 2, 4]) == (10, 6, 6)
    assert obs.index.shape == (1, 5, 8) and obs.index.sum() == 6


def test_the_index_only_counts_cells_the_classification_could_judge():
    classes = np.full((60, 60), GROUND, np.uint8)
    classes[20, 30] = CLOUD
    http = Served({URL: make_tiff(classes, 16)} | bands(classes.shape, [(20, 30), (20, 31)]))
    obs = snowcover.observe(scene(), cells_at([(20, 30), (20, 31), (20, 32)]), 1, http, SETTINGS, {})
    assert (obs.valid.sum(), obs.snow.sum(), obs.index.sum()) == (2, 0, 1)


def test_a_cell_counts_in_the_pixel_that_holds_it():
    classes = np.full((60, 60), GROUND, np.uint8)
    classes[20, 30] = SNOW
    west, top = ORIGIN[0] + 30 * 20.0, ORIGIN[1] - 20 * 20.0
    # half a metre inside each corner of pixel (20, 30)
    east = np.array([west + 0.5, west + 19.5, west + 0.5, west + 19.5])
    north = np.array([top - 0.5, top - 0.5, top - 19.5, top - 19.5])
    cells = ZoneCells(np.zeros(4, int), np.full(4, 2), np.full(4, 4), east, north)
    obs = snowcover.observe(scene(), cells, 1, Served({URL: make_tiff(classes, 16)}), SETTINGS, {})
    assert (obs.valid.sum(), obs.snow.sum()) == (4, 4)


def test_green_is_the_mean_of_the_four_fine_pixels_under_a_cell():
    classes = np.full((60, 60), GROUND, np.uint8)
    green, swir = np.zeros((120, 120), np.uint16), np.full((60, 60), 100, np.uint16)
    green[40:42, 60:62] = 1100  # pixel (20, 30): all four bright enough, snow
    green[40, 64] = 2000  # pixel (20, 32): one of four bright, a mean of 500, not snow
    files = {URL: make_tiff(classes, 16), GREEN_URL: make_tiff(green, 32), SWIR_URL: make_tiff(swir, 16)}
    cells = cells_at([(20, 30), (20, 32), (19, 30), (21, 30), (20, 29), (20, 31)])
    obs = snowcover.observe(scene(), cells, 1, Served(files), SETTINGS, {})
    assert obs.valid.sum() == 6 and obs.index.sum() == 1


def test_the_bands_offset_is_taken_off():
    classes = np.full((60, 60), GROUND, np.uint8)
    green, swir = np.full((60, 60), 2000, np.uint16), np.full((60, 60), 1100, np.uint16)
    files = {URL: make_tiff(classes, 16), SWIR_URL: make_tiff(swir, 16),
             GREEN_URL: make_tiff(np.repeat(np.repeat(green, 2, axis=0), 2, axis=1), 32)}  # fmt: skip
    cells = cells_at([(20, 30)])
    assert snowcover.observe(scene(offset=-1000), cells, 1, Served(files), SETTINGS, {}).index.sum() == 1
    assert snowcover.observe(scene(offset=0), cells, 1, Served(files), SETTINGS, {}).index.sum() == 0


def shaded(shadow):
    """Bands of bright ground with shadow along the top, and one pixel that is snow only if the
    values carry the offset."""
    green, swir = np.full((60, 60), 3500, np.uint16), np.full((60, 60), 4000, np.uint16)
    green[:6], swir[:6] = shadow + 150, shadow
    green[20, 30], swir[20, 30] = 2000, 1100
    return {GREEN_URL: make_tiff(np.repeat(np.repeat(green, 2, axis=0), 2, axis=1), 32), SWIR_URL: make_tiff(swir, 16)}


def box(rows, cols):
    """The ground under a block of the scene's pixels: west, south, east, north."""
    return (ORIGIN[0] + cols[0] * 20.0, ORIGIN[1] - rows[1] * 20.0, ORIGIN[0] + cols[1] * 20.0, ORIGIN[1] - rows[0] * 20.0)


WHOLE = box((0, 60), (0, 60))


def told(files, boxes, cells=((0, 0), (20, 30), (59, 59))):
    classes = np.full((60, 60), GROUND, np.uint8)
    http = Served({URL: make_tiff(classes, 16)} | files)
    return snowcover.observe(scene(offset=None), cells_at(list(cells)), 1, http, SETTINGS, {}, boxes)


def test_the_offset_is_told_from_the_pixels_when_the_catalogue_cannot_say():
    on = told(shaded(1100), [WHOLE])
    assert (on.offset, on.index.sum(), on.no_index) == (-1000, 1, None)
    off = told(shaded(100), [WHOLE])
    assert (off.offset, off.index.sum(), off.no_index) == (0, 0, None)


def test_an_offset_that_cannot_be_told_leaves_the_index_unknown():
    for files, boxes in ((shaded(900), [WHOLE]), (shaded(1100), [])):
        obs = told(files, boxes)
        assert obs.index is None and obs.no_index == "offset" and obs.offset is None
        assert (obs.valid.sum(), obs.snow.sum()) == (3, 0)


def test_dark_ground_around_another_area_settles_the_offset():
    # the west half looks like values that carry the offset; shadow in the east half shows they do not
    green, swir = np.full((60, 60), 3500, np.uint16), np.full((60, 60), 4000, np.uint16)
    green[:6, :30], swir[:6, :30] = 1250, 1100
    green[:6, 30:], swir[:6, 30:] = 250, 100
    green[20, 10], swir[20, 10] = 2000, 1100
    files = {GREEN_URL: make_tiff(np.repeat(np.repeat(green, 2, axis=0), 2, axis=1), 32), SWIR_URL: make_tiff(swir, 16)}
    west, east = box((0, 60), (0, 30)), box((0, 60), (30, 60))
    alone = told(files, [west], cells=[(20, 10)])
    assert (alone.offset, alone.index.sum()) == (-1000, 1)
    both = told(files, [west, east], cells=[(20, 10)])
    assert (both.offset, both.index.sum()) == (0, 0)


def test_an_area_the_scene_does_not_reach_is_passed_over():
    off_the_scene, half_on = box((200, 260), (0, 60)), box((-30, 40), (-30, 40))
    assert told(shaded(1100), [off_the_scene, WHOLE]).offset == -1000
    # the part on the scene, its first 40 rows and columns, holds enough shadow to go on
    assert told(shaded(100), [off_the_scene, half_on]).offset == 0


def test_bands_are_not_read_for_a_scene_of_cloud():
    classes = np.full((60, 60), CLOUD, np.uint8)
    http = Served({URL: make_tiff(classes, 16)} | bands(classes.shape))
    obs = snowcover.observe(scene(), cells_at([(20, 30)]), 1, http, SETTINGS, {})
    assert obs.index.sum() == 0 and {r[0] for r in http.requests} == {URL}


def test_missing_bands_leave_the_index_unknown():
    classes = np.full((60, 60), SNOW, np.uint8)
    obs, _ = observe(classes, cells_at([(20, 30)]))
    assert obs.index is None and obs.no_index == "bands" and obs.snow.sum() == 1 and not obs.missing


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
    assert obs.valid.sum() == 0 and obs.index.sum() == 0 and http.requests == []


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
    # the header and the one 16-pixel tile holding both cells
    assert len([r for r in http.requests if r[0] == URL]) == 2


def test_the_header_is_read_once_per_scene():
    classes = np.full((60, 60), GROUND, np.uint8)
    http, layouts = Served({URL: make_tiff(classes, 16)}), {}
    for _ in range(2):
        snowcover.observe(scene(), cells_at([(20, 20)]), 1, http, SETTINGS, layouts)
    assert [r for r in http.requests if r[0] == URL and r[1] == 0] == [(URL, 0, 16383)]


def test_a_missing_file_gives_an_empty_observation():
    obs = snowcover.observe(scene(), cells_at([(20, 20)]), 1, Served({}), SETTINGS, {})
    assert obs.valid.sum() == 0 and obs.snow.sum() == 0 and obs.missing


CFG = config.load_config()


class Zoned:
    slugs = ["baldy"]
    lat = np.array([34.289])
    lon = np.array([-117.646])
    cells = np.zeros((1, 5, 8), np.int32)


Zoned.cells[0, 2, 4] = 4


def a_scene(day, hour=18):
    ident = f"S2A_11SMT_202302{day:02d}_0_L2A"
    base = f"https://example.test/{ident}/"
    return Scene(ident, datetime(2023, 2, day, hour, 44, tzinfo=timezone.utc), "11SMT", ORIGIN, 20.0, (60, 60),
                 base + "SCL.tif", base + "B03.tif", base + "B11.tif", 0)  # fmt: skip


def archive(tmp_path, monkeypatch, found, files, year=2022, zones=Zoned, http=None):
    seen = {}

    def fake_search(bbox, start, end, http, settings):
        seen.update(bbox=bbox, start=start, end=end)
        return found, {"skipped": 0, "unreadable": 0}

    monkeypatch.setattr(snowcover.scenes, "search", fake_search)
    http = http or Served(files)
    cells = cells_at([(20, 20), (20, 21), (21, 20), (21, 21)])
    counts = snowcover.archive_winter(tmp_path, "baldy", year, cells, zones, http, CFG, SETTINGS, {})
    return counts, http, seen


def snowy(value=SNOW):
    classes = np.full((60, 60), GROUND, np.uint8)
    classes[20, 20:22] = value
    return make_tiff(classes, 16)


def test_archive_stores_each_scene_once(tmp_path, monkeypatch):
    found = [a_scene(12), a_scene(17)]
    files = {s.scl_url: snowy() for s in found}
    counts, _, _ = archive(tmp_path, monkeypatch, found, files)
    assert counts == {"added": 2, "present": 0, "missing": 0, "no_index": 2, "skipped": 0, "unreadable": 0}
    again, http, _ = archive(tmp_path, monkeypatch, found, files)
    assert again == {"added": 0, "present": 2, "missing": 0, "no_index": 0, "skipped": 0, "unreadable": 0}
    assert http.requests == []


def test_scenes_are_kept_in_time_order(tmp_path, monkeypatch):
    late, early = a_scene(17), a_scene(12)
    files = {s.scl_url: snowy() for s in (late, early)}
    archive(tmp_path, monkeypatch, [late], files)
    archive(tmp_path, monkeypatch, [early, late], files)
    assert [o.scene_id for o in snowcover.load_winter(tmp_path, "baldy", 2022)] == [early.id, late.id]


def test_a_missing_file_is_counted_and_tried_again(tmp_path, monkeypatch):
    found = [a_scene(12)]
    counts, _, _ = archive(tmp_path, monkeypatch, found, {})
    assert counts["missing"] == 1 and counts["added"] == 0
    assert snowcover.load_winter(tmp_path, "baldy", 2022) == []
    counts, _, _ = archive(tmp_path, monkeypatch, found, {found[0].scl_url: snowy()})
    assert counts["added"] == 1


def test_the_file_says_what_it_is(tmp_path, monkeypatch):
    found = [a_scene(12)]
    archive(tmp_path, monkeypatch, found, {found[0].scl_url: snowy()})
    with open(tmp_path / "snowcover" / "baldy" / "2022.json", encoding="utf-8") as f:
        doc = json.load(f)
    assert doc["notice"] == config.NOTICE
    assert doc["source"] == "Contains modified Copernicus Sentinel data 2022-2023, processed by ESA."
    assert (doc["area"], doc["winter"], doc["slugs"]) == ("baldy", 2022, ["baldy"])
    assert doc["cells"] == Zoned.cells.tolist()
    assert doc["scenes"][0]["id"] == found[0].id and doc["scenes"][0]["time"] == "2023-02-12T18:44Z"


def test_load_gives_back_the_counts(tmp_path, monkeypatch):
    clear, cloudy = a_scene(12), a_scene(17)
    archive(tmp_path, monkeypatch, [clear, cloudy], {clear.scl_url: snowy(), cloudy.scl_url: snowy(CLOUD)})
    first, second = snowcover.load_winter(tmp_path, "baldy", 2022)
    assert first.when == clear.when and first.tile == "11SMT"
    assert (first.valid[0, 2, 4], first.snow[0, 2, 4]) == (4, 2) and first.valid.shape == (1, 5, 8)
    assert (second.valid[0, 2, 4], second.snow[0, 2, 4]) == (2, 0)


def with_bands(s, snow_at):
    """A scene's three files: the classification's two snowy cells, and the index's own."""
    files = bands((60, 60), snow_at)
    return {s.scl_url: snowy(), s.green_url: files[GREEN_URL], s.swir_url: files[SWIR_URL]}


def test_the_index_counts_are_stored_and_loaded(tmp_path, monkeypatch):
    seen, unseen = a_scene(12), a_scene(17)
    files = with_bands(seen, [(20, 20), (21, 21)]) | {unseen.scl_url: snowy()}
    archive(tmp_path, monkeypatch, [seen, unseen], files)
    first, second = snowcover.load_winter(tmp_path, "baldy", 2022)
    assert (first.valid[0, 2, 4], first.snow[0, 2, 4], first.index[0, 2, 4]) == (4, 2, 2)
    assert second.index is None and second.snow[0, 2, 4] == 2
    with open(tmp_path / "snowcover" / "baldy" / "2022.json", encoding="utf-8") as f:
        stored = json.load(f)["scenes"]
    assert stored[0]["index"] == first.index.tolist() and stored[0]["offset"] == 0 and "no_index" not in stored[0]
    assert stored[1]["index"] is None and stored[1]["no_index"] == "bands" and "offset" not in stored[1]
    assert (first.offset, first.no_index, second.offset, second.no_index) == (0, None, None, "bands")


def test_a_scene_of_nothing_but_cloud_is_still_remembered(tmp_path, monkeypatch):
    found = [a_scene(12)]
    cloud = make_tiff(np.full((60, 60), CLOUD, np.uint8), 16)
    archive(tmp_path, monkeypatch, found, {found[0].scl_url: cloud})
    (only,) = snowcover.load_winter(tmp_path, "baldy", 2022)
    assert only.valid.sum() == 0 and only.valid.shape == (1, 5, 8)
    again, http, _ = archive(tmp_path, monkeypatch, found, {found[0].scl_url: cloud})
    assert again["present"] == 1 and http.requests == []


def test_the_search_runs_from_the_winters_start_to_the_season_end(tmp_path, monkeypatch):
    _, _, seen = archive(tmp_path, monkeypatch, [], {})
    assert seen["start"] == datetime(2022, 11, 1, tzinfo=timezone.utc)
    assert seen["end"] == datetime(2023, 7, 1, tzinfo=timezone.utc)
    west, south, east, north = seen["bbox"]
    assert west < -117.646 - 0.015 and east > -117.646 + 0.015 and south < 34.289 - 0.015 and north > 34.289 + 0.015
    assert snowcover.load_winter(tmp_path, "baldy", 2022) == []


def test_a_scene_listed_twice_is_stored_once(tmp_path, monkeypatch):
    twice = [a_scene(12), a_scene(12)]
    counts, _, _ = archive(tmp_path, monkeypatch, twice, {twice[0].scl_url: snowy()})
    assert (counts["added"], counts["present"]) == (1, 1)
    assert len(snowcover.load_winter(tmp_path, "baldy", 2022)) == 1


class Failing(Served):
    """Serves its files until asked for one address, where the network gives out."""

    def __init__(self, files, bad):
        super().__init__(files)
        self.bad = bad

    def get(self, url, start=None, end=None):
        if url == self.bad:
            raise OSError(f"{url}: timed out, after 3 tries")
        return super().get(url, start, end)


def test_scenes_read_before_a_network_failure_are_kept(tmp_path, monkeypatch):
    first, second = a_scene(12), a_scene(17)
    http = Failing({first.scl_url: snowy(), second.scl_url: snowy()}, second.scl_url)
    with pytest.raises(OSError, match="timed out"):
        archive(tmp_path, monkeypatch, [first, second], {}, http=http)
    assert [o.scene_id for o in snowcover.load_winter(tmp_path, "baldy", 2022)] == [first.id]
    counts, _, _ = archive(tmp_path, monkeypatch, [first, second], {second.scl_url: snowy()})
    assert (counts["added"], counts["present"]) == (1, 1)


class Recounted(Zoned):
    cells = Zoned.cells + 1


class Renamed(Zoned):
    slugs = ["harwood"]


@pytest.mark.parametrize("zones", [Recounted, Renamed])
def test_a_file_archived_for_other_zones_is_refused(tmp_path, monkeypatch, zones):
    found = [a_scene(12), a_scene(17)]
    files = {s.scl_url: snowy() for s in found}
    archive(tmp_path, monkeypatch, found[:1], files)
    with pytest.raises(ValueError, match=r"baldy.*2022\.json.*other zones"):
        archive(tmp_path, monkeypatch, found, files, zones=zones)
    assert len(snowcover.load_winter(tmp_path, "baldy", 2022)) == 1


def test_every_area_has_ground_for_telling_the_offset():
    boxes = snowcover.area_boxes(CFG)
    assert len(boxes) == len(config.area_names(CFG))
    east, north = to_utm(np.array([34.2889]), np.array([-117.6462]), 11)  # Mt. Baldy's summit
    holding = [b for b in boxes if b[0] < east[0] < b[2] and b[1] < north[0] < b[3]]
    assert len(holding) == 1
    west, south, right, top = holding[0]
    assert min(east[0] - west, right - east[0], north[0] - south, top - north[0]) >= 2000


def test_the_archive_tells_the_offset_from_the_ground_around_the_areas(tmp_path, monkeypatch):
    east, north = to_utm(np.array([34.2889]), np.array([-117.6462]), 11)
    origin = (float(east[0]) // 20 * 20 - 3000, float(north[0]) // 20 * 20 + 3000)  # Mt. Baldy mid-scene
    base = "https://example.test/S2A_11SMT_20220207_0_L2A/"
    found = Scene("S2A_11SMT_20220207_0_L2A", datetime(2022, 2, 7, 18, 44, tzinfo=timezone.utc), "11SMT", origin,
                  20.0, (300, 300), base + "SCL.tif", base + "B03.tif", base + "B11.tif", None)  # fmt: skip
    green, swir = np.full((300, 300), 3500, np.uint16), np.full((300, 300), 4000, np.uint16)
    green[:60], swir[:60] = 1250, 1100
    green[150, 150], swir[150, 150] = 2000, 1100
    files = {found.scl_url: make_tiff(np.full((300, 300), GROUND, np.uint8), 64), found.swir_url: make_tiff(swir, 64),
             found.green_url: make_tiff(np.repeat(np.repeat(green, 2, axis=0), 2, axis=1), 128)}  # fmt: skip
    cells = ZoneCells(np.zeros(1, int), np.full(1, 2), np.full(1, 4),
                      np.array([origin[0] + 150.5 * 20]), np.array([origin[1] - 150.5 * 20]))  # fmt: skip
    monkeypatch.setattr(snowcover.scenes, "search", lambda *a: ([found], {"skipped": 0, "unreadable": 0}))
    snowcover.archive_winter(tmp_path, "baldy", 2021, cells, Zoned, Served(files), CFG, SETTINGS, {})
    (only,) = snowcover.load_winter(tmp_path, "baldy", 2021)
    assert (only.offset, only.index.sum(), only.no_index) == (-1000, 1, None)
