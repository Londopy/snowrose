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
from .ndsi import dark_floor, offset_from, snow_by_ndsi
from .utm import to_utm
from .zonecells import UTM_ZONE

SETTINGS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "snowcover.toml")
SOURCE = "Contains modified Copernicus Sentinel data {}-{}, processed by ESA."
TIME = "%Y-%m-%dT%H:%MZ"
MARGIN_DEG = 0.02  # a zone reaches 1.5 km from its summit
REACH_M = 2000.0  # the ground looked at to tell an offset goes this far past an area's peaks


def load_settings(path=None):
    with open(path or SETTINGS, "rb") as f:
        return SimpleNamespace(**tomllib.load(f))


@dataclass(frozen=True)
class Observation:
    scene_id: str
    when: datetime
    tile: str
    valid: np.ndarray  # (peaks, NB, 8) cells the classification saw as snow or clear ground
    snow: np.ndarray  # (peaks, NB, 8) of those, cells it saw as snow
    index: np.ndarray | None  # (peaks, NB, 8) of those, cells the snow index calls snow; None if unknown
    missing: bool = False  # the scene's classification file was not there
    offset: int | None = None  # what was added to the band values to get reflectance times 10000
    # why there is no index: "bands" were not in the bucket, or their "offset" could not be told
    no_index: str | None = None


def _count(cells, keep, n_peaks):
    out = np.zeros((n_peaks, NB, 8), np.int32)
    np.add.at(out, (cells.peak[keep], cells.band[keep], cells.sector[keep]), 1)
    return out


def _read(http, url, layouts, rows, cols):
    if url not in layouts:
        layouts[url] = cog.read_layout(http, url)
    return cog.read_window(http, url, layouts[url], rows, cols)


def area_boxes(cfg):
    """The ground around each area's peaks, as west, south, east and north in UTM metres."""
    boxes = []
    for area in config.area_names(cfg):
        peaks = config.area_peaks(cfg, area)
        east, north = to_utm(np.array([p[3] for p in peaks]), np.array([p[4] for p in peaks]), UTM_ZONE)
        boxes.append((east.min() - REACH_M, north.min() - REACH_M, east.max() + REACH_M, north.max() + REACH_M))
    return boxes


