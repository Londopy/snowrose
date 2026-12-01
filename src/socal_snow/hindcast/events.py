"""Documented avalanche and ice-fall incidents the model is checked against.

events.toml holds one [[event]] per incident. Everything in it has to be in its
sources: nothing is filled in from what the model would like to be true.
"""

import os
import tomllib
from dataclasses import dataclass
from datetime import date

import numpy as np
from socal_snowpack.grid import ASP_NAMES, BAND_EDGES_M, PROBLEMS

from .. import config

DEFAULT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "events.toml")
KINDS = ("avalanche", "ice")
OUTSIDE = "none"


@dataclass(frozen=True)
class Event:
    id: str
    kind: str
    date: date
    date_slack_days: int  # how many days either side the incident may really have been
    area: str  # a configured area, or "none" for a place the model does not cover
    peak: str | None
    aspects: tuple
    elev_m: tuple | None
    problem: str | None  # the avalanche problem, only when a source names it
    tested: bool
    why_not: str | None
    summary: str
    sources: tuple

    @property
    def level(self):
        """How finely the sources place the incident: a zone, a peak, or only an area."""
        if self.aspects or self.elev_m:
            return "zone"
        return "peak" if self.peak else "area"


def _check(raw, cfg):
    """The first problem with one raw event as (field, what is wrong), or None."""
    areas = config.area_names(cfg)
    area, peak, elev = raw.get("area"), raw.get("peak"), raw.get("elev_m")
    tested = raw.get("tested", True)
    checks = [
        ("kind", raw.get("kind") in KINDS, f"must be one of {KINDS}"),
        ("date", type(raw.get("date")) is date, "must be a date like 2017-01-26"),
        (
            "date_slack_days",
            type(raw.get("date_slack_days", 0)) is int and raw.get("date_slack_days", 0) >= 0,
            "must be a whole number of days, 0 or more",
        ),
        ("area", area in areas or area == OUTSIDE, f"must be one of {areas} or {OUTSIDE!r}"),
        ("area", area != OUTSIDE or not tested, "an incident outside every area has to be marked tested = false"),
        (
            "peak",
            peak is None or (area in areas and peak in [p[0] for p in config.area_peaks(cfg, area)]),
            f"is not a peak of area {area!r}",
        ),
        (
            "aspects",
            isinstance(raw.get("aspects", []), list) and set(raw.get("aspects", [])) <= set(ASP_NAMES),
            f"must be a list of names from {ASP_NAMES}",
        ),
        (
            "elev_m",
            elev is None
            or (
                isinstance(elev, list)
                and len(elev) == 2
                and all(type(v) in (int, float) for v in elev)
                and elev[0] < elev[1]
            ),
            "must be [low, high] in metres",
        ),
        ("tested", type(tested) is bool, "must be true or false"),
        (
            "problem",
            raw.get("problem") is None or (raw["problem"] in PROBLEMS and raw.get("kind") == "avalanche"),
            f"must be one of {PROBLEMS}, on an avalanche",
        ),
        ("why_not", tested or bool(raw.get("why_not")), "is needed when tested is false"),
        ("summary", bool(raw.get("summary")), "is missing"),
        (
            "sources",
            bool(raw.get("sources")) and all(str(s).startswith(("http://", "https://")) for s in raw["sources"]),
            "needs at least one URL, and nothing but URLs",
        ),
    ]
    return next(((field, problem) for field, ok, problem in checks if not ok), None)


def load_events(path=None, cfg=None):
    """Every event in an events file, checked. A bad one raises ValueError naming it and its field."""
    cfg = cfg or config.load_config()
    with open(path or DEFAULT, "rb") as f:
        raws = tomllib.load(f).get("event", [])
    events, seen = [], set()
    for raw in raws:
        ident = raw.get("id") or "(an event with no id)"
        if ident in seen:
            raise ValueError(f"event {ident!r} is in the file twice")
        seen.add(ident)
        bad = _check(raw, cfg)
        if bad:
            raise ValueError(f"event {ident!r}: {bad[0]} {bad[1]}")
        elev = raw.get("elev_m")
        events.append(Event(
            id=ident, kind=raw["kind"], date=raw["date"], date_slack_days=raw.get("date_slack_days", 0),
            area=raw["area"], peak=raw.get("peak"), aspects=tuple(raw.get("aspects", [])),
            elev_m=None if elev is None else (float(elev[0]), float(elev[1])), problem=raw.get("problem"),
            tested=raw.get("tested", True), why_not=raw.get("why_not"), summary=raw["summary"],
            sources=tuple(raw["sources"]),
        ))  # fmt: skip
    return events


def zone_mask(event, zones):
    """The zones an event could have happened in, shape (P, NB, 8): its peak (or every peak of the
    area), its aspects (or all), the bands its elevation range touches (or all), terrain only."""
    peaks = np.array([event.peak in (None, slug) for slug in zones.slugs])
    aspects = np.array([not event.aspects or name in event.aspects for name in ASP_NAMES])
    low, high = event.elev_m or (-np.inf, np.inf)
    bands = (BAND_EDGES_M[:-1] < high) & (BAND_EDGES_M[1:] > low)
    return peaks[:, None, None] & bands[None, :, None] & aspects[None, None, :] & (zones.cells > 0)
