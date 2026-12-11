"""Run the model over an archived stretch of hours and reduce the result to local days."""

from dataclasses import dataclass
from datetime import timedelta

import numpy as np
from socal_snowpack.grid import PROBLEMS
from socal_snowpack.state import empty_state
from socal_snowpack.step import ICE

from ..run import advance
from ..times import format_time

HOUR = timedelta(hours=1)


@dataclass(frozen=True)
class Series:
    """The model hour by hour. valid[i] is the end of hour i; zone arrays are (H, P, NB, 8)."""

    valid: list
    storm: np.ndarray
    wind: np.ndarray
    wet: np.ndarray
    persistent: np.ndarray
    swe_mm: np.ndarray
    snow_mm: np.ndarray
    surface: np.ndarray
    snow_level_m: np.ndarray  # (H, P)
    precip_mm: np.ndarray  # (H, P)
    filled: np.ndarray  # (H,) the hour's weather was interpolated, not from HRRR


@dataclass(frozen=True)
class Days:
    """The model day by day, in local days. Zone arrays are (D, P, NB, 8)."""

    dates: list
    index: dict  # the four problems and "any": the day's highest hourly value
    ice: np.ndarray  # the zone read as ice through the morning
    snowfall_mm: np.ndarray  # (D, P, NB)
    swe_mm: np.ndarray  # at the day's last hour
    filled_hours: np.ndarray  # (D,)


def replay(rows, zones, ground_m, cfg, params):
    """Step the model from an empty snowpack through consecutive archive rows."""
    hours, peaks = len(rows) - 1, len(zones.slugs)
    zone = {k: np.zeros((hours, peaks) + zones.cells.shape[1:], np.float32) for k in (*PROBLEMS, "swe_mm", "snow_mm")}
    surface = np.zeros((hours, peaks) + zones.cells.shape[1:], np.int8)
    snow_level, precip = np.zeros((hours, peaks), np.float32), np.zeros((hours, peaks), np.float32)
    state = empty_state((peaks,), params)
    for i, (prev, row) in enumerate(zip(rows, rows[1:])):
        if row.valid != prev.valid + HOUR:
            raise ValueError(f"the rows to replay have no hour {format_time(prev.valid + HOUR)}")
        state, forcing, out = advance(state, prev, row, zones, ground_m, cfg, params)
        for k in zone:
            zone[k][i] = getattr(out, k)
        surface[i] = out.surface
        snow_level[i], precip[i] = forcing.snow_level_m[:, 0, 0], forcing.precip_mm[:, 0, 0]
    return Series(
        valid=[r.valid for r in rows[1:]],
        surface=surface,
        snow_level_m=snow_level,
        precip_mm=precip,
        filled=np.array([r.lead_h == 0 for r in rows[1:]], bool),
        **zone,
    )


def whole_days(valid, cfg):
    """The whole local days in a run of hours ending at valid: their dates, and a function that
    cuts an hourly array into (D, 24, ...). An hour belongs to the day its first minute falls in."""
    starts = [v - HOUR + timedelta(hours=cfg.hindcast.utc_offset_h) for v in valid]
    first = next((i for i, t in enumerate(starts) if t.hour == 0), len(starts))
    n = (len(starts) - first) // 24

    def by_day(a):
        return a[first : first + 24 * n].reshape((n, 24) + a.shape[1:])

    return [starts[first + 24 * d].date() for d in range(n)], by_day


def daily(series, cfg):
    """Whole local days only."""
    h = cfg.hindcast
    dates, by_day = whole_days(series.valid, cfg)
    index = {k: by_day(getattr(series, k)).max(axis=1) for k in PROBLEMS}
    index["any"] = np.maximum.reduce([index[k] for k in PROBLEMS])
    morning = by_day(series.surface)[:, h.ice_from_h : h.ice_to_h] == ICE
    return Days(
        dates=dates,
        index=index,
        ice=morning.sum(axis=1) >= h.ice_min_hours,
        snowfall_mm=by_day(series.snow_mm).sum(axis=1)[..., 0],
        swe_mm=by_day(series.swe_mm)[:, -1],
        filled_hours=by_day(series.filled).sum(axis=1),
    )
