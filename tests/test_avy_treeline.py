import numpy as np
import pytest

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
