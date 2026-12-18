"""Read single HRRR fields at a few grid cells from NOAA's open bucket.

Each forecast file has an .idx listing where every field starts, so a field is
one HTTP range request of a megabyte or two instead of the whole file.
"""

import http.client
import time
import urllib.error
import urllib.request
from collections import namedtuple
from concurrent.futures import ThreadPoolExecutor

import eccodes
import numpy as np

FIELDS = {
    "t2m": ("TMP", "2 m above ground"),
    "z0c": ("HGT", "0C isotherm"),
    "rh0c": ("RH", "0C isotherm"),
    "t700": ("TMP", "700 mb"),
    "z700": ("HGT", "700 mb"),
    "u700": ("UGRD", "700 mb"),
    "v700": ("VGRD", "700 mb"),
    "t500": ("TMP", "500 mb"),
    "z500": ("HGT", "500 mb"),
    "precip": ("APCP", "surface"),
    "cloud": ("TCDC", "entire atmosphere"),
    "sw": ("DSWRF", "surface"),
    "ground": ("HGT", "surface"),
}
MISSING = 9.999e20

Record = namedtuple("Record", "start end name level period")


class NotPublished(Exception):
    """The bucket has no such file (yet)."""


class GridChanged(Exception):
    """A field is on a different grid from the one the stored cell indices belong to."""


def parse_idx(text):
    rows = [line.split(":") for line in text.splitlines() if line.strip()]
    starts = [int(r[1]) for r in rows]
    ends = [s - 1 for s in starts[1:]] + [None]
    return [Record(s, e, r[3], r[4], r[5]) for s, e, r in zip(starts, ends, rows)]


def find(records, key, fhour):
    """The record for one of FIELDS in a file at forecast hour fhour."""
    name, level = FIELDS[key]
    # files past hour 1 also carry the run-total precip; only the last hour's is wanted
    period = f"{fhour - 1}-{fhour} hour acc fcst" if key == "precip" else None
    for r in records:
        if r.name == name and r.level == level and period in (None, r.period):
            return r
    raise LookupError(f"no {key} ({name}, {level}) in the file's index")


def url(base, cycle, fhour, kind="wrfsfc"):
    """Where a forecast file is. kind is the product: wrfsfc (surface) or wrfprs (pressure levels)."""
    return f"{base}/hrrr.{cycle:%Y%m%d}/conus/hrrr.t{cycle:%H}z.{kind}f{fhour:02d}.grib2"


class Http:
    """GET with a timeout, retrying what is worth retrying."""

    def __init__(self, timeout_s, retries, sleep=time.sleep, retry_missing=False):
        self.timeout_s = timeout_s
        self.retries = retries
        self.sleep = sleep
        # for a server that now and then answers 404 for a file it has
        self.retry_missing = retry_missing

    def get(self, url, start=None, end=None):
        req = urllib.request.Request(url)
        if start is not None:
            req.add_header("Range", f"bytes={start}-{'' if end is None else end}")
        want = None if start is None or end is None else end - start + 1
        for attempt in range(self.retries):
            try:
                with urllib.request.urlopen(req, timeout=self.timeout_s) as r:
                    body = r.read()
            except urllib.error.HTTPError as e:
                again = e.code >= 500 or (e.code == 404 and self.retry_missing)
                # 416: the object is shorter than its index says, so it is not all there
                if e.code in (404, 416) and not again:
                    raise NotPublished(url) from None
                if not again:
                    raise OSError(f"{url}: HTTP {e.code}") from None
                problem = f"HTTP {e.code}"
            except (OSError, http.client.HTTPException) as e:
                problem = str(e) or type(e).__name__
            else:
                if want is None or len(body) == want:
                    return body
                problem = f"got {len(body)} of {want} bytes"
            if attempt + 1 < self.retries:
                self.sleep(2**attempt)
        raise OSError(f"{url}: {problem}, after {self.retries} tries")


def decode(msg):
    """A GRIB message's values as a flat array (missing cells NaN) and its (Ny, Nx)."""
    h = eccodes.codes_new_from_message(msg)
    try:
        eccodes.codes_set(h, "missingValue", MISSING)
        values = eccodes.codes_get_values(h)
        shape = (eccodes.codes_get(h, "Nj"), eccodes.codes_get(h, "Ni"))
    finally:
        eccodes.codes_release(h)
    return np.where(values == MISSING, np.nan, values), shape


def grid_latlon(msg):
    """Latitude and longitude (-180 to 180) of every grid point of a message, flat."""
    h = eccodes.codes_new_from_message(msg)
    try:
        lats = eccodes.codes_get_array(h, "latitudes")
        lons = eccodes.codes_get_array(h, "longitudes")
    finally:
        eccodes.codes_release(h)
    return lats, np.where(lons > 180, lons - 360, lons)


def grid_north_deg(lats, lons, ni, cells):
    """Bearing (degrees clockwise from true north) of the grid's +y axis at each cell.
    HRRR winds are grid-relative, so this is how far they are turned from true."""
    up = cells + ni
    dlat = lats[up] - lats[cells]
    dlon = (lons[up] - lons[cells]) * np.cos(np.radians(lats[cells]))
    return np.degrees(np.arctan2(dlon, dlat))


def earth_winds(u, v, grid_north_deg):
    """Grid-relative wind components turned to east and north."""
    a = np.radians(grid_north_deg)
    return u * np.cos(a) + v * np.sin(a), v * np.cos(a) - u * np.sin(a)


def nearest_cells(msg, points):
    """Flat index of the grid point nearest each (lat, lon), using the grid of any message."""
    lats, lons = grid_latlon(msg)
    return np.array(
        [np.argmin((lats - lat) ** 2 + ((lons - lon) * np.cos(np.radians(lat))) ** 2) for lat, lon in points]
    )


def read_points(cycle, fhour, keys, cells, http, cfg, kind="wrfsfc"):
    """Values of the named fields at the given flat cell indices, in the file's own units."""
    base = url(cfg.hrrr.base_url, cycle, fhour, kind)
    index = parse_idx(http.get(base + ".idx").decode())
    records = [find(index, key, fhour) for key in keys]
    # the fields are separate range requests, and the wait is all network
    with ThreadPoolExecutor(max_workers=cfg.hrrr.parallel) as pool:
        messages = list(pool.map(lambda r: http.get(base, r.start, r.end), records))
    out = {}
    for key, msg in zip(keys, messages):
        values, shape = decode(msg)
        if list(shape) != list(cfg.hrrr.grid):
            raise GridChanged(f"{base}: {key} is on a {shape} grid, expected {tuple(cfg.hrrr.grid)}")
        out[key] = values[cells]
    return out
