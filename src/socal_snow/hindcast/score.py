"""Compare flags (the model's, or the storm baseline's) with documented incidents."""

from dataclasses import dataclass
from datetime import timedelta

import numpy as np
from socal_snowpack.grid import PROBLEMS

from .events import zone_mask

AROUND_DAYS = 2  # an outcome shows the value on the incident's day and at least this many days either side


@dataclass(frozen=True)
class Outcome:
    event: object
    level: str  # "zone", "peak" or "area": how finely the sources place the incident
    status: str  # "hit", "miss" or "untested"
    why: str | None  # for untested
    peaks: np.ndarray | None  # (P,) the peaks a flag could have been on to count
    peak_hit: bool | None
    zone_hit: bool | None  # only for zone-level incidents
    values: list  # the highest value in the incident's zones on each of the days around it; None off the record


@dataclass(frozen=True)
class Run:
    """One area over one winter, reduced to peak-days."""

    area: str
    slugs: list
    dates: list
    peak_flagged: np.ndarray  # (D, P)
    peak_snow: np.ndarray  # (D, P) enough snow somewhere on the peak for the model to raise a concern


@dataclass(frozen=True)
class Skill:
    events: int
    hits: int
    expected: float | None  # hits the same checks would score on dates picked at random from those with snow
    expected_any_date: float | None  # the same, from every winter date
    skill: float | None  # hits above expected, per incident
    skill_any_date: float | None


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


def _reach(event, cfg):
    return event.date_slack_days + cfg.hindcast.match_days


def _window(event, dates, cfg):
    return np.array([abs((d - event.date).days) <= _reach(event, cfg) for d in dates])


def untested(event, why):
    return Outcome(event, event.level, "untested", why, None, None, None, [])


def match(event, days, flag, values, zones, cfg):
    """Whether a flag array caught one incident. values is the quantity behind the flag (an
    index, or the ice flag), shown for the days around the incident."""
    if not event.tested:
        return untested(event, event.why_not)
    if event.date not in days.dates:
        return untested(event, "its date is outside the hindcast days")
    mask = zone_mask(event, zones)
    if not mask.any():
        return untested(event, "the model has no terrain at that place and elevation")
    window = _window(event, days.dates, cfg)
    peaks = mask.any(axis=(1, 2))
    terrain = zones.cells > 0
    peak_hit = bool((flag[window] & terrain & peaks[:, None, None]).any())
    zone_hit = bool((flag[window] & mask).any()) if event.level == "zone" else None
    by_date = dict(zip(days.dates, values))
    around = max(AROUND_DAYS, _reach(event, cfg))
    shown = [
        float(by_date[d][mask].max()) if d in by_date else None
        for d in (event.date + timedelta(days=k) for k in range(-around, around + 1))
    ]
    return Outcome(event, event.level, "hit" if peak_hit else "miss", None, peaks, peak_hit, zone_hit, shown)


def chance(outcome, runs, cfg):
    """How often an incident's own check, on the same peaks with the same window, is a hit on
    another date in its area: over dates with snow on those peaks, and over every date. A
    method that flags often scores well here too, which is what a hit has to be set against."""
    event = outcome.event
    reach = _reach(event, cfg)
    hit, snow = [np.zeros(0, bool)], [np.zeros(0, bool)]
    for run in runs:
        if run.area != event.area or len(run.dates) <= 2 * reach:
            continue
        flagged = run.peak_flagged[:, outcome.peaks].any(axis=1)
        hit.append(np.lib.stride_tricks.sliding_window_view(flagged, 2 * reach + 1).any(axis=1))
        snow.append(run.peak_snow[reach : len(flagged) - reach][:, outcome.peaks].any(axis=1))
    hit, snow = np.concatenate(hit), np.concatenate(snow)
    return (float(hit[snow].mean()) if snow.any() else 0.0), (float(hit.mean()) if len(hit) else 0.0)


def skill(outcomes, runs, cfg):
    """Hits set against the hits the same checks would score on random dates."""
    tested = [o for o in outcomes if o.status != "untested"]
    hits = sum(o.status == "hit" for o in tested)
    if not tested:
        return Skill(0, 0, None, None, None, None)
    chances = [chance(o, runs, cfg) for o in tested]
    expected, expected_any = (sum(c[k] for c in chances) for k in (0, 1))
    n = len(tested)
    return Skill(n, hits, expected, expected_any, (hits - expected) / n, (hits - expected_any) / n)
