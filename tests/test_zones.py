import functools

import numpy as np

from socal_snow import config
from socal_snow.zones import build_zones, load_zones, save_zones

RES = 16.0
PEAKS = [("wall", "North Wall", "Test area", 34.0, -117.0, 9186),
         ("twin", "Twin Wall", "Test area", 34.1, -117.1, 9186)]


def north_wall(lat, lon, cache_dir, zoom, half_width_m):
    """A 35-degree north-facing slope from a 2,100 m valley up to a 2,800 m plateau; summit on the plateau."""
    rows = np.arange(240)
    z = np.clip(2100.0 + (rows - 100) * np.tan(np.radians(35.0)) * RES, 2100.0, 2800.0)
    dem = np.repeat(z[:, None], 160, axis=1)
    on_slope = (z > 2100.0) & (z < 2800.0)
    slope = np.repeat(np.where(on_slope, 35.0, 0.0)[:, None], 160, axis=1)
    return dem, slope, np.zeros_like(dem), RES, (170, 80)


@functools.cache
def zones():
    return build_zones(PEAKS, "unused", config.load_config(), build=north_wall)


def test_steep_north_cells_are_counted():
    z = zones()
    assert z.slugs == ["wall", "twin"]
    assert z.cells.shape == (2, 5, 8) and z.horizon.shape == (2, 5, 8, 36)
    assert z.cells[0, 0, 0] > 0 and z.cells[0, 2, 0] > 0
    assert z.cells[0, :, 4].sum() == 0          # nothing faces south
    assert z.cells[0, 3:].sum() == 0            # nothing above 2,900 m


def test_horizon_is_nan_exactly_where_there_is_no_terrain():
    z = zones()
    assert np.array_equal(np.isnan(z.horizon).all(axis=-1), z.cells == 0)
    assert not np.isnan(z.horizon[z.cells > 0]).any()


def test_north_cells_look_up_the_wall_to_the_south():
    z = zones()
    assert z.horizon[0, 0, 0, 18] > 25
    assert z.horizon[0, 0, 0, 0] < 5


def test_summit_and_position_are_kept():
    z = zones()
    np.testing.assert_allclose(z.summit_m, [2800.0, 2800.0])
    np.testing.assert_allclose(z.lat, [34.0, 34.1])
    np.testing.assert_allclose(z.lon, [-117.0, -117.1])


def test_round_trip(tmp_path):
    z = zones()
    path = tmp_path / "zones" / "test.npz"
    save_zones(z, path)
    back = load_zones(path)
    assert back.slugs == z.slugs
    for name in ("lat", "lon", "summit_m", "cells", "horizon"):
        np.testing.assert_array_equal(getattr(back, name), getattr(z, name))
