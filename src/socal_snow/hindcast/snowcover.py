"""What Sentinel-2 saw on each zone: how many of its steep cells were snow, and how many were clear.

The scene classification that ships with every scene says, for each 20 m pixel, whether it is
snow, ground, cloud, shadow or unknown. A zone's cells are looked up in it and counted.
"""

import json
import os
import tomllib
from dataclasses import dataclass
from datetime import datetime, timezone
from types import SimpleNamespace

import numpy as np
from socal_snowpack.grid import NB

from .. import config
from ..files import write_atomic
from ..hrrr import NotPublished
from . import cog, scenes
from .archive import winter_bounds

SETTINGS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "snowcover.toml")
SOURCE = "Contains modified Copernicus Sentinel data, processed by ESA."
TIME = "%Y-%m-%dT%H:%MZ"
MARGIN_DEG = 0.02  # a zone reaches 1.5 km from its summit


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


def _path(data_dir, area, year):
    return os.path.join(str(data_dir), "snowcover", area, f"{year}.json")


def load_winter(data_dir, area, year):
    """The observations archived for an area's winter, oldest first; none if there is no file."""
    try:
        with open(_path(data_dir, area, year), encoding="utf-8") as f:
            doc = json.load(f)
    except FileNotFoundError:
        return []
    shape = np.array(doc["cells"]).shape

    def counts(v):
        return np.zeros(shape, np.int32) if v is None else np.array(v, np.int32)

    return [
        Observation(s["id"], datetime.strptime(s["time"], TIME).replace(tzinfo=timezone.utc), s["tile"],
                    counts(s["valid"]), counts(s["snow"]))
        for s in doc["scenes"]
    ]  # fmt: skip


def _save(data_dir, area, year, zones, observations):
    def counts(a):
        return a.tolist() if a.any() else None

    doc = {
        "notice": config.NOTICE,
        "source": SOURCE,
        "area": area,
        "winter": year,
        "slugs": list(zones.slugs),
        "cells": zones.cells.tolist(),
        "scenes": [
            {"id": o.scene_id, "time": f"{o.when:{TIME}}", "tile": o.tile, "valid": counts(o.valid), "snow": counts(o.snow)}
            for o in sorted(observations, key=lambda o: (o.when, o.scene_id))
        ],
    }  # fmt: skip
    write_atomic(_path(data_dir, area, year), json.dumps(doc, separators=(",", ":")) + "\n")


def _season(year, cfg, settings):
    month, day = (int(v) for v in settings.season_end.split("-"))
    return winter_bounds(year, cfg)[0], datetime(year + 1, month, day, tzinfo=timezone.utc)


def archive_winter(data_dir, area, year, cells, zones, http, cfg, settings, layouts):
    """Add every scene of a winter that is not archived yet. Returns how many scenes were added,
    already there, missing from the bucket (tried again next time) and on another grid."""
    have = load_winter(data_dir, area, year)
    known = {o.scene_id for o in have}
    bbox = (zones.lon.min() - MARGIN_DEG, zones.lat.min() - MARGIN_DEG,
            zones.lon.max() + MARGIN_DEG, zones.lat.max() + MARGIN_DEG)  # fmt: skip
    found, skipped = scenes.search(bbox, *_season(year, cfg, settings), http, settings)
    counts = {"added": 0, "present": 0, "missing": 0, "skipped": skipped}
    for scene in found:
        if scene.id in known:
            counts["present"] += 1
            continue
        seen = observe(scene, cells, len(zones.slugs), http, settings, layouts)
        if seen.missing:
            counts["missing"] += 1
            continue
        have.append(seen)
        counts["added"] += 1
    if counts["added"]:
        _save(data_dir, area, year, zones, have)
    return counts
