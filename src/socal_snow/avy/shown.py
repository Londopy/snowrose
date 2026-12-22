"""The level to show for a band and day, from every member's own.

The rules are the danger index's: the member four fifths of the way up sets the level, some
weather forbids a 1, and members too far apart give none. Bare ground gives none either."""

from dataclasses import dataclass
from datetime import date

import numpy as np

from .. import dangerindex
from . import features, snowstore, stormrule
from .daytable import series
from .score import middle_level

WEEK = 7


@dataclass(frozen=True)
class Call:
    day: date
    band: str
    level: int  # 0 for none
    low: int  # the levels a fifth of the way in from each end of the members
    high: int
    first: int  # what the weather as it stands gives, before any floor
    why: str | None  # why there is no level: "bare" or "spread"


def model(forest):
    """Levels from a trained forest."""

    def levels(text, keys, cfg):
        found, x = features.build(text, cfg, forest.names)
        return dict(zip(found, middle_level(forest.shares(x), forest.classes))) if found else {}

    return levels


def storm(pairs):
    """Levels from the storm rule: a band's first for a quiet day, its second for a flagged one."""

    def levels(text, keys, cfg):
        out = {}
        for band, s in series(text).items():
            if band not in pairs:
                raise ValueError(f"the storm rule has no levels for the {band} treeline band")
            quiet, on = pairs[band]
            out |= {(d, band): on if flagged else quiet for d, flagged in zip(s.days(), stormrule.flags(s, cfg))}
        return {k: out[k] for k in keys if k in out}

    return levels


def _sum(v, n):
    """The sum of each day and the n - 1 before it, a missing day counting as nothing."""
    v = np.concatenate([np.zeros(n - 1), np.nan_to_num(v)])
    return np.lib.stride_tricks.sliding_window_view(v, n).sum(axis=1)


def _floored(s, cfg):
    """The days a band may not read 1: the index's floors, as far as a day's totals carry them."""
    i, v = cfg.index, s.values
    window = i.snow_floor_h // 24
    storm = _sum(v["snow_mm"], window) >= i.snow_floor_mm
    blown = (v["wind_max_ms"] >= i.wind_floor_ms) & (_sum(v["snow_mm"], WEEK) >= i.wind_floor_dry_mm)
    windy = _sum(blown, window) > 0
    rain = v["rain_mm"] >= i.rain_floor_mm
    first_thaw, waiting = np.zeros(len(storm), bool), False
    for k, thaw in enumerate(v["thaw_h"] > 0):
        waiting |= bool(storm[k])
        first_thaw[k] = waiting and thaw
        waiting &= not thaw
    return storm | windy | rain | first_thaw


def area(tables, levels, cfg):
    """A Call for every band and day that can be read, from the members' daily tables."""
    if len(tables) != cfg.ensemble.members:
        raise ValueError(f"{len(tables)} members' tables, not the {cfg.ensemble.members} in the settings")
    keys, _ = features.build(tables[0], cfg, ("snow_1d",))
    each = [levels(text, keys, cfg) for text in tables]
    for m, found in enumerate(each):
        gone = [k for k in keys if k not in found]
        if gone:
            raise ValueError(f"member {m} has no level for {gone[0][0]}, {gone[0][1]} treeline")
    if not keys:
        return []
    floored, bare = {}, {}
    for band, s in series(tables[0]).items():
        floored |= {(d, band): on for d, on in zip(s.days(), _floored(s, cfg))}
        bare |= {(d, band): there < cfg.avy.bare_mm for d, there in zip(s.days(), snowstore.on_ground(s, cfg))}
    all_levels = np.array([[found[k] for k in keys] for found in each])
    index = dangerindex.index(all_levels, np.array([floored[k] for k in keys]), False, cfg)
    low, high = dangerindex.ends(all_levels, cfg)
    return [
        Call(*k, level=0 if bare[k] else int(index[n]), low=int(low[n]), high=int(high[n]), first=int(all_levels[0, n]),
             why="bare" if bare[k] else "spread" if index[n] == 0 else None)
        for n, k in enumerate(keys)
    ]  # fmt: skip
