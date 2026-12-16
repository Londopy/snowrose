"""A zone's archived weather as a table: one line per local day and treeline band."""

import csv
import io
import os
import re
from dataclasses import dataclass, fields
from datetime import date, datetime, timedelta, timezone

import numpy as np

from .. import points
from .labels import BANDS
from .weather import BandDay, zone_days

DAY_FILE = re.compile(r"\d{4}-\d{2}-\d{2}\.json")
VALUES = [f.name for f in fields(BandDay) if f.name not in ("day", "band")]
FULL_DAY_H = 24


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
    return text(zone_days(rows, ground_m, np.array([h for _, h in reached]), cfg, params, cfg.avy.day_start_h), reached)


def text(days, reached):
    """Days from weather.days as CSV; reached is what bands gives."""
    lines = [",".join(["date", "band", "height_m", *VALUES])]
    for d in days:
        name, height = reached[d.band]
        lines.append(",".join([d.day.isoformat(), name, f"{height:.0f}", *(_cell(getattr(d, v)) for v in VALUES)]))
    return "\n".join(lines) + "\n"


@dataclass(frozen=True)
class Series:
    """One band's table as arrays over an unbroken run of days. A day that is missing or short of
    24 hours is nan in every column, summers included."""

    start: date
    values: dict

    def days(self):
        return [self.start + timedelta(days=k) for k in range(len(self.values["hours"]))]


def winter_of(day, cfg):
    """The year a day's winter started in."""
    month, first = map(int, cfg.hindcast.winter_start.split("-"))
    return day.year if (day.month, day.day) >= (month, first) else day.year - 1


def series(text):
    """A table's bands by name, in the order they first appear."""
    by_band = {}
    for line in csv.DictReader(io.StringIO(text)):
        by_band.setdefault(line["band"], {})[date.fromisoformat(line["date"])] = line
    out = {}
    for band, lines in by_band.items():
        start = min(lines)
        values = {v: np.full((max(lines) - start).days + 1, np.nan) for v in VALUES}
        for day, line in lines.items():
            if int(line["hours"]) >= FULL_DAY_H:
                for v in VALUES:
                    values[v][(day - start).days] = float(line[v])
        out[band] = Series(start, values)
    return out
