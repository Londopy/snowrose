"""A local day of published hours reduced to what a page shows for it.

A day has 24 slots; slot 0 is the hour that starts at local midnight. Days are cut at
standard time all winter, so after the clocks change a slot is an hour off the wall clock.
"""

import math
from datetime import datetime, timedelta, timezone

from socal_snowpack.forcing import BANDS_M, snow_fraction
from socal_snowpack.grid import NB, PROBLEMS

from .times import format_time, parse_time

HOUR = timedelta(hours=1)
SLOTS = 24
# how to read the zone lists, copied from an hour record into the files made from it
HEAD = ("aspects", "band_edges_m", "index_scale", "surface_names")


def _offset(cfg):
    return timedelta(hours=cfg.site.utc_offset_h)


def local_day(valid, cfg):
    """The local day that the hour ending at valid belongs to."""
    return (valid - HOUR + _offset(cfg)).date()


def first_valid(day, cfg):
    """The end of a local day's first hour."""
    return datetime(day.year, day.month, day.day, tzinfo=timezone.utc) - _offset(cfg) + HOUR


def _wind_from(hours):
    east = sum(h["wind_ms"] * math.sin(math.radians(h["wind_from_deg"])) for h in hours)
    north = sum(h["wind_ms"] * math.cos(math.radians(h["wind_from_deg"])) for h in hours)
    return round(math.degrees(math.atan2(east, north))) % 360


def _rain(hours, cfg, params):
    """Rain at each band, split at each hour's snow level as the model splits it. Precipitation
    less snowfall would turn the hour files' rounding into rain on a day of snow."""
    total = [0.0] * NB
    for h in hours:
        if h["precip_mm"] > 0:
            snow = snow_fraction(BANDS_M, h["snow_level_m"], cfg.forcing.snow_level_sd_m, h["precip_mm"], params)
            total = [t + h["precip_mm"] * (1 - float(s)) for t, s in zip(total, snow)]
    return [round(t, 1) for t in total]


def _weather(peaks, cfg, params):
    hours = [p["weather"] for p in peaks]
    snow = [[p["snow_mm"][b * 8] for b in range(NB)] for p in peaks]
    wet = [h["snow_level_m"] for h in hours if h["precip_mm"] > 0]
    speeds = [h["wind_ms"] for h in hours]
    return {
        "precip_mm": round(sum(h["precip_mm"] for h in hours), 2),
        "snow_mm": [round(sum(s[b] for s in snow), 1) for b in range(NB)],
        "rain_mm": _rain(hours, cfg, params),
        "snow_level_m": [min(wet), max(wet)] if wet else None,
        "t_min_c": [min(h["t_c"][b] for h in hours) for b in range(NB)],
        "t_max_c": [max(h["t_c"][b] for h in hours) for b in range(NB)],
        "wind_mean_ms": round(sum(speeds) / len(speeds), 1),
        "wind_max_ms": max(speeds),
        "wind_from_deg": _wind_from(hours),
        "cloud_pct": round(sum(h["cloud_pct"] for h in hours) / len(hours)),
    }


def _peak(slots, cfg, params):
    present = [p for p in slots if p]
    zones = range(len(present[-1]["surface"]))
    return {
        "weather": _weather(present, cfg, params),
        "has_terrain": present[-1]["has_terrain"],
        "surface": ["".join(str(p["surface"][z]) if p else "-" for p in slots) for z in zones],
        **{k: [max(p[k][z] for p in present) for z in zones] for k in PROBLEMS},
        "swe_mm": present[-1]["swe_mm"],
    }


def summarize(day, records, issued, cfg, params):
    """One local day from its hour records, in any order. Records after issued, the newest
    analysed hour, are forecast; the day is complete once issued has passed its last hour."""
    if not records:
        raise ValueError(f"no hours for {day}")
    start = first_valid(day, cfg)
    slots = [None] * SLOTS
    for record in records:
        k = round((parse_time(record["valid"]) - start) / HOUR)
        if not 0 <= k < SLOTS:
            raise ValueError(f"the hour {record['valid']} is not in the local day {day}")
        slots[k] = record
    present = [r for r in slots if r]
    analysed = sum(parse_time(r["valid"]) <= issued for r in present)
    return {
        "day": day.isoformat(),
        "first_valid": format_time(start),
        "analysed": analysed,
        "forecast": len(present) - analysed,
        "complete": issued >= start + (SLOTS - 1) * HOUR,
        "peaks": {
            slug: _peak([r and r["peaks"][slug] for r in slots], cfg, params) for slug in present[-1]["peaks"]
        },
    }


def document(day, records, issued, cfg, params):
    """A day file: the summary, under what the day's last hour record says about itself."""
    last = max(records, key=lambda r: r["valid"])
    return {
        "schema": 1,
        **{key: last[key] for key in ("notice", "area", "model", *HEAD)},
        **summarize(day, records, issued, cfg, params),
    }
