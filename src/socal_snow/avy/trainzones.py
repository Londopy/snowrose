"""The forecast zones the model learns from, and the points that stand for each."""

import os
import tomllib
from dataclasses import dataclass

DEFAULT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "zones.toml")
# roughly the ground HRRR covers
LAT_RANGE = (21.0, 53.0)
LON_RANGE = (-135.0, -60.0)


@dataclass(frozen=True)
class Point:
    slug: str
    name: str
    lat: float
    lon: float


@dataclass(frozen=True)
class Zone:
    slug: str
    center: str
    name: str
    points: tuple


def _point(zone, entry):
    if len(entry) != 4:
        raise ValueError(f"zone {zone}: point {entry[0] if entry else entry!r} needs slug, name, latitude, longitude")
    slug, name, lat, lon = entry
    if not LAT_RANGE[0] <= lat <= LAT_RANGE[1]:
        raise ValueError(f"zone {zone}: point {slug} has latitude {lat}, outside {LAT_RANGE}")
    if not LON_RANGE[0] <= lon <= LON_RANGE[1]:
        raise ValueError(f"zone {zone}: point {slug} has longitude {lon}, outside {LON_RANGE}")
    return Point(slug, name, float(lat), float(lon))


def load_zones(path=None):
    """Zones by slug, in file order."""
    with open(path or DEFAULT, "rb") as f:
        doc = tomllib.load(f)
    zones = {}
    seen = set()
    for slug, entry in doc.items():
        for key in ("center", "name", "points"):
            if key not in entry:
                raise ValueError(f"zone {slug}: no {key}")
        if not entry["points"]:
            raise ValueError(f"zone {slug}: no points")
        points = tuple(_point(slug, p) for p in entry["points"])
        for p in points:
            if p.slug in seen:
                raise ValueError(f"zone {slug}: point {p.slug} is listed twice")
            seen.add(p.slug)
        zones[slug] = Zone(slug, entry["center"], entry["name"], points)
    return zones


def peak_tuples(zone):
    """A zone's points in the shape points.locate_cells reads: slug, name, area, lat, lon, listed height."""
    return [(p.slug, p.name, zone.slug, p.lat, p.lon, None) for p in zone.points]
