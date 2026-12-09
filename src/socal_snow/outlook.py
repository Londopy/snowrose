"""The outlook file: what one run says about the hours ahead, and the local days they fall in."""

from . import days
from .config import NOTICE, season_start
from .times import format_time, parse_time

WEATHER = ("t_c", "precip_mm", "snow_level_m", "wind_ms", "wind_from_deg", "cloud_pct", "sw_wm2")


def block_start(issued, block_h):
    """The start of the block of UTC hours an issue time falls in. One outlook per block is kept."""
    return issued.replace(hour=issued.hour // block_h * block_h, minute=0, second=0, microsecond=0)


def _forecast(records, slugs):
    peaks = {}
    for slug in slugs:
        hours = [r["peaks"][slug] for r in records]
        peaks[slug] = {key: [h["weather"][key] for h in hours] for key in WEATHER}
        # snowfall is the same on every aspect of a band
        peaks[slug]["snow_mm"] = [h["snow_mm"][::8] for h in hours]
    return {
        "valid": [r["valid"] for r in records],
        "cycle": [r["source"]["cycle"] for r in records],
        "lead_h": [r["source"]["lead_h"] for r in records],
        "peaks": peaks,
    }


def _days(records, issued, cfg, params):
    by_day = {}
    for r in records:
        by_day.setdefault(days.local_day(parse_time(r["valid"]), cfg), []).append(r)
    return [days.summarize(day, by_day[day], issued, cfg, params) for day in sorted(by_day)]


def document(area, issued, ran_at, stamp, zones, peaks, levels, today, forecast, cfg, params):
    """The outlook issued at the newest analysed hour. today holds that hour's local day as
    analysed so far, forecast the hours stepped on from it; peaks are the area's peak tuples."""
    records = today + forecast
    listed = {p[0]: p for p in peaks}
    return {
        "schema": 1,
        "notice": NOTICE,
        "area": area,
        "issued": format_time(issued),
        "ran_at": format_time(ran_at),
        "model": stamp,
        "hours": len(forecast),
        "season_start": format_time(season_start(cfg)),
        **{key: records[-1][key] for key in days.HEAD},
        "levels": levels,
        "peaks": {
            slug: {"name": listed[slug][1], "summit_ft": listed[slug][5], "cells": [int(c) for c in cells.ravel()]}
            for slug, cells in zip(zones.slugs, zones.cells)
        },
        "forecast": _forecast(forecast, zones.slugs),
        "days": _days(records, issued, cfg, params),
    }
