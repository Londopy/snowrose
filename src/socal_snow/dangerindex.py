"""A 1 to 5 index from the ensemble, for the record and the ten-winter test. No page shows it.

The level is read from the highest of the four problem indices in each member, and the one
kept is the member four fifths of the way up, so doubt raises it. Some weather forbids a 1
whatever the model says. Every number here is in config.toml under [index].
"""

from dataclasses import dataclass

import numpy as np
from socal_snowpack.grid import PROBLEMS

LABEL = "MODEL INDEX - simulated, not a forecast"


@dataclass(frozen=True)
class Recent:
    """What the floors need of the published run's last hours. Peaks first, then band, then aspect."""

    snow_mm: np.ndarray  # (H, P, NB) snowfall in each of the last snow_floor_h hours
    blown: np.ndarray  # (H, P, NB, 8) the hour had strong ridge wind and dry snow for it to move
    rain_on_snow: np.ndarray  # (P, NB, 8) in the newest hour
    warm_h: np.ndarray  # (P, NB) hours since the first hour above freezing after a storm; inf with none
    armed: np.ndarray  # (P, NB) a storm has come and the air has not been above freezing since


def start(peaks, cfg):
    """Recent before any hour: no snow, no wind, no storm."""
    h, bands = cfg.index.snow_floor_h, (peaks, 5)
    return Recent(np.zeros((h, *bands)), np.zeros((h, *bands, 8), bool), np.zeros((*bands, 8), bool),
                  np.full(bands, np.inf), np.zeros(bands, bool))  # fmt: skip


def _storm(snow_mm, cfg):
    return snow_mm.sum(axis=0) >= cfg.index.snow_floor_mm


def update(recent, forcing, out, state, cfg):
    """Recent an hour on, from the published run's forcing, outputs and state for that hour."""
    i = cfg.index
    snow = out.snow_mm[..., 0]
    snow_mm = np.concatenate([recent.snow_mm[1:], snow[None]])
    windy = (forcing.wind_ms >= i.wind_floor_ms) & (state.dry_mm >= i.wind_floor_dry_mm)
    rain = (forcing.precip_mm[..., 0] - snow >= i.rain_floor_mm)[..., None] & (out.swe_mm > 0)
    thaw = np.broadcast_to(forcing.t_c[..., 0] > 0, snow.shape)
    armed = recent.armed | _storm(snow_mm, cfg)
    return Recent(
        snow_mm=snow_mm,
        blown=np.concatenate([recent.blown[1:], windy[None]]),
        rain_on_snow=rain,
        warm_h=np.where(armed & thaw, 0.0, recent.warm_h + 1),
        armed=armed & ~thaw,
    )


def floors(recent, cfg):
    """Zones where the index may not read 1: new snow or a strong wind event in the last two
    days, rain on snow now, or the first day above freezing after a storm."""
    i = cfg.index
    band = _storm(recent.snow_mm, cfg) | (recent.warm_h < i.warm_floor_h)
    return band[..., None] | (recent.blown.sum(axis=0) >= i.wind_floor_hours) | recent.rain_on_snow


def members_level(out, cfg):
    """Each member's level, 1 to 5, in each zone, from its highest problem index."""
    top = np.maximum.reduce([getattr(out, key) for key in PROBLEMS])
    return 1 + sum((top >= line).astype(int) for line in cfg.index.lines)


def _nth(percent, members):
    """Which member, counted from 0 in rising order, stands at a percentile."""
    return -(-percent * members // 100) - 1


def ends(levels, cfg):
    """The levels of the members a fifth of the way in from the bottom and from the top."""
    ranked, up = np.sort(levels, axis=0), cfg.index.percentile
    return ranked[_nth(100 - up, len(levels))], ranked[_nth(up, len(levels))]


def index(levels, floored, stale, cfg):
    """The index in each zone, 0 where there is none: with stale weather, or with the members
    too far apart to name a level."""
    i = cfg.index
    if stale:
        return np.zeros(levels.shape[1:], int)
    low, high = ends(levels, cfg)
    shown = np.where(floored & (high == 1), 2, high)
    return np.where(high - low >= i.no_index_spread, 0, shown)
