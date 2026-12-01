import numpy as np
import pytest
from socal_snowpack import terrain

from socal_snow import config
from socal_snow.hindcast import zonecells
from socal_snow.hindcast.utm import to_utm
from socal_snow.zones import steep_cells
from tests.test_zones import PEAKS, north_wall, zones

CFG = config.load_config()
ZOOM = CFG.zones.zoom


def listed_pixel(lat, lon, cache_dir, zoom):
    """The summit sits on the pixel of its listed position, at the test wall's plateau height."""
    x, y = terrain.tile_xy(lat, lon, zoom)
    return int(y * 256), int(x * 256), 2800.0


def cells():
    return zonecells.build_cells(PEAKS, "unused", CFG, build=north_wall, locate=listed_pixel)


def test_cell_counts_equal_the_zone_table():
    c = cells()
    counts = np.zeros((2, 5, 8), np.int32)
    np.add.at(counts, (c.peak, c.band, c.sector), 1)
    assert np.array_equal(counts, zones().cells) and counts.sum() > 0
    assert len(c.easting) == len(c.northing) == counts.sum()


def test_cells_lie_north_of_the_summit_on_a_north_wall():
    c = cells()
    east, north = to_utm(PEAKS[0][3], PEAKS[0][4], 11)
    mine = c.peak == 0
    # the wall is rows 101 to 162 of the test grid and the summit is on row 170, so its cells are
    # 8 to 69 map pixels north of the summit
    pixel_m = 156543.03392 * np.cos(np.radians(34.0)) / 2**ZOOM
    offset = c.northing[mine] - north
    assert offset.min() == pytest.approx(8 * pixel_m, rel=0.05) and offset.max() == pytest.approx(69 * pixel_m, rel=0.05)
    # this summit is on the zone's central meridian, where grid north is true north
    assert np.abs(c.easting[mine] - east).max() < 81 * pixel_m


def test_a_row_is_one_map_pixel():
    c = cells()
    mine = c.peak == 0
    spread = c.northing[mine].max() - c.northing[mine].min()
    assert spread / (69 - 8) == pytest.approx(156543.03392 * np.cos(np.radians(34.0)) / 2**ZOOM, rel=0.01)


def test_cells_are_checked_against_the_packaged_table():
    table = zones()
    c = zonecells.cells_for(PEAKS, table, "unused", CFG, build=north_wall, locate=listed_pixel)
    assert len(c.peak) == table.cells.sum()

    class Other:
        cells = table.cells + (table.cells > 0)

    with pytest.raises(ValueError, match="terrain"):
        zonecells.cells_for(PEAKS, Other, "unused", CFG, build=north_wall, locate=listed_pixel)


def tile_with_peak(x, y, z, cache_dir, at):
    """Flat ground at 2,000 m with one high cell."""
    tile = np.full((256, 256), 2000.0)
    if (x, y) == at[:2]:
        tile[at[2], at[3]] = 2500.0
    return tile


def test_summit_pixel_is_the_highest_cell_near_the_listed_position(monkeypatch):
    lat, lon = 34.289, -117.646
    x, y = terrain.tile_xy(lat, lon, ZOOM)
    row, col = int(y * 256), int(x * 256)
    high = (row + 9, col - 6)  # about 90 m away at this zoom: inside the 150 m search
    at = (high[1] // 256, high[0] // 256, high[0] % 256, high[1] % 256)
    monkeypatch.setattr(terrain, "fetch_tile", lambda x, y, z, cache: tile_with_peak(x, y, z, cache, at))
    assert zonecells.summit_pixel(lat, lon, "unused", ZOOM) == (high[0], high[1], 2500.0)
    dem, _, _, _, rc = terrain.build(lat, lon, "unused", zoom=ZOOM, half_width_m=CFG.zones.half_width_m)
    assert dem[rc] == 2500.0  # the same cell terrain.build snaps to


def test_a_summit_that_does_not_match_the_terrain_is_refused():
    def elsewhere(lat, lon, cache_dir, zoom):
        r, c, _ = listed_pixel(lat, lon, cache_dir, zoom)
        return r, c, 2799.0

    with pytest.raises(ValueError, match="wall.*2799.*2800"):
        zonecells.build_cells(PEAKS, "unused", CFG, build=north_wall, locate=elsewhere)


def test_a_map_pixel_turns_into_the_position_of_its_centre():
    rows, cols = np.array([104500, 104501, 104777]), np.array([45000, 45001, 45333])
    lat, lon = zonecells._lat_lon(rows, cols, ZOOM)
    for la, lo, r, c in zip(lat, lon, rows, cols):
        x, y = terrain.tile_xy(la, lo, ZOOM)
        assert y * 256 == pytest.approx(r + 0.5, abs=1e-6) and x * 256 == pytest.approx(c + 0.5, abs=1e-6)


def test_each_cell_is_placed_at_the_centre_of_its_own_map_pixel():
    c = zonecells.build_cells(PEAKS[:1], "unused", CFG, build=north_wall, locate=listed_pixel)
    _, _, down, right, _ = steep_cells(PEAKS[0][3], PEAKS[0][4], "unused", CFG, north_wall)
    row, col, _ = listed_pixel(PEAKS[0][3], PEAKS[0][4], "unused", ZOOM)
    n = 256.0 * 2**ZOOM
    y, x = (row + down + 0.5) / n, (col + right + 0.5) / n
    lat = np.degrees(2 * np.arctan(np.exp(np.pi * (1 - 2 * y))) - np.pi / 2)
    east, north = to_utm(lat, x * 360.0 - 180.0, 11)
    assert np.abs(c.easting - east).max() < 0.01 and np.abs(c.northing - north).max() < 0.01
