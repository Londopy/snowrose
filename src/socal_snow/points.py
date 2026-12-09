"""The archive of what HRRR said at each peak, hour by hour.

One JSON file per area per UTC day. This archive, not the model state, is the
record everything else can be rebuilt from.
"""

import json
import os
import sys
from dataclasses import dataclass, replace
from datetime import datetime, timedelta

import eccodes
import numpy as np

from . import hrrr
from .config import NOTICE
from .files import write_atomic
from .times import format_time, parse_time

# archive field -> (HRRR key, offset added to the raw value)
SOURCES = {
    "t2m_c": ("t2m", -273.15),
    "z0c_m": ("z0c", 0.0),
    "rh0c_pct": ("rh0c", 0.0),
    "t700_c": ("t700", -273.15),
    "z700_m": ("z700", 0.0),
    "t500_c": ("t500", -273.15),
    "z500_m": ("z500", 0.0),
    "u700_ms": ("u700", 0.0),
    "v700_ms": ("v700", 0.0),
    "precip_mm": ("precip", 0.0),
    "cloud_pct": ("cloud", 0.0),
    "sw_wm2": ("sw", 0.0),
}
KEYS = [key for key, _ in SOURCES.values()]
# in cold air HRRR puts the freezing level under the ground, or leaves it out; forcing.py handles both
MAY_BE_MISSING = ("z0c_m", "rh0c_pct")


@dataclass(frozen=True)
class Row:
    """HRRR at each peak's cell. Instantaneous fields are at valid; precip_mm is the hour ending at valid."""

    valid: datetime
    cycle: datetime
    lead_h: int
    t2m_c: np.ndarray
    z0c_m: np.ndarray
    rh0c_pct: np.ndarray
    t700_c: np.ndarray
    z700_m: np.ndarray
    t500_c: np.ndarray
    z500_m: np.ndarray
    u700_ms: np.ndarray
    v700_ms: np.ndarray
    precip_mm: np.ndarray
    cloud_pct: np.ndarray
    sw_wm2: np.ndarray


def _complete(row):
    return not any(np.isnan(getattr(row, name)).any() for name in SOURCES if name not in MAY_BE_MISSING)


def _sources(valid, cfg, newest_cycle=None):
    """The (cycle, lead, file kind) that could hold a valid hour, shortest lead first.
    Cycles after newest_cycle have not run yet and are left out."""
    for lead in range(1, cfg.hrrr.max_long_lead_h + 1):
        cycle = valid - timedelta(hours=lead)
        if newest_cycle is not None and cycle > newest_cycle:
            continue
        if lead <= cfg.hrrr.max_lead_h or cycle.hour % 6 == 0:
            # the pressure-level file carries the same fields on the same grid, and the bucket
            # has it for hours in the older winters whose surface file is missing
            for kind in ("wrfsfc", "wrfprs"):
                yield cycle, lead, kind


def fetch_rows(valid, cells_by_area, north_by_area, http, cfg, newest_cycle=None):
    """A row per area for one valid hour, from the shortest-lead forecast that has every area's
    fields, or None. An HRRR field covers the whole country, so one download serves every area.
    north_by_area is how far the grid's up direction is turned from true north at each cell."""
    names = list(cells_by_area)
    cells = np.concatenate([cells_by_area[n] for n in names])
    north = np.concatenate([north_by_area[n] for n in names])
    sizes = np.array([len(cells_by_area[n]) for n in names])
    ends = np.cumsum(sizes)
    for cycle, lead, kind in _sources(valid, cfg, newest_cycle):
        try:
            raw = hrrr.read_points(cycle, lead, KEYS, cells, http, cfg, kind)
        except hrrr.NotPublished:
            continue
        except (LookupError, eccodes.CodesInternalError) as e:
            # a broken file never mends; the next cycle back usually has the hour
            print(f"skipping {hrrr.url(cfg.hrrr.base_url, cycle, lead, kind)}: {e}", file=sys.stderr)
            continue
        raw["u700"], raw["v700"] = hrrr.earth_winds(raw["u700"], raw["v700"], north)
        row = Row(valid, cycle, lead, **{name: raw[key] + offset for name, (key, offset) in SOURCES.items()})
        if _complete(row):
            return {
                n: replace(row, **{name: getattr(row, name)[lo:hi] for name in SOURCES})
                for n, lo, hi in zip(names, ends - sizes, ends)
            }
    return None


def fetch_row(valid, cells, grid_north, http, cfg, newest_cycle=None):
    """The row for one valid hour at one set of cells, or None."""
    rows = fetch_rows(valid, {"": cells}, {"": grid_north}, http, cfg, newest_cycle)
    return rows and rows[""]


