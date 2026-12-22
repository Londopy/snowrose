"""Archived HRRR rows as weather by elevation band: hour by hour at each point, then per local day for a zone."""

from dataclasses import dataclass
from datetime import date, datetime, timedelta

import numpy as np
from socal_snowpack.forcing import snow_fraction

from ..forcing import air

HOUR = timedelta(hours=1)


@dataclass(frozen=True)
class BandHour:
    """The hour ending at valid. Temperature and precipitation are (points, bands); the rest is per point."""

    valid: datetime
    filled: bool  # the later row was interpolated, so the hour has no precipitation of its own
    t_c: np.ndarray
    snow_mm: np.ndarray  # water equivalent
    rain_mm: np.ndarray
    wind_ms: np.ndarray
    wind_from_deg: np.ndarray
    cloud: np.ndarray
    sw_wm2: np.ndarray


@dataclass(frozen=True)
class BandDay:
    """A zone's weather on one local day at one band. Temperatures are of the hourly mean over
    the zone's points; the wind is the 700 mb wind, the same at every band."""

    day: date
    band: int  # index into the band heights
    hours: int  # fewer than 24 at the ends of the archive or beside a hole it could not fill
    filled_h: int  # hours of those that were interpolated; their precipitation is zero
    snow_mm: float
    rain_mm: float
    t_min_c: float
    t_max_c: float
    t_mean_c: float
    thaw_h: int  # hours above freezing
    wind_mean_ms: float
    wind_max_ms: float  # the strongest hour at any point
    wind_u_ms: float  # the mean wind vector, eastward and northward
    wind_v_ms: float
    cloud: float
    sw_wm2: float


def at_bands(valid, lapsed, precip_mm, cloud, sw_wm2, ground_m, band_m, cfg, params, filled=False, snow_level_sd_m=None):
    """An hour's weather at each point spread over the bands, with the model's own rain and snow
    split. lapsed is what forcing.air gives; snow_level_sd_m replaces the setting's."""
    t2m, gamma, snow_level, u, v = lapsed
    precip = precip_mm[:, None]
    sd_m = cfg.forcing.snow_level_sd_m if snow_level_sd_m is None else snow_level_sd_m
    frac = snow_fraction(band_m[None, :], snow_level[:, None], sd_m, precip, params)
    return BandHour(
        valid=valid,
        filled=filled,
        t_c=t2m[:, None] + gamma[:, None] * (ground_m[:, None] - band_m[None, :]),
        snow_mm=precip * frac,
        rain_mm=precip * (1 - frac),
        wind_ms=np.hypot(u, v),
        wind_from_deg=np.degrees(np.arctan2(-u, -v)) % 360.0,
        cloud=cloud,
        sw_wm2=sw_wm2,
    )


def band_hour(prev, cur, ground_m, band_m, cfg, params):
    """Weather for the hour between two consecutive archived rows."""
    cloud = np.clip((prev.cloud_pct + cur.cloud_pct) / 200.0, 0, 1)
    sun = np.maximum((prev.sw_wm2 + cur.sw_wm2) / 2, 0)
    lapsed = air(prev, cur, ground_m, cfg)
    return at_bands(cur.valid, lapsed, cur.precip_mm, cloud, sun, ground_m, band_m, cfg, params, filled=cur.lead_h == 0)


def _day(hours, day, band):
    t = np.array([h.t_c[:, band].mean() for h in hours])
    wind = np.array([h.wind_ms for h in hours])
    blows_to = np.radians(np.array([h.wind_from_deg for h in hours]) + 180.0)
    return BandDay(
        day=day,
        band=band,
        hours=len(hours),
        filled_h=sum(h.filled for h in hours),
        snow_mm=float(sum(h.snow_mm[:, band].mean() for h in hours)),
        rain_mm=float(sum(h.rain_mm[:, band].mean() for h in hours)),
        t_min_c=float(t.min()),
        t_max_c=float(t.max()),
        t_mean_c=float(t.mean()),
        thaw_h=int((t > 0).sum()),
        wind_mean_ms=float(wind.mean()),
        wind_max_ms=float(wind.max()),
        wind_u_ms=float((wind * np.sin(blows_to)).mean()),
        wind_v_ms=float((wind * np.cos(blows_to)).mean()),
        cloud=float(np.mean([h.cloud for h in hours])),
        sw_wm2=float(np.mean([h.sw_wm2 for h in hours])),
    )


def zone_days(rows, ground_m, band_m, cfg, params, day_start_h=0):
    """Daily weather per band from a zone's archived rows. A day runs for 24 hours from
    day_start_h local time and an hour counts toward the day it starts in; two rows more than
    an hour apart make no hour between them."""
    rows = sorted(rows, key=lambda r: r.valid)
    hours = (
        band_hour(prev, cur, ground_m, band_m, cfg, params) for prev, cur in zip(rows, rows[1:]) if cur.valid - prev.valid == HOUR
    )
    return days(hours, timedelta(hours=cfg.hindcast.utc_offset_h - day_start_h))


def days(hours, offset):
    """Band hours gathered into days, an hour going to the day it starts in once offset is added."""
    by_day = {}
    for h in hours:
        by_day.setdefault((h.valid - HOUR + offset).date(), []).append(h)
    return [_day(of_day, day, band) for day, of_day in sorted(by_day.items()) for band in range(of_day[0].t_c.shape[1])]
