"""Daily calls for the SoCal areas against the avalanches on record there.

A call is for a whole area: these tables have no peaks or aspects, so any band calling is enough."""

from datetime import timedelta

import numpy as np

from ..hindcast.score import Outcome, Run, skill, untested
from . import features, stormrule
from .daytable import series, winter_of
from .score import CONSIDERABLE, middle_level


def storm_flags(tables, cfg):
    """{area: {day: whether the storm rule flags any band}} over the days with weather."""
    out = {}
    for area, text in tables.items():
        days = out.setdefault(area, {})
        for s in series(text).values():
            has_weather = np.isfinite(s.values["snow_mm"])
            for day, on, known in zip(s.days(), stormrule.flags(s, cfg), has_weather):
                if known:
                    days[day] = days.get(day, False) or bool(on)
    return out


def model_flags(tables, forest, cfg):
    """{area: {day: whether the model gives any band Considerable or more}} over the days it can read."""
    out = {}
    for area, text in tables.items():
        days = out.setdefault(area, {})
        keys, x = features.build(text, cfg, forest.names)
        for (day, _), level in zip(keys, middle_level(forest.shares(x), forest.classes) if keys else ()):
            days[day] = days.get(day, False) or bool(level >= CONSIDERABLE)
    return out


def _runs(flags, cfg, snow):
    runs = []
    for area, by_day in flags.items():
        winters = {}
        for day in sorted(by_day):
            winters.setdefault(winter_of(day, cfg), []).append(day)
        for days in winters.values():
            called = np.array([[by_day[d]] for d in days])
            there = np.array([[snow is None or snow[area][d]] for d in days])
            runs.append(Run(area, [area], days, called, there))
    return runs


def _match(event, flags, cfg):
    by_day = flags.get(event.area, {})
    if not event.tested or event.date not in by_day:
        return untested(event, event.why_not or f"no weather for {event.area} on that date")
    reach = event.date_slack_days + cfg.hindcast.match_days
    hit = any(by_day.get(event.date + timedelta(days=k), False) for k in range(-reach, reach + 1))
    return Outcome(event, "area", "hit" if hit else "miss", None, np.array([True]), hit, None, [])


def score(flags, events, cfg, snow=None):
    """Each avalanche's outcome, and the hits set against what the same looks would score on
    other dates: any in winter, and those with snow on the ground. snow says which those are by
    area and day; without it the two are the same number."""
    outcomes = [_match(e, flags, cfg) for e in events if e.kind == "avalanche"]
    return outcomes, skill(outcomes, _runs(flags, cfg, snow), cfg)
