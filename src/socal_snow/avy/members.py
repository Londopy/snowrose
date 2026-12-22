"""A zone's daily weather twenty times over, each a little wrong the way a forecast usually is.

The members are the ensemble's own: the same errors at the same hours, here put on the air
before it is spread over the treeline bands. Member 0 is the weather as archived."""

from datetime import timedelta

import numpy as np

from ..ensemble import noise
from ..forcing import air
from .weather import HOUR, BandHour, at_bands, days


def _hour(prev, cur, ground_m, band_m, cfg, params, lead_h):
    """Every member's weather for the hour between two consecutive rows."""
    e, n = cfg.ensemble, len(ground_m)
    grow = 1 + lead_h / e.lead_doubles_h
    level, precip, wind = (np.repeat(z, n) for z in noise(cur.valid, cfg) * grow)
    first = np.arange(e.members * n) < n

    def each(a):
        return np.tile(a, e.members)

    t2m, gamma, snow_level, u, v = (each(a) for a in air(prev, cur, ground_m, cfg))
    lift_m = cfg.forcing.snow_level_sd_m * level
    blown = np.exp(e.wind_sd * wind)
    # less its mean, so the members' precipitation averages the forecast's
    fell = np.exp(e.precip_sd * precip - np.where(first, 0.0, (e.precip_sd * grow) ** 2 / 2))
    cloud = np.clip((prev.cloud_pct + cur.cloud_pct) / 200.0, 0, 1)
    sun = np.maximum((prev.sw_wm2 + cur.sw_wm2) / 2, 0)
    lapsed = (t2m + lift_m / 1000.0 * e.temp_c_per_km, gamma, snow_level + lift_m, u * blown, v * blown)
    # the others carry the snow level's spread themselves
    sd_m = np.where(first, cfg.forcing.snow_level_sd_m, 0.0)
    whole = at_bands(
        cur.valid, lapsed, each(cur.precip_mm) * fell, each(cloud), each(sun), each(ground_m), band_m, cfg, params,
        filled=cur.lead_h == 0, snow_level_sd_m=sd_m[:, None],
    )  # fmt: skip
    return [_part(whole, slice(m * n, (m + 1) * n)) for m in range(e.members)]


def _part(whole, rows):
    fields = ("t_c", "snow_mm", "rain_mm", "wind_ms", "wind_from_deg", "cloud", "sw_wm2")
    return BandHour(whole.valid, whole.filled, *(getattr(whole, k)[rows] for k in fields))


def member_days(rows, ground_m, band_m, cfg, params, day_start_h=0, lead_h=None):
    """What weather.zone_days gives, for each member. lead_h is how far ahead of its cycle the
    hour ending at each row after the first is; none for hours that have been."""
    order = sorted(range(len(rows)), key=lambda k: rows[k].valid)
    if lead_h is not None and len(lead_h) != len(rows) - 1:
        raise ValueError(f"{len(lead_h)} leads for the {len(rows) - 1} hours between {len(rows)} rows")
    leads = [0] * len(rows) if lead_h is None else [0, *lead_h]
    hours = [
        _hour(rows[a], rows[b], ground_m, band_m, cfg, params, leads[b])
        for a, b in zip(order, order[1:])
        if rows[b].valid - rows[a].valid == HOUR
    ]
    offset = timedelta(hours=cfg.hindcast.utc_offset_h - day_start_h)
    return [days(of_member, offset) for of_member in zip(*hours)]
