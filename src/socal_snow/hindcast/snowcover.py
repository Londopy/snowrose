"""What Sentinel-2 saw on each zone: how many of its steep cells were snow, and how many were clear.

The scene classification that ships with every scene says, for each 20 m pixel, whether it is
snow, ground, cloud, shadow or unknown. A zone's cells are looked up in it and counted.
"""

import os
import tomllib
from dataclasses import dataclass
from datetime import datetime
from types import SimpleNamespace

import numpy as np
from socal_snowpack.grid import NB

from ..hrrr import NotPublished
from . import cog

SETTINGS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "snowcover.toml")


def load_settings(path=None):
    with open(path or SETTINGS, "rb") as f:
        return SimpleNamespace(**tomllib.load(f))


@dataclass(frozen=True)
class Observation:
    scene_id: str
    when: datetime
    tile: str
    valid: np.ndarray  # (peaks, NB, 8) cells seen as snow or clear ground
    snow: np.ndarray  # (peaks, NB, 8) of those, cells seen as snow
    missing: bool = False  # the scene's file was not there


def _count(cells, keep, n_peaks):
    out = np.zeros((n_peaks, NB, 8), np.int32)
    np.add.at(out, (cells.peak[keep], cells.band[keep], cells.sector[keep]), 1)
    return out


def observe(scene, cells, n_peaks, http, settings, layouts):
    """Count one scene over a set of zone cells. layouts keeps each scene file's header, so a
    scene shared by several areas is opened once."""
    col = np.floor((cells.easting - scene.origin[0]) / scene.pixel_m).astype(int)
    row = np.floor((scene.origin[1] - cells.northing) / scene.pixel_m).astype(int)
    on = (row >= 0) & (row < scene.shape[0]) & (col >= 0) & (col < scene.shape[1])
    nothing = np.zeros((n_peaks, NB, 8), np.int32)
    if not on.any():
        return Observation(scene.id, scene.when, scene.tile, nothing, nothing)
    rows, cols = (row[on].min(), row[on].max() + 1), (col[on].min(), col[on].max() + 1)
    try:
        if scene.scl_url not in layouts:
            layouts[scene.scl_url] = cog.read_layout(http, scene.scl_url)
        window = cog.read_window(http, scene.scl_url, layouts[scene.scl_url], rows, cols)
    except NotPublished:
        return Observation(scene.id, scene.when, scene.tile, nothing, nothing, missing=True)
    seen = np.zeros(len(row), np.uint8)
    seen[on] = window[row[on] - rows[0], col[on] - cols[0]]
    snow = on & np.isin(seen, settings.snow_classes)
    clear = on & np.isin(seen, settings.clear_classes)
    return Observation(
        scene.id, scene.when, scene.tile, _count(cells, snow | clear, n_peaks), _count(cells, snow, n_peaks)
    )