def fill_gap(before, after):
    """Rows for the hours missing between two rows: the fields at the hour interpolated in time,
    no precipitation, and lead_h 0 with cycle equal to valid to mark them as made up."""
    hours = round((after.valid - before.valid) / timedelta(hours=1))
    rows = []
    for k in range(1, hours):
        w = k / hours
        arrays = {name: (1 - w) * getattr(before, name) + w * getattr(after, name) for name in SOURCES}
        arrays["precip_mm"] = np.zeros_like(before.precip_mm)
        valid = before.valid + timedelta(hours=k)
        rows.append(Row(valid, valid, 0, **arrays))
    return rows


def _day_path(data_dir, area, day):
    return os.path.join(str(data_dir), "points", area, f"{day:%Y-%m-%d}.json")


def _read_day(path):
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _to_json(row):
    out = {"cycle": format_time(row.cycle), "lead_h": row.lead_h}
    for name in SOURCES:
        out[name] = [None if np.isnan(v) else round(float(v), 2) for v in getattr(row, name)]
    return out


def _from_json(valid, d):
    arrays = {name: np.array([np.nan if v is None else v for v in d[name]], dtype=float) for name in SOURCES}
    return Row(parse_time(valid), parse_time(d["cycle"]), d["lead_h"], **arrays)


def rounded(row):
    """The row as the archive would hand it back."""
    return _from_json(format_time(row.valid), _to_json(row))


def append_row(data_dir, area, slugs, row):
    """Add a row to its day file and return it as archived (rounded). An hour already there
    is left as it was first written, and that first version is what comes back."""
    path = _day_path(data_dir, area, row.valid)
    doc = _read_day(path) or {"schema": 1, "notice": NOTICE, "area": area, "peaks": list(slugs), "hours": {}}
    if doc["peaks"] != list(slugs):
        raise ValueError(f"{path} was written for peaks {doc['peaks']}, not {list(slugs)}")
    key = format_time(row.valid)
    if key not in doc["hours"]:
        doc["hours"][key] = _to_json(row)
        head = {k: v for k, v in doc.items() if k != "hours"}
        # one hour per line, so a day's file grows by a line and diffs stay small
        lines = [f"{json.dumps(k)}: {json.dumps(doc['hours'][k])}" for k in sorted(doc["hours"])]
        write_atomic(path, json.dumps(head)[:-1] + ', "hours": {\n' + ",\n".join(lines) + "\n}}\n")
    return _from_json(key, doc["hours"][key])


def load_rows(data_dir, area, start, end):
    """Archived rows with start <= valid <= end, oldest first."""
    rows = []
    day = start.replace(hour=0, minute=0, second=0, microsecond=0)
    while day <= end:
        doc = _read_day(_day_path(data_dir, area, day))
        if doc:
            rows += [_from_json(k, v) for k, v in doc["hours"].items()]
        day += timedelta(days=1)
    return sorted((r for r in rows if start <= r.valid <= end), key=lambda r: r.valid)


def locate_cells(peaks, cycle, http, cfg):
    """For each peak tuple: its nearest HRRR cell, where that cell is and how high its ground is."""
    base = hrrr.url(cfg.hrrr.base_url, cycle, 1)
    rec = hrrr.find(hrrr.parse_idx(http.get(base + ".idx").decode()), "ground", 1)
    msg = http.get(base, rec.start, rec.end)
    ground, shape = hrrr.decode(msg)
    if list(shape) != list(cfg.hrrr.grid):
        raise hrrr.GridChanged(f"{base}: ground is on a {shape} grid, expected {tuple(cfg.hrrr.grid)}")
    lats, lons = hrrr.grid_latlon(msg)
    cells = hrrr.nearest_cells(msg, [(p[3], p[4]) for p in peaks])
    north = hrrr.grid_north_deg(lats, lons, shape[1], cells)
    return {
        p[0]: {
            "cell": int(c),
            "lat": round(float(lats[c]), 4),
            "lon": round(float(lons[c]), 4),
            "ground_m": round(float(ground[c]), 1),
            "grid_north_deg": round(float(n), 2),
        }
        for p, c, n in zip(peaks, cells, north)
    }


def save_cells(path, area, found):
    doc = {}
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            doc = json.load(f)
    doc[area] = found
    write_atomic(path, json.dumps(doc, indent=1, sort_keys=True) + "\n")


def load_cells(path, area, slugs):
    """Cell indices and ground heights for an area's peaks, in slug order."""
    with open(path, encoding="utf-8") as f:
        found = json.load(f).get(area, {})
    missing = [s for s in slugs if s not in found]
    if missing:
        raise ValueError(f"{path} has no HRRR cell for {missing} in area {area!r}; run: socal-snow cells --area {area}")
    return tuple(np.array([found[s][key] for s in slugs]) for key in ("cell", "ground_m", "grid_north_deg"))
