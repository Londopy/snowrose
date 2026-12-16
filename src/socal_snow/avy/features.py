"""What the model is shown for a zone, day and band, worked out from the daily table.

Nothing here names the zone, its heights or the date: the model has to work in a range it has
never seen, and a name would let it learn the range instead of the weather."""

import numpy as np

from .daytable import series
from .labels import BANDS

DAYS_BEHIND = 3  # whole days a row needs before it
NAMES = (
    "band",
    "snow_1d",
    "snow_2d",
    "snow_3d",
    "snow_7d",
    "rain_1d",
    "rain_3d",
    "rain_on_new",
    "t_min",
    "t_max",
    "t_mean",
    "t_swing",
    "t_change",
    "thaw_1d",
    "thaw_3d",
    "wind_mean",
    "wind_max",
    "wind_u",
    "wind_v",
    "drift_3d",
    "cloud",
    "sun",
    "dry_days",
    "season_snow",
)


def _total(v, n):
    """The sum of each day and the n - 1 before it; nan when any of them is."""
    return np.lib.stride_tricks.sliding_window_view(np.concatenate([np.full(n - 1, np.nan), v]), n).sum(axis=1)


def _yesterday(v):
    return np.concatenate([[np.nan], v[:-1]])


def _since_winter_began(days, snow, cfg):
    """Per day: snow over 7 days, snow so far this winter and days since it last snowed enough."""
    month, day = map(int, cfg.hindcast.winter_start.split("-"))
    week, season, dry = np.zeros((3, len(days)))
    fell, since = [], cfg.avy.dry_days_max
    for k, d in enumerate(days):
        if (d.month, d.day) == (month, day):
            fell, since = [], cfg.avy.dry_days_max
        fell.append(snow[k])
        since = 0 if snow[k] >= cfg.avy.new_snow_mm else min(since + 1, cfg.avy.dry_days_max)
        week[k], season[k], dry[k] = np.nansum(fell[-7:]), np.nansum(fell), since
    return week, season, dry


def _band_columns(band, s, cfg):
    v = s.values
    snow, rain, mean = v["snow_mm"], v["rain_mm"], v["t_mean_c"]
    week, season, dry = _since_winter_began(s.days(), snow, cfg)
    found_snow = _yesterday(_total(snow, 3)) >= cfg.avy.new_snow_mm
    return {
        "band": np.full(len(snow), float(BANDS.index(band))),
        "snow_1d": snow,
        "snow_2d": _total(snow, 2),
        "snow_3d": _total(snow, 3),
        "snow_7d": week,
        "rain_1d": rain,
        "rain_3d": _total(rain, 3),
        "rain_on_new": np.where(found_snow, rain, 0.0),
        "t_min": v["t_min_c"],
        "t_max": v["t_max_c"],
        "t_mean": mean,
        "t_swing": v["t_max_c"] - v["t_min_c"],
        "t_change": mean - _yesterday(mean),
        "thaw_1d": v["thaw_h"],
        "thaw_3d": _total(v["thaw_h"], 3),
        "wind_mean": v["wind_mean_ms"],
        "wind_max": v["wind_max_ms"],
        "wind_u": v["wind_u_ms"],
        "wind_v": v["wind_v_ms"],
        "drift_3d": _total(snow * v["wind_mean_ms"], 3),
        "cloud": v["cloud"],
        "sun": v["sw_wm2"],
        "dry_days": dry,
        "season_snow": season,
    }


def build(text, cfg, names=NAMES):
    """((day, band) of each row, the rows) for every day with enough whole days behind it. names
    picks the columns, for a source whose weather lacks some."""
    keys, rows = [], []
    for band, s in series(text).items():
        columns = _band_columns(band, s, cfg)
        x = np.column_stack([columns[name] for name in names])
        usable = np.isfinite(_total(s.values["snow_mm"], DAYS_BEHIND + 1)) & np.isfinite(x).all(axis=1)
        keys += [(d, band) for d, ok in zip(s.days(), usable) if ok]
        rows.append(x[usable])
    return keys, np.concatenate(rows) if rows else np.zeros((0, len(names)))
