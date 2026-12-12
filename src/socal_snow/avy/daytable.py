"""A zone's archived weather as a table: one line per local day and treeline band."""

import os
import re
from dataclasses import fields
from datetime import datetime, timedelta, timezone

import numpy as np

from .. import points
from .labels import BANDS
from .weather import BandDay, zone_days

DAY_FILE = re.compile(r"\d{4}-\d{2}-\d{2}\.json")
VALUES = [f.name for f in fields(BandDay) if f.name not in ("day", "band")]


def bands(entry):
    """(name, height) of the bands a zone's terrain reaches, lowest first."""
    return [(b, float(entry["bands_m"][b])) for b in BANDS if entry["bands_m"][b] is not None]


def _span(data_dir, zone):
    folder = os.path.join(str(data_dir), "points", zone)
    names = sorted(n[:-5] for n in os.listdir(folder) if DAY_FILE.fullmatch(n)) if os.path.isdir(folder) else []
    if not names:
        raise ValueError(f"{folder} holds no archived days for {zone}; run: socal-snow avy-archive")
    first, last = (datetime.strptime(n, "%Y-%m-%d").replace(tzinfo=timezone.utc) for n in (names[0], names[-1]))
    return first, last + timedelta(days=1)


def _cell(value):
    # adding zero turns a rounded -0.0 into 0.0
    return f"{round(value, 2) + 0.0:.2f}" if isinstance(value, float) else str(value)


def table(data_dir, zone, ground_m, entry, cfg, params):
    """CSV text of every archived day of a zone at each of its bands."""
    reached = bands(entry)
    rows = points.load_rows(data_dir, zone, *_span(data_dir, zone))
    lines = [",".join(["date", "band", "height_m", *VALUES])]
    for d in zone_days(rows, ground_m, np.array([h for _, h in reached]), cfg, params, cfg.avy.day_start_h):
        name, height = reached[d.band]
        lines.append(",".join([d.day.isoformat(), name, f"{height:.0f}", *(_cell(getattr(d, v)) for v in VALUES)]))
    return "\n".join(lines) + "\n"
