"""A picture of the ground around each peak for the map: every pixel's slope and the zone the
model puts it in."""

import math

import numpy as np
from PIL import Image
from socal_snowpack import terrain
from socal_snowpack.grid import BAND_EDGES_M

from . import zones

SNAP_M = 150.0  # terrain.build moves a summit to the highest cell in a square reaching this far each way
REACH_M = 2000.0  # the picture's edge is this far from the summit; the zone circle is 1,500 m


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


def lat_lon(rows, cols, zoom):
    """Centres of web-mercator pixels."""
    n = 256.0 * 2**zoom
    lon = (cols + 0.5) / n * 360.0 - 180.0
    lat = np.degrees(np.arctan(np.sinh(math.pi * (1.0 - 2.0 * (rows + 0.5) / n))))
    return lat, lon


def raster(peak, cache_dir, cfg, build=terrain.build, locate=summit_pixel):
    """A peak tuple's picture, (N, N, 3) uint8: red is the slope in whole degrees, green the zone
    plus 1 (band times 8 plus aspect; 0 where the model does not judge the ground). With it the
    [lon, lat] of the picture's outer corners: top left, top right, bottom right, bottom left."""
    slug, lat, lon, zoom = peak[0], peak[3], peak[4], cfg.zones.zoom
    _, slope, _, res, rc = build(lat, lon, cache_dir, zoom=zoom, half_width_m=cfg.zones.half_width_m)
    band, sector, steep, _, summit_m, _ = zones._steep(lat, lon, cache_dir, cfg, build)
    row, col, located_m = locate(lat, lon, cache_dir, zoom)
    if located_m != summit_m:
        raise ValueError(f"{slug}: the summit cell found here is at {located_m:g} m but the terrain's is at {summit_m:g} m")
    half = round(REACH_M / res)
    win = (slice(rc[0] - half, rc[0] + half + 1), slice(rc[1] - half, rc[1] + half + 1))
    pixels = np.zeros((2 * half + 1, 2 * half + 1, 3), np.uint8)
    pixels[..., 0] = np.clip(np.rint(slope[win]), 0, 90)
    pixels[..., 1] = np.where(steep[win], band[win] * 8 + sector[win] + 1, 0)
    # a pixel's edges are half a pixel out from its centre
    north, west = lat_lon(np.array(row - half - 0.5), np.array(col - half - 0.5), zoom)
    south, east = lat_lon(np.array(row + half + 0.5), np.array(col + half + 0.5), zoom)
    n, s, w, e = (round(float(v), 6) for v in (north, south, west, east))
    return pixels, [[w, n], [e, n], [e, s], [w, s]]


def slope_facts(peak, cache_dir, cfg, build=terrain.build):
    """Whole percents of the ground in a peak's zone circle that is 30 to 45 degrees, and steeper."""
    dem, slope, _, res, rc = build(peak[3], peak[4], cache_dir, zoom=cfg.zones.zoom, half_width_m=cfg.zones.half_width_m)
    near = slope[terrain.zone_mask(dem, res, rc, BAND_EDGES_M[0])]
    return {
        "pct_30_45": round(100 * float(((near >= zones.MIN_SLOPE) & (near <= 45.0)).mean())),
        "pct_over_45": round(100 * float((near > 45.0).mean())),
    }


def save(pixels, path):
    Image.fromarray(pixels).save(path, optimize=True)
