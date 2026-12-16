import math

import numpy as np
import pytest
from socal_snowpack import terrain

from socal_snow import config
from socal_snow.avy import treeline

CFG = config.load_config()
TREE, GRASS, BARE, WATER, BUILT = 10, 30, 60, 80, 50


def mountain(shares, base=1500.0, cells=1000):
    """Cells in 100 m bins from base up, each bin with the given share of trees and the rest bare."""
    elev, cover = [], []
    for k, share in enumerate(shares):
        trees = round(share * cells)
        elev += [base + 100 * k + 50] * cells
        cover += [TREE] * trees + [BARE] * (cells - trees)
    return np.array(elev), np.array(cover, np.uint8)


def test_profile_is_the_tree_share_of_land_in_each_bin():
    elev, cover = mountain([1.0, 0.5, 0.0])
    centres, share = treeline.tree_profile(elev, cover, CFG)
    assert centres.tolist() == [1550.0, 1650.0, 1750.0]
    assert share.tolist() == pytest.approx([1.0, 0.5, 0.0])


def test_water_and_built_ground_are_not_land():
    elev = np.full(1000, 1550.0)
    cover = np.array([TREE] * 400 + [GRASS] * 400 + [WATER] * 100 + [BUILT] * 100, np.uint8)
    _, share = treeline.tree_profile(elev, cover, CFG)
    assert share.tolist() == pytest.approx([0.5])


def test_a_thin_bin_is_left_out():
    elev, cover = mountain([1.0, 0.0])
    elev = np.append(elev, [1950.0] * 299)
    cover = np.append(cover, [TREE] * 299)
    centres, _ = treeline.tree_profile(elev, cover, CFG)
    assert centres.tolist() == [1550.0, 1650.0]


def test_treeline_is_where_cover_falls_to_half_the_forest_belt():
    centres, share = treeline.tree_profile(*mountain([0.9, 0.9, 0.9, 0.6, 0.3, 0.0]), CFG)
    # half of 0.9 is 0.45, halfway between the 0.6 and 0.3 bins
    assert treeline.treeline_m(centres, share, CFG) == pytest.approx(1900.0)


def test_thin_forest_is_judged_against_its_own_belt():
    dense = treeline.tree_profile(*mountain([0.9, 0.9, 0.6, 0.3, 0.0]), CFG)
    sparse = treeline.tree_profile(*mountain([0.3, 0.3, 0.2, 0.1, 0.0]), CFG)
    assert treeline.treeline_m(*sparse, CFG) == pytest.approx(treeline.treeline_m(*dense, CFG))


def test_a_clearing_below_the_last_forest_is_not_the_treeline():
    centres, share = treeline.tree_profile(*mountain([0.9, 0.2, 0.9, 0.9, 0.3, 0.0]), CFG)
    assert treeline.treeline_m(centres, share, CFG) == pytest.approx(1925.0)


def test_forest_to_the_top_has_no_treeline():
    centres, share = treeline.tree_profile(*mountain([0.9, 0.9, 0.8, 0.7]), CFG)
    assert treeline.treeline_m(centres, share, CFG) is None


def test_no_forest_has_no_treeline():
    centres, share = treeline.tree_profile(*mountain([0.0, 0.0, 0.0]), CFG)
    assert treeline.treeline_m(centres, share, CFG) is None


def test_band_heights_sit_around_the_treeline():
    assert treeline.band_heights(2500.0, 3400.0, CFG) == {"below": 2100.0, "near": 2500.0, "above": 2900.0}


def test_the_above_band_stays_inside_the_terrain():
    assert treeline.band_heights(2500.0, 2800.0, CFG) == {"below": 2100.0, "near": 2500.0, "above": 2700.0}


def test_no_above_band_when_the_terrain_stops_inside_near_treeline():
    assert treeline.band_heights(2500.0, 2590.0, CFG) == {"below": 2100.0, "near": 2500.0, "above": None}


def test_everything_is_below_treeline_when_there_is_none():
    assert treeline.band_heights(None, 2900.0, CFG) == {"below": 2500.0, "near": None, "above": None}


class FakeCover:
    """Stands in for the tile reader: every pixel holds its tile row modulo 200."""

    def __init__(self):
        self.urls = []

    def read_layout(self, http, url):
        self.urls.append(url)
        return url

    def read_window(self, http, url, layout, rows, cols):
        r = np.arange(rows[0], rows[1])[:, None]
        return np.broadcast_to(r % 200, (rows[1] - rows[0], cols[1] - cols[0])).astype(np.uint8)


