"""The avalanche level for the days now under way: what the hourly job writes for the page.

A day runs from the hour ratings are issued, 07:00 local, to the same hour the next day. The hours
that have been come from the points archive and the rest from the forecast."""

import json
import os
import sys
from datetime import date, datetime, timedelta, timezone

import numpy as np

from .. import config, dangerindex
from ..files import write_atomic
from ..times import format_time
from . import daytable, features, members, shown, snowstore
from .daytable import series

HOUR = timedelta(hours=1)
DAY = timedelta(days=1)
BEHIND = 7  # days before today that are shown
TOTALS = ("snow_mm", "rain_mm", "t_min_c", "t_max_c", "wind_mean_ms", "wind_max_ms")


def _offset(cfg):
    return timedelta(hours=cfg.hindcast.utc_offset_h - cfg.avy.day_start_h)


def day_of(when, cfg):
    """The day a moment falls in."""
    return (when + _offset(cfg)).date()


def ends(day, cfg):
    """The moment a day is over."""
    return datetime(day.year, day.month, day.day, tzinfo=timezone.utc) + DAY - _offset(cfg)


def forecast_rows(newest, last, fetch):
    """The rows after the newest analysed hour as far as last, or as far as they can be had."""
    rows = []
    while newest + (len(rows) + 1) * HOUR <= last:
        valid = newest + (len(rows) + 1) * HOUR
        try:
            row = fetch(valid)
        except OSError as e:
            print(f"socal-snow: the forecast stops before {format_time(valid)}: {e}", file=sys.stderr)
            break
        if row is None:
            break
        rows.append(row)
    return rows


def _named(forests, text, cfg):
    """{(day, band): the kinds of problem whose own forest gives them an even chance or better}."""
    out = {}
    for kind, forest in forests.items():
        keys, x = features.build(text, cfg, forest.names)
        yes = forest.shares(x)[:, forest.classes.tolist().index(1)] >= 0.5 if keys else ()
        for key, on in zip(keys, yes):
            out.setdefault(key, []).extend([kind] if on else [])
    return out


def _behind(s, day, cfg):
    """The totals behind a band's level on a day."""
    k = (day - s.start).days
    v = {name: round(float(s.values[name][k]), 1) for name in TOTALS}
    for n in (2, 3):
        v[f"snow_{n}d_mm"] = round(float(s.values["snow_mm"][k - n + 1 : k + 1].sum()), 1)
    v["on_ground_mm"] = round(float(snowstore.on_ground(s, cfg)[k]), 1)
    return v


def _said(call, old):
    if old:
        return {"level": 0, "low": 0, "high": 0, "why": "old"}
    return {"level": call.level, "low": call.low, "high": call.high, "why": call.why}


def document(area, rows, ahead, now, heights, ground_m, judges, forests, stamp, cfg, params):
    """What is shown for an area. rows are the season's analysed hours and ahead the forecast ones
    after them; judges are the levels to work out, by name; forests name the problems."""
    # in an outage the archive goes on with an older cycle's forecasts, and those hours are not news
    newest = min(rows[-1].valid, max(r.cycle for r in rows) + HOUR)
    reached = daytable.bands(heights)
    leads = [max(0, round((r.valid - newest) / HOUR)) for r in (rows + ahead)[1:]]
    found = members.member_days(rows + ahead, ground_m, np.array([h for _, h in reached]), cfg, params, cfg.avy.day_start_h, leads)
    tables = [daytable.text(days, reached) for days in found]
    calls = {name: {(c.day, c.band): c for c in shown.area(tables, judge, cfg)} for name, judge in judges.items()}
    named, first = _named(forests, tables[0], cfg), series(tables[0])
    today = day_of(now, cfg)
    old = now - newest > cfg.run.stale_after_h * HOUR
    days = []
    for back in range(-BEHIND, 2):
        day = today + back * DAY
        bands = {}
        for band, _ in reached:
            at = {name: by[day, band] for name, by in calls.items() if (day, band) in by}
            if not at:
                continue
            bare = any(c.why == "bare" for c in at.values())
            bands[band] = {name: _said(c, old) for name, c in at.items()} | {
                "problems": [] if bare or old else named.get((day, band), []),
                "behind": _behind(first[band], day, cfg),
            }
        if bands:
            days.append({"day": day.isoformat(), "forecast_h": max(0, min(24, round((ends(day, cfg) - newest) / HOUR))), "bands": bands})
    return {
        "schema": 1,
        "notice": config.NOTICE,
        "label": dangerindex.LABEL,
        "area": area,
        "issued": format_time(now),
        "newest": format_time(newest),
        "today": today.isoformat(),
        "day_start_h": cfg.avy.day_start_h,
        "stale_after_h": cfg.run.stale_after_h,
        "members": cfg.ensemble.members,
        "heights_m": {band: round(h) for band, h in reached},
        "model": stamp,
        "days": days,
    }


def _keep(path, day, doc, text):
    """Write a file for a day unless there is one, or the weather was too old to give the day a level."""
    bands = next((d["bands"] for d in doc["days"] if d["day"] == day), {})
    if not os.path.exists(path) and any(b["storm"]["why"] != "old" for b in bands.values()):
        write_atomic(path, text)


def write(out_dir, doc):
    """The newest file, the first one of each day under way, and the first to reach the end of the
    day after, both kept as they were."""
    folder = os.path.join(str(out_dir), "level", doc["area"])
    text = json.dumps(doc, separators=(",", ":")) + "\n"
    tomorrow = (date.fromisoformat(doc["today"]) + DAY).isoformat()
    _keep(os.path.join(folder, f"{doc['today']}.json"), doc["today"], doc, text)
    _keep(os.path.join(folder, f"{tomorrow}-ahead.json"), tomorrow, doc, text)
    write_atomic(os.path.join(folder, "latest.json"), text)
