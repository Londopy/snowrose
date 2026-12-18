"""Norway's forecast regions, and the model cells that stand for the mountains in each."""

import json
import math

import numpy as np

from . import dap

KM_PER_DEG = 111.2


def region_outlines(http, cfg):
    """Each region's outline by id, as (points, 2) latitudes and longitudes."""
    doc = json.loads(http.get(f"{cfg.norway.ratings_url}/Region/"))
    return {r["Id"]: np.array([[float(v) for v in p.split(",")] for p in r["Polygon"][0].split()]) for r in doc}


def grid(http, cfg):
    """Latitude, longitude and ground height of every cell of the weather model."""
    ny, nx = cfg.norway.grid_rows, cfg.norway.grid_columns
    url = cfg.norway.terrain_url
    every = ((0, ny - 1), (0, nx - 1))
    got = dap.read(http, url, {"longitude": every, "latitude": every, "ZS": (0, 0, *every)})
    return got["latitude"], got["longitude"], dap.unpack(got["ZS"][0, 0], *dap.packing(http, url, ["ZS"])["ZS"])


def inside(outline, lat, lon):
    """Whether each point is within the outline, by counting the edges crossed going east."""
    crossed = np.zeros(lat.shape, bool)
    for (lat1, lon1), (lat2, lon2) in zip(outline, np.roll(outline, -1, axis=0)):
        if lat1 == lat2:
            continue
        spans = (lat1 > lat) != (lat2 > lat)
        crossed ^= spans & (lon < lon1 + (lat - lat1) / (lat2 - lat1) * (lon2 - lon1))
    return crossed


def high_cells(outline, lat, lon, height, cfg):
    """The region's highest cells, taken from the top down and each at least apart_km from the
    ones before it: (row, column) pairs."""
    n = cfg.norway
    rows, cols = np.nonzero(inside(outline, lat, lon))
    order = np.argsort(-height[rows, cols], kind="stable")
    taken = []
    for r, c in zip(rows[order].tolist(), cols[order].tolist()):
        east = KM_PER_DEG * math.cos(math.radians(lat[r, c]))
        if all(math.hypot((lat[r, c] - lat[a, b]) * KM_PER_DEG, (lon[r, c] - lon[a, b]) * east) >= n.apart_km for a, b in taken):
            taken.append((r, c))
            if len(taken) == n.points:
                break
    return taken


def find_points(http, cfg, regions):
    """What data/norway.json holds: per region its id and cells with their place and height."""
    outlines = region_outlines(http, cfg)
    lat, lon, height = grid(http, cfg)
    out = {}
    for slug, number in regions.items():
        if number not in outlines:
            raise ValueError(f"the ratings service has no region {number} ({slug})")
        cells = high_cells(outlines[number], lat, lon, height, cfg)
        if not cells:
            raise ValueError(f"no model cell lies in region {number} ({slug})")
        out[slug] = {
            "region": number,
            "points": [
                {"row": r, "column": c, "lat": round(float(lat[r, c]), 4), "lon": round(float(lon[r, c]), 4),
                 "ground_m": round(float(height[r, c]), 1)}
                for r, c in cells
            ],
        }  # fmt: skip
    return out