def test_cover_is_read_from_the_tile_named_for_its_south_west_corner(monkeypatch):
    fake = FakeCover()
    monkeypatch.setattr(treeline.cog, "read_layout", fake.read_layout)
    monkeypatch.setattr(treeline.cog, "read_window", fake.read_window)
    lat = np.array([41.4092, 39.3660, 34.2890])
    lon = np.array([-122.1949, -120.3493, -117.6460])
    got = treeline.cover_at(lat, lon, None, CFG)
    assert sorted(u.split("_v200_")[1][:7] for u in fake.urls) == ["N33W120", "N39W123"]
    # 12000 pixels a degree, rows counted down from the tile's north edge
    assert got.tolist() == [int((42 - 41.4092) * 12000) % 200, int((42 - 39.3660) * 12000) % 200,
                            int((36 - 34.2890) * 12000) % 200]

def line_of(shares):
    centres, share = treeline.tree_profile(*mountain(shares), CFG)
    return treeline.treeline_m(centres, share, CFG)


def test_the_belt_is_the_densest_bin_not_the_lowest():
    assert line_of([0.3, 0.9, 0.9, 0.6, 0.3, 0.0]) == pytest.approx(1900.0)


def test_forest_that_ends_in_the_last_pair_of_bins():
    assert line_of([0.9, 0.0]) == pytest.approx(1600.0)
    assert line_of([0.5, 0.5, 0.4, 0.09]) == pytest.approx(1750.0 + (0.4 - 0.25) / (0.4 - 0.09) * 100)


def test_a_bin_with_exactly_min_cells_stays():
    elev = np.full(300, 1550.0)
    cover = np.full(300, TREE, np.uint8)
    centres, share = treeline.tree_profile(elev, cover, CFG)
    assert centres.tolist() == [1550.0] and share.tolist() == [1.0]


def test_no_data_is_not_land():
    elev = np.full(1000, 1550.0)
    cover = np.array([TREE] * 400 + [0] * 600, np.uint8)
    _, share = treeline.tree_profile(elev, cover, CFG)
    assert share.tolist() == [1.0]


def test_a_dropped_thin_bin_leaves_a_gap_that_is_interpolated_across():
    assert treeline.treeline_m(np.array([1550.0, 1750.0]), np.array([0.9, 0.0]), CFG) == pytest.approx(1650.0)


def test_terrain_ending_exactly_at_the_top_of_near_treeline_has_no_above_band():
    assert treeline.band_heights(2500.0, 2600.0, CFG)["above"] is None


class GridCover:
    def __init__(self):
        self.urls, self.windows = [], []

    def read_layout(self, http, url):
        self.urls.append(url)
        return url

    def read_window(self, http, url, layout, rows, cols):
        self.windows.append((url.split("_v200_")[1][:7], tuple(map(int, rows)), tuple(map(int, cols))))
        r = np.arange(rows[0], rows[1])[:, None]
        c = np.arange(cols[0], cols[1])[None, :]
        return ((r * 7 + c * 13) % 251).astype(np.uint8)


def value(row, col):
    return (row * 7 + col * 13) % 251


def test_columns_count_east_from_the_tiles_west_edge(monkeypatch):
    fake = GridCover()
    monkeypatch.setattr(treeline.cog, "read_layout", fake.read_layout)
    monkeypatch.setattr(treeline.cog, "read_window", fake.read_window)
    # N33W120: north edge 36, west edge -120. (36 - 34.28905) * 12000 = 20531.4, (-117.64605 + 120) * 12000 = 28247.4
    # N39W123: (42 - 39.36605) * 12000 = 31607.4, (-120.3493 + 123) * 12000 = 31808.4
    lat = np.array([34.28905, 34.28895, 39.36605])
    lon = np.array([-117.64605, -117.64595, -120.3493])
    got = treeline.cover_at(lat, lon, None, CFG)
    assert fake.windows == [("N33W120", (20531, 20533), (28247, 28249)), ("N39W123", (31607, 31608), (31808, 31809))]
    assert got.tolist() == [value(20531, 28247), value(20532, 28248), value(31607, 31808)]


