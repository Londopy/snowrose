"""Per-peak zone tables: which aspect and elevation zones have steep terrain, and their horizons."""
import os
from dataclasses import dataclass

import numpy as np
from socal_snowpack import terrain
from socal_snowpack.grid import BAND_EDGES_M, NB
from socal_snowpack.shading import horizon_by_zone

MIN_SLOPE = 30.0


@dataclass(frozen=True)
class Zones:
    slugs: list
    lat: np.ndarray
    lon: np.ndarray
    summit_m: np.ndarray
    cells: np.ndarray        # (P, NB, 8) steep cells per zone; 0 means the peak has no such terrain
    horizon: np.ndarray      # (P, NB, 8, n_az) degrees, NaN where cells is 0


def _steep(lat, lon, cache_dir, cfg, build):
    """A peak's terrain grid reduced to the cells its zones count."""
    dem, slope, aspect, res, rc = build(lat, lon, cache_dir, zoom=cfg.zones.zoom, half_width_m=cfg.zones.half_width_m)
    mask = terrain.zone_mask(dem, res, rc, BAND_EDGES_M[0])
    horizon = horizon_by_zone(dem, slope, aspect, res, BAND_EDGES_M, min_slope=MIN_SLOPE, mask=mask)
    band = np.digitize(dem, BAND_EDGES_M) - 1
    sector = np.rint(aspect / 45.0).astype(int) % 8
    steep = mask & (slope >= MIN_SLOPE) & (band >= 0) & (band < NB)
    # a zone of a few cells can fall between the horizon samples; without a horizon it doesn't count
    steep &= ~np.isnan(horizon).all(axis=-1)[np.clip(band, 0, NB - 1), sector]
    return band, sector, steep, horizon, dem[rc], rc


def _peak_zones(lat, lon, cache_dir, cfg, build):
    band, sector, steep, horizon, summit_m, _ = _steep(lat, lon, cache_dir, cfg, build)
    cells = np.zeros((NB, 8), np.int32)
    np.add.at(cells, (band[steep], sector[steep]), 1)
    return cells, horizon, summit_m


def steep_cells(lat, lon, cache_dir, cfg, build=terrain.build):
    """Band, sector and position of every cell counted in a peak's zones, as rows below and
    columns right of the summit's cell, and the summit's elevation."""
    band, sector, steep, _, summit_m, rc = _steep(lat, lon, cache_dir, cfg, build)
    rows, cols = np.nonzero(steep)
    return band[steep], sector[steep], rows - rc[0], cols - rc[1], float(summit_m)


def build_zones(peaks, cache_dir, cfg, build=terrain.build):
    """Zone tables for a list of peak tuples (slug, name, area, lat, lon, listed ft)."""
    per_peak = [_peak_zones(p[3], p[4], cache_dir, cfg, build) for p in peaks]
    return Zones(slugs=[p[0] for p in peaks],
                 lat=np.array([p[3] for p in peaks]), lon=np.array([p[4] for p in peaks]),
                 summit_m=np.array([z[2] for z in per_peak], dtype=float),
                 cells=np.stack([z[0] for z in per_peak]),
                 horizon=np.stack([z[1] for z in per_peak]).astype(np.float32))


def save_zones(z, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    np.savez_compressed(path, slugs=np.array(z.slugs), lat=z.lat, lon=z.lon, summit_m=z.summit_m,
                        cells=z.cells, horizon=z.horizon)


def load_zones(path):
    with np.load(path) as d:
        return Zones(slugs=[str(s) for s in d["slugs"]], lat=d["lat"], lon=d["lon"], summit_m=d["summit_m"],
                     cells=d["cells"], horizon=d["horizon"])
