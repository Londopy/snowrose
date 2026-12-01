"""Compare flags (the model's, or the storm baseline's) with documented incidents."""

from dataclasses import dataclass
from datetime import timedelta

import numpy as np
from socal_snowpack.grid import PROBLEMS

from .events import zone_mask

AROUND_DAYS = 2  # an outcome shows the value on the incident's day and this many days either side


@dataclass(frozen=True)
class Outcome:
    event: object
    level: str  # "zone", "peak" or "area": how finely the sources place the incident
    status: str  # "hit", "miss" or "untested"
    why: str | None  # for untested
    peak_hit: bool | None
    zone_hit: bool | None  # only for zone-level incidents
    values: list  # the highest value in the incident's zones on each of the days around it; None off the record


@dataclass(frozen=True)
class Run:
    """One area over one winter, reduced to which peak-days were flagged."""

    area: str
    slugs: list
    dates: list
    peak_flagged: np.ndarray  # (D, P)


@dataclass(frozen=True)
class Skill:
    events: int
    hits: int
    event_days: int  # peak-days inside an incident's window
    flagged_quiet_days: int
    quiet_days: int
    pod: float | None  # share of incidents flagged
    pofd: float | None  # share of quiet peak-days flagged
    tss: float | None  # pod - pofd


def model_flags(days, params):
    """Where the model raised each concern: an index at its elevated line, or an ice morning."""
    flags = {k: days.index[k] >= params.levels.considerable for k in (*PROBLEMS, "any")}
    flags["ice"] = days.ice
    return flags


def baseline_flags(days, cfg):
    """The storm baseline: enough new snow at a peak and band within a few days flags every
    aspect there that day and for some days after."""
    h = cfg.hindcast
    snow = days.snowfall_mm
    recent = sum(
        np.roll(snow, k, axis=0) * (np.arange(len(snow)) >= k)[:, None, None] for k in range(h.baseline_window_days)
    )
    storm = recent >= h.baseline_storm_mm
    flagged = np.zeros_like(storm)
    for k in range(h.baseline_flag_days + 1):
        flagged[k:] |= storm[: len(storm) - k]
    return np.repeat(flagged[..., None], 8, axis=-1)


def _window(event, dates, cfg):
    reach = event.date_slack_days + cfg.hindcast.match_days
    return np.array([abs((d - event.date).days) <= reach for d in dates])


def match(event, days, flag, values, zones, cfg):
    """Whether a flag array caught one incident. values is the quantity behind the flag (an
    index, or the ice flag), shown for the days around the incident."""

    def untested(why):
        return Outcome(event, event.level, "untested", why, None, None, [])

    if not event.tested:
        return untested(event.why_not)
    if event.date not in days.dates:
        return untested("its date is outside the hindcast days")
    mask = zone_mask(event, zones)
    if not mask.any():
        return untested("the model has no terrain at that place and elevation")
    window = _window(event, days.dates, cfg)
    peaks = mask.any(axis=(1, 2))
    terrain = zones.cells > 0
    peak_hit = bool((flag[window] & terrain & peaks[:, None, None]).any())
    zone_hit = bool((flag[window] & mask).any()) if event.level == "zone" else None
    by_date = dict(zip(days.dates, values))
    around = [event.date + timedelta(days=k) for k in range(-AROUND_DAYS, AROUND_DAYS + 1)]
    shown = [float(by_date[d][mask].max()) if d in by_date else None for d in around]
    return Outcome(event, event.level, "hit" if peak_hit else "miss", None, peak_hit, zone_hit, shown)


def _event_days(outcomes, run, cfg):
    """(D, P) mask of the peak-days inside a tested incident's window in this run."""
    inside = np.zeros(run.peak_flagged.shape, bool)
    for o in outcomes:
        e = o.event
        if o.status == "untested" or e.area != run.area or e.date not in run.dates:
            continue
        peaks = np.array([e.peak in (None, slug) for slug in run.slugs])
        inside |= _window(e, run.dates, cfg)[:, None] & peaks[None, :]
    return inside


def skill(outcomes, runs, cfg):
    """Hit rate against how often quiet peak-days were flagged, over every run."""
    tested = [o for o in outcomes if o.status != "untested"]
    hits = sum(o.status == "hit" for o in tested)
    event_days = flagged_quiet = quiet = 0
    for run in runs:
        inside = _event_days(tested, run, cfg)
        event_days += int(inside.sum())
        quiet += int((~inside).sum())
        flagged_quiet += int((run.peak_flagged & ~inside).sum())
    pod = hits / len(tested) if tested else None
    pofd = flagged_quiet / quiet if quiet else None
    tss = None if pod is None or pofd is None else pod - pofd
    return Skill(len(tested), hits, event_days, flagged_quiet, quiet, pod, pofd, tss)
