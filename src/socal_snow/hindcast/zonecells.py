"""Where on the ground each zone's steep cells are, so a satellite pixel can be read for each."""

import math
from dataclasses import dataclass

import numpy as np
from socal_snowpack import terrain

from ..zones import steep_cells
from .utm import to_utm

UTM_ZONE = 11  # every modelled peak is between 114 and 120 degrees west
SNAP_M = 150.0  # terrain.build moves a summit to the highest cell in a square reaching this far each way


@dataclass(frozen=True)
class ZoneCells:
    peak: np.ndarray  # index into the area's peaks
    band: np.ndarray
    sector: np.ndarray
    easting: np.ndarray  # cell centre, UTM metres
    northing: np.ndarray


def summit_pixel(lat, lon, cache_dir, zoom):
    """Row and column on the world's web-mercator pixel grid of the cell terrain.build takes as
    the summit, and its elevation."""
    res = 156543.03392 * math.cos(math.radians(lat)) / 2**zoom
    x, y = terrain.tile_xy(lat, lon, zoom)
    row, col, w = int(y * 256), int(x * 256), int(SNAP_M / res)
    ty, tx = range((row - w) // 256, (row + w) // 256 + 1), range((col - w) // 256, (col + w) // 256 + 1)
    dem = np.vstack([np.hstack([terrain.fetch_tile(i, j, zoom, cache_dir) for i in tx]) for j in ty])
    top, left = ty[0] * 256, tx[0] * 256
    sub = dem[row - w - top : row + w + 1 - top, col - w - left : col + w + 1 - left]
    i, j = np.unravel_index(np.argmax(sub), sub.shape)
    return row - w + int(i), col - w + int(j), float(sub[i, j])


def _lat_lon(rows, cols, zoom):
    """Centres of web-mercator pixels."""
    n = 256.0 * 2**zoom
    lon = (cols + 0.5) / n * 360.0 - 180.0
    lat = np.degrees(np.arctan(np.sinh(math.pi * (1.0 - 2.0 * (rows + 0.5) / n))))
    return lat, lon


def cells_for(peaks, zones, cache_dir, cfg, build=terrain.build, locate=summit_pixel):
    """build_cells, refused unless it finds exactly the cells the zone tables count."""
    cells = build_cells(peaks, cache_dir, cfg, build, locate)
    counts = np.zeros(zones.cells.shape, np.int64)
    np.add.at(counts, (cells.peak, cells.band, cells.sector), 1)
    if not np.array_equal(counts, zones.cells):
        raise ValueError("the terrain no longer gives the cells the zone tables were built from; rebuild the tables")
    return cells


def build_cells(peaks, cache_dir, cfg, build=terrain.build, locate=summit_pixel):
    """Every steep cell counted in the zone tables of a list of peak tuples, placed on the ground."""
    parts = []
    for index, p in enumerate(peaks):
        band, sector, down, right, summit_m = steep_cells(p[3], p[4], cache_dir, cfg, build)
        row, col, located_m = locate(p[3], p[4], cache_dir, cfg.zones.zoom)
        if located_m != summit_m:
            raise ValueError(
                f"{p[0]}: the summit cell found here is at {located_m:g} m but the zone tables' is at {summit_m:g} m"
            )
        lat, lon = _lat_lon(row + down, col + right, cfg.zones.zoom)
        parts.append((np.full(len(band), index), band, sector, *to_utm(lat, lon, UTM_ZONE)))
    peak, band, sector, easting, northing = (np.concatenate(v) for v in zip(*parts))
    return ZoneCells(peak.astype(np.int16), band.astype(np.int8), sector.astype(np.int8), easting, northing)
