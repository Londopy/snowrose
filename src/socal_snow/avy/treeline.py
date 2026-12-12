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
M_PER_DEG = 111320.0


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
    if treeline is None:
        return {"below": top_m - t.band_step_m, "near": None, "above": None}
    near_top = treeline + t.near_half_m
    above = min(treeline + t.band_step_m, (near_top + top_m) / 2) if top_m > near_top else None
    return {"below": treeline - t.band_step_m, "near": treeline, "above": above}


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


def zone_cells(points, cache_dir, http, cfg, build=terrain.build):
    """Elevation and land cover of every terrain cell around a zone's (lat, lon) points."""
    t = cfg.treeline
    elev, cover = [], []
    for lat0, lon0 in points:
        dem, _, _, res, rc = build(lat0, lon0, cache_dir, zoom=t.zoom, half_width_m=t.half_width_m)
        r, c = np.mgrid[0 : dem.shape[0], 0 : dem.shape[1]]
        lat = lat0 + (rc[0] - r) * res / M_PER_DEG
        lon = lon0 + (c - rc[1]) * res / (M_PER_DEG * math.cos(math.radians(lat0)))
        elev.append(dem.ravel())
        cover.append(cover_at(lat, lon, http, cfg).ravel())
    return np.concatenate(elev), np.concatenate(cover)