def test_a_window_across_a_tile_edge_reads_each_tile_for_its_own_cells(monkeypatch):
    fake = GridCover()
    monkeypatch.setattr(treeline.cog, "read_layout", fake.read_layout)
    monkeypatch.setattr(treeline.cog, "read_window", fake.read_window)
    # Round Top's window crosses -120, the W123 / W120 tile edge
    lat = np.array([[38.6632, 38.6632]])
    lon = np.array([[-120.0016, -119.9984]])
    got = treeline.cover_at(lat, lon, None, CFG)
    # N36: rows from 39, (39 - 38.6632) * 12000 = 4041.6. W123 col (-120.0016 + 123) * 12000 = 35980.8; W120 col 0.0016*12000 = 19.2
    assert sorted(fake.windows) == [("N36W120", (4041, 4042), (19, 20)), ("N36W123", (4041, 4042), (35980, 35981))]
    assert got.tolist() == [[value(4041, 35980), value(4041, 19)]]


def flat_tiles(spikes=()):
    def tile(tx, ty, zoom, cache_dir):
        a = np.full((256, 256), 1000.0)
        for gx, gy, h in spikes:
            if (tx, ty) == (gx // 256, gy // 256):
                a[gy % 256, gx % 256] = h
        return a
    return tile


def watch_cover(monkeypatch):
    seen = {"lat": [], "lon": []}

    def cover(lat, lon, http, cfg):
        seen["lat"].append(lat)
        seen["lon"].append(lon)
        return np.zeros(lat.shape, np.uint8)

    monkeypatch.setattr(treeline, "cover_at", cover)
    return seen


def test_each_cell_gets_the_place_it_really_is(monkeypatch):
    z = CFG.treeline.zoom
    n = 256 * 2**z
    lat0, lon0 = 34.2889, -117.6464
    x, y = terrain.tile_xy(lat0, lon0, z)
    gx, gy = int(x * 256) + 4, int(y * 256) - 3       # a one-cell spike four cells east, three north
    monkeypatch.setattr(terrain, "fetch_tile", flat_tiles([(gx, gy, 1100.0)]))
    seen = watch_cover(monkeypatch)
    elev, _ = treeline.zone_cells([(lat0, lon0)], "unused", None, CFG)
    i = int(np.argmax(elev))
    assert elev[i] == 1100.0 and (elev == 1100.0).sum() == 1
    assert seen["lon"][0][i] == pytest.approx((gx + 0.5) / n * 360 - 180, abs=1e-9)
    assert seen["lat"][0][i] == pytest.approx(
        math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * (gy + 0.5) / n)))), abs=1e-9)
    assert seen["lat"][0][i] > lat0 and seen["lon"][0][i] > lon0


def test_the_window_reaches_half_width_either_side_of_the_point(monkeypatch):
    monkeypatch.setattr(terrain, "fetch_tile", flat_tiles())
    seen = watch_cover(monkeypatch)
    elev, cover = treeline.zone_cells([(34.2889, -117.6464)], "unused", None, CFG)
    # a zoom 12 cell at this latitude is 31.58 m, so 4600 m is 145 cells either side
    assert elev.shape == cover.shape == (291 * 291,)
    lat, lon = seen["lat"][0], seen["lon"][0]
    assert (lat.max() - lat.min()) * 111195 == pytest.approx(9200, rel=0.02)
    assert (lon.max() - lon.min()) * 111195 * math.cos(math.radians(34.2889)) == pytest.approx(9200, rel=0.02)


def test_a_cell_near_two_points_is_counted_once(monkeypatch):
    monkeypatch.setattr(terrain, "fetch_tile", flat_tiles())
    watch_cover(monkeypatch)
    one, _ = treeline.zone_cells([(34.2889, -117.6464)], "unused", None, CFG)
    same, _ = treeline.zone_cells([(34.2889, -117.6464), (34.2889, -117.6464)], "unused", None, CFG)
    n = 256 * 2**CFG.treeline.zoom
    x, _ = terrain.tile_xy(34.2889, -117.6464, CFG.treeline.zoom)
    ten_east = (int(x * 256) + 10.5) / n * 360 - 180
    shifted, _ = treeline.zone_cells([(34.2889, -117.6464), (34.2889, ten_east)], "unused", None, CFG)
    assert same.size == one.size
    assert shifted.size == one.size + 10 * 291


def test_a_band_under_the_sea_is_not_reached():
    assert treeline.band_heights(315.0, 1831.0, CFG) == {"below": None, "near": 315.0, "above": 715.0}
    assert treeline.band_heights(400.0, 1831.0, CFG)["below"] == 0.0
