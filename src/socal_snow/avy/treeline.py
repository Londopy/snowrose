"""Where treeline is in a zone, from satellite land cover.

Forecasters rate below, near and above treeline and give no heights for them, so this finds
one: the elevation where tree cover falls to a set share of what it is in the zone's forest
belt. The same rule serves the training zones and Southern California.
"""

import math

import numpy as np
from socal_snowpack import terrain

from ..hindcast import cog

TREE = 10
NOT_LAND = (0, 50, 80)  # no data, built-up, open water
TILE_DEG = 3
PIXELS_PER_DEG = 12000
EQUATOR_M_PER_PIXEL = 156543.03392  # one 256-pixel tile spanning the globe


def tree_profile(elev_m, cover, cfg):
    """Bin centres and the share of land under trees in each elevation bin that has enough cells."""
    t = cfg.treeline
    land = ~np.isin(cover, NOT_LAND)
    index = np.floor(elev_m[land] / t.bin_m).astype(int)
    trees = cover[land] == TREE
    centres, share = [], []
    for k in np.unique(index):
        here = index == k
        if here.sum() >= t.min_cells:
            centres.append((k + 0.5) * t.bin_m)
            share.append(trees[here].mean())
    return np.array(centres), np.array(share)


def treeline_m(centres, share, cfg):
    """The elevation above which tree cover stays under forest_share of the belt's, or None when
    the forest reaches the top of the terrain or there is none."""
    if not len(share) or share.max() == 0:
        return None
    # cover at or above each height, so a clearing lower down does not read as the treeline
    above = np.maximum.accumulate(share[::-1])[::-1]
    line = cfg.treeline.forest_share * share.max()
    for k in range(len(above) - 1):
        if above[k] >= line > above[k + 1]:
            return float(centres[k] + (above[k] - line) / (above[k] - above[k + 1]) * (centres[k + 1] - centres[k]))
    return None


def band_heights(treeline, top_m, cfg):
    """The height that stands for each band; None for a band the terrain does not reach."""
    t = cfg.treeline
    below = (top_m if treeline is None else treeline) - t.band_step_m
    below = below if below >= 0 else None  # under the sea
    if treeline is None:
        return {"below": below, "near": None, "above": None}
    near_top = treeline + t.near_half_m
    above = min(treeline + t.band_step_m, (near_top + top_m) / 2) if top_m > near_top else None
    return {"below": below, "near": treeline, "above": above}


def _tile_url(south, west, cfg):
    corner = f"{'N' if south >= 0 else 'S'}{abs(south):02d}{'E' if west >= 0 else 'W'}{abs(west):03d}"
    return cfg.treeline.cover_url.format(corner=corner)


def cover_at(lat, lon, http, cfg):
    """The land cover class at each latitude and longitude."""
    south = (np.floor(lat / TILE_DEG) * TILE_DEG).astype(int)
    west = (np.floor(lon / TILE_DEG) * TILE_DEG).astype(int)
    out = np.zeros(lat.shape, np.uint8)
    for s, w in sorted(set(zip(south.ravel().tolist(), west.ravel().tolist()))):
        url = _tile_url(s, w, cfg)
        layout = cog.read_layout(http, url)
        here = (south == s) & (west == w)
        size = TILE_DEG * PIXELS_PER_DEG
        rows = np.clip(((s + TILE_DEG - lat[here]) * PIXELS_PER_DEG).astype(int), 0, size - 1)
        cols = np.clip(((lon[here] - w) * PIXELS_PER_DEG).astype(int), 0, size - 1)
        window = cog.read_window(http, url, layout, (rows.min(), rows.max() + 1), (cols.min(), cols.max() + 1))
        out[here] = window[rows - rows.min(), cols - cols.min()]
    return out


def _window(lat0, lon0, t):
    """Keys of the terrain cells around a point: row * n + column on the whole-globe pixel grid."""
    n = 256 * 2**t.zoom
    x, y = terrain.tile_xy(lat0, lon0, t.zoom)
    half = int(t.half_width_m / (EQUATOR_M_PER_PIXEL * math.cos(math.radians(lat0)) / 2**t.zoom))
    rows = int(y * 256) + np.arange(-half, half + 1)
    cols = int(x * 256) + np.arange(-half, half + 1)
    return (rows[:, None] * n + cols[None, :]).ravel()


def _elevation(rows, cols, zoom, cache_dir):
    elev = np.empty(rows.shape)
    tiles = np.stack([cols // 256, rows // 256], axis=1)
    for tx, ty in np.unique(tiles, axis=0).tolist():
        here = (tiles[:, 0] == tx) & (tiles[:, 1] == ty)
        elev[here] = terrain.fetch_tile(tx, ty, zoom, cache_dir)[rows[here] % 256, cols[here] % 256]
    return elev


def zone_cells(points, cache_dir, http, cfg):
    """Elevation and land cover of every terrain cell around a zone's (lat, lon) points, each
    cell once however many points it is near."""
    t = cfg.treeline
    n = 256 * 2**t.zoom
    seen = np.array([], dtype=np.int64)
    elev, cover = [], []
    for lat0, lon0 in points:
        keys = np.setdiff1d(_window(lat0, lon0, t), seen)
        seen = np.concatenate([seen, keys])
        rows, cols = np.divmod(keys, n)
        lat = np.degrees(np.arctan(np.sinh(np.pi * (1 - 2 * (rows + 0.5) / n))))
        lon = (cols + 0.5) / n * 360 - 180
        elev.append(_elevation(rows, cols, t.zoom, cache_dir))
        cover.append(cover_at(lat, lon, http, cfg))
    return np.concatenate(elev), np.concatenate(cover)