def _bands(scene, http, layouts, rows, cols):
    """Green, averaged down from 10 m, and short-wave infrared over a window of the 20 m grid."""
    swir = _read(http, scene.swir_url, layouts, rows, cols)
    fine = _read(http, scene.green_url, layouts, (2 * rows[0], 2 * rows[1]), (2 * cols[0], 2 * cols[1]))
    return fine.astype(float).reshape(fine.shape[0] // 2, 2, fine.shape[1] // 2, 2).mean(axis=(1, 3)), swir


def _told(scene, boxes, http, layouts):
    """The offset of a scene the catalogue cannot vouch for, from the ground around every area
    the scene reaches."""
    views = []
    for west, south, east, north in boxes:
        rows = (max(0, int((scene.origin[1] - north) // scene.pixel_m)),
                min(scene.shape[0], int(np.ceil((scene.origin[1] - south) / scene.pixel_m))))  # fmt: skip
        cols = (max(0, int((west - scene.origin[0]) // scene.pixel_m)),
                min(scene.shape[1], int(np.ceil((east - scene.origin[0]) / scene.pixel_m))))  # fmt: skip
        if rows[0] < rows[1] and cols[0] < cols[1]:
            classes = _read(http, scene.scl_url, layouts, rows, cols)
            views.append(dark_floor(*_bands(scene, http, layouts, rows, cols), classes))
    return offset_from(views)


def _by_index(scene, boxes, http, layouts, rows, cols):
    """Which pixels of a window of the 20 m grid the snow index calls snow, the offset taken off
    the band values to find out, and why not when it could not be found out."""
    try:
        offset = scene.offset if scene.offset is not None else _told(scene, boxes, http, layouts)
        if offset is None:
            return None, None, "offset"
        return snow_by_ndsi(*_bands(scene, http, layouts, rows, cols), offset), offset, None
    except NotPublished:
        return None, None, "bands"


def observe(scene, cells, n_peaks, http, settings, layouts, boxes=()):
    """Count one scene over a set of zone cells. layouts keeps each file's header, so a scene
    shared by several areas is opened once. The two bands are only read when the scene saw
    some of the area. boxes is the ground an offset the catalogue does not vouch for is told
    from."""
    col = np.floor((cells.easting - scene.origin[0]) / scene.pixel_m).astype(int)
    row = np.floor((scene.origin[1] - cells.northing) / scene.pixel_m).astype(int)
    on = (row >= 0) & (row < scene.shape[0]) & (col >= 0) & (col < scene.shape[1])
    nothing = np.zeros((n_peaks, NB, 8), np.int32)
    if not on.any():
        return Observation(scene.id, scene.when, scene.tile, nothing, nothing, nothing)
    rows, cols = (row[on].min(), row[on].max() + 1), (col[on].min(), col[on].max() + 1)
    at = (row[on] - rows[0], col[on] - cols[0])
    try:
        window = _read(http, scene.scl_url, layouts, rows, cols)
    except NotPublished:
        return Observation(scene.id, scene.when, scene.tile, nothing, nothing, None, missing=True)
    seen = np.zeros(len(row), np.uint8)
    seen[on] = window[at]
    snow = on & np.isin(seen, settings.snow_classes)
    valid = snow | (on & np.isin(seen, settings.clear_classes))
    index, offset, why = nothing, None, None
    if valid.any():
        by_index, offset, why = _by_index(scene, boxes, http, layouts, rows, cols)
        if by_index is None:
            index = None
        else:
            called = np.zeros(len(row), bool)
            called[on] = by_index[at]
            index = _count(cells, valid & called, n_peaks)
    return Observation(scene.id, scene.when, scene.tile, _count(cells, valid, n_peaks), _count(cells, snow, n_peaks),
                       index, offset=offset, no_index=why)  # fmt: skip


def _path(data_dir, area, year):
    return os.path.join(str(data_dir), "snowcover", area, f"{year}.json")


def _doc(data_dir, area, year):
    try:
        with open(_path(data_dir, area, year), encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return None


def _observations(doc):
    if doc is None:
        return []
    shape = np.array(doc["cells"]).shape

    def counts(v):
        return np.zeros(shape, np.int32) if v is None else np.array(v, np.int32)

    return [
        Observation(s["id"], datetime.strptime(s["time"], TIME).replace(tzinfo=timezone.utc), s["tile"],
                    counts(s["valid"]), counts(s["snow"]), None if s.get("no_index") else counts(s["index"]),
                    offset=s.get("offset"), no_index=s.get("no_index"))
        for s in doc["scenes"]
    ]  # fmt: skip


def load_winter(data_dir, area, year):
    """The observations archived for an area's winter, oldest first; none if there is no file."""
    return _observations(_doc(data_dir, area, year))


def _stored(o):
    def counts(a):
        return a.tolist() if a is not None and a.any() else None

    scene = {"id": o.scene_id, "time": f"{o.when:{TIME}}", "tile": o.tile, "valid": counts(o.valid),
             "snow": counts(o.snow), "index": counts(o.index)}  # fmt: skip
    if o.offset is not None:
        scene["offset"] = o.offset
    return scene | {"no_index": o.no_index} if o.index is None else scene


def _save(data_dir, area, year, zones, observations):
    doc = {
        "notice": config.NOTICE,
        "source": SOURCE.format(year, year + 1),
        "area": area,
        "winter": year,
        "slugs": list(zones.slugs),
        "cells": zones.cells.tolist(),
        "scenes": [_stored(o) for o in sorted(observations, key=lambda o: (o.when, o.scene_id))],
    }
    write_atomic(_path(data_dir, area, year), json.dumps(doc, separators=(",", ":")) + "\n")


def _season(year, cfg, settings):
    month, day = (int(v) for v in settings.season_end.split("-"))
    return winter_bounds(year, cfg)[0], datetime(year + 1, month, day, tzinfo=timezone.utc)


def archive_winter(data_dir, area, year, cells, zones, http, cfg, settings, layouts):
    """Add every scene of a winter that is not archived yet, saving after each so a run that
    dies keeps what it read. Returns how many scenes were added, how many of those have no snow
    index, and how many were already there, missing from the bucket (tried again next time), on
    another grid, and in files that cannot be read."""
    doc = _doc(data_dir, area, year)
    if doc and (doc["slugs"], doc["cells"]) != (list(zones.slugs), zones.cells.tolist()):
        raise ValueError(
            f"{_path(data_dir, area, year)} was archived for other zones than today's tables; "
            "move it away to archive the winter again"
        )
    have = _observations(doc)
    known = {o.scene_id for o in have}
    bbox = (zones.lon.min() - MARGIN_DEG, zones.lat.min() - MARGIN_DEG,
            zones.lon.max() + MARGIN_DEG, zones.lat.max() + MARGIN_DEG)  # fmt: skip
    found, left_out = scenes.search(bbox, *_season(year, cfg, settings), http, settings)
    counts = {"added": 0, "present": 0, "missing": 0, "no_index": 0} | left_out
    boxes = area_boxes(cfg)
    for scene in found:
        if scene.id in known:
            counts["present"] += 1
            continue
        seen = observe(scene, cells, len(zones.slugs), http, settings, layouts, boxes)
        if seen.missing:
            counts["missing"] += 1
            continue
        have.append(seen)
        known.add(scene.id)
        _save(data_dir, area, year, zones, have)
        counts["added"] += 1
        counts["no_index"] += seen.index is None
    return counts
