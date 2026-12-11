"""Twenty runs of the model beside the published one, each given slightly different weather.

Member 0 is the published run. The others say how far the outputs move when the snow level,
the precipitation and the wind are wrong by about as much as a forecast usually is. Every
number that sets how much is in config.toml under [ensemble].
"""

import dataclasses
import math
from datetime import UTC, datetime, timedelta

import numpy as np
from socal_snowpack.step import step

from .forcing import build_forcing

EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
DAY = timedelta(days=1)


def _draw(day, cfg):
    return np.random.default_rng([cfg.ensemble.seed, day]).standard_normal((3, cfg.ensemble.members))


def noise(valid, cfg):
    """Each member's error at an hour, in standard deviations: rows snow level, precipitation, wind.

    It depends on the hour alone, so a replay gives the same members, and it is the same at every
    peak, because a wrong snow level is wrong across the range. It turns from one UTC day's draw
    to the next along a quarter circle, which keeps a spread of one all day. Member 0 has none.
    """
    day, part = divmod(valid - EPOCH, DAY)
    turn = part / DAY * math.pi / 2
    z = math.cos(turn) * _draw(day, cfg) + math.sin(turn) * _draw(day + 1, cfg)
    z[:, 0] = 0.0
    return z


def perturb(forcing, valid, cfg, lead_h=0):
    """The hour's forcing for every member, members on a new first axis. lead_h is how far
    ahead of its HRRR cycle the hour is; the spreads grow with it."""
    e = cfg.ensemble
    grow = 1 + lead_h / e.lead_doubles_h
    level, precip, wind = (z[:, None, None, None] for z in noise(valid, cfg) * grow)
    lift_m = cfg.forcing.snow_level_sd_m * level
    members = np.arange(e.members)[:, None, None, None]
    return dataclasses.replace(
        forcing,
        t_c=forcing.t_c + lift_m / 1000.0 * e.temp_c_per_km,
        snow_level_m=forcing.snow_level_m + lift_m,
        # the members carry the snow level's spread themselves; member 0 keeps the published run's
        snow_level_sd_m=np.where(members == 0, forcing.snow_level_sd_m, 0.0),
        # less its mean, so the members' precipitation averages the forecast's
        precip_mm=forcing.precip_mm * np.exp(e.precip_sd * precip - np.where(members == 0, 0.0, (e.precip_sd * grow) ** 2 / 2)),
        wind_ms=forcing.wind_ms * np.exp(e.wind_sd * wind),
    )


def advance(state, prev, row, zones, ground_m, cfg, params, lead_h=0):
    """Step every member through the hour from prev to row, as run.advance steps the one."""
    forcing = perturb(build_forcing(prev, row, ground_m, float(np.mean(zones.lon)), cfg), row.valid, cfg, lead_h)
    state, out = step(state, forcing, params, zones.horizon)
    return state, forcing, out
