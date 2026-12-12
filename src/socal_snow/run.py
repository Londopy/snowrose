"""The hourly run for one area: catch the archive up with HRRR, step the model, publish each hour.

State is rebuilt on every run from the newest snapshot plus the archived rows
after it, so the archive is the only thing that has to survive between runs.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta

import numpy as np
from socal_snowpack.grid import ASP_NAMES, BAND_EDGES_M
from socal_snowpack.params import load_params
from socal_snowpack.state import empty_state
from socal_snowpack.step import SURFACE_NAMES, step

from . import config, days, outlook, points, store
from .forcing import build_forcing
from .times import format_time

HOUR = timedelta(hours=1)
INDEX_SCALE = 100


@dataclass
class Progress:
    last: object = None     # newest row the state has been stepped to
    added: int = 0
    outlook_h: object = None    # forecast hours in the outlook this run published, if it made one


@dataclass(frozen=True)
class Run:
    area: str
    data_dir: str
    cfg: object
    zones: object
    ground_m: np.ndarray
    stamp: dict
    params: object


def _ints(a, scale=1):
    return [int(v) for v in np.rint(np.asarray(a, float) * scale).ravel()]


def _tenths(a):
    return [round(float(v), 1) for v in np.asarray(a, float).ravel()]


def _peak(i, zones, forcing, out):
    weather = {
        "t_c": _tenths(forcing.t_c[i, :, 0]),
        "precip_mm": round(float(forcing.precip_mm[i, 0, 0]), 2),
        "snow_level_m": int(round(float(forcing.snow_level_m[i, 0, 0]))),
        "wind_ms": round(float(forcing.wind_ms[i, 0, 0]), 1),
        "wind_from_deg": int(round(float(forcing.wind_from_deg[i, 0, 0]))) % 360,
        "cloud_pct": int(round(float(forcing.cloud[i, 0, 0]) * 100)),
        "sw_wm2": int(round(float(forcing.sw_down[i, 0, 0]))),
    }
    zone = {key: _ints(getattr(out, key)[i], INDEX_SCALE) for key in ("storm", "wind", "wet", "persistent")}
    return {
        "weather": weather,
        "has_terrain": _ints(zones.cells[i] > 0),
        **zone,
        "surface": _ints(out.surface[i]),
        "swe_mm": _tenths(out.swe_mm[i]),
        "snow_mm": _tenths(out.snow_mm[i]),
    }


def record(area, zones, row, forcing, out, stamp):
    """One published hour: the weather the model was given and what it made of it, per peak.
    Zone lists are band-major: index = band * 8 + aspect."""
    return {
        "schema": 1,
        "notice": config.NOTICE,
        "area": area,
        "valid": format_time(row.valid),
        "model": stamp,
        "source": {"model": "HRRR", "cycle": format_time(row.cycle), "lead_h": row.lead_h},
        "aspects": ASP_NAMES,
        "band_edges_m": BAND_EDGES_M.tolist(),
        "index_scale": INDEX_SCALE,
        "surface_names": SURFACE_NAMES,
        "peaks": {slug: _peak(i, zones, forcing, out) for i, slug in enumerate(zones.slugs)},
    }


def advance(state, prev, row, zones, ground_m, cfg, params):
    """Step the model through the hour from prev to row. Returns the new state, the forcing
    it was given and the hour's outputs. Writes nothing."""
    forcing = build_forcing(prev, row, ground_m, float(np.mean(zones.lon)), cfg)
    state, out = step(state, forcing, params, zones.horizon)
    return state, forcing, out


def _hour(run, state, prev, row):
    """Step the hour from prev to row, publish it, and snapshot at 00Z."""
    state, forcing, out = advance(state, prev, row, run.zones, run.ground_m, run.cfg, run.params)
    store.write_hour(run.data_dir, run.area, record(run.area, run.zones, row, forcing, out, run.stamp))
    if row.valid.hour == 0:
        store.save_snapshot(run.data_dir, run.area, row.valid, state, run.stamp)
    return state


def _replay(run, now):
    """State and newest row after replaying the archive from the newest usable snapshot.
    The row is None when there is no archive yet."""
    snap = store.load_snapshot(run.data_dir, run.area, run.stamp)
    start, state = snap or (config.season_start(run.cfg), empty_state((len(run.zones.slugs),), run.params))
    rows = points.load_rows(run.data_dir, run.area, start, now)
    if not rows and not snap:
        return state, None
    expected = start
    prev = None
    for row in rows:
        if row.valid != expected:
            break
        if prev is not None:
            state = _hour(run, state, prev, row)
        prev, expected = row, expected + HOUR
    if prev is None or prev is not rows[-1]:
        raise ValueError(f"the {run.area} archive has no row for {format_time(expected)}, but has later ones")
    return state, prev


def _status(run, now, progress, error=None):
    last = progress.last
    lag = None if last is None else round((now - last.valid) / HOUR, 1)
    started = now >= config.season_start(run.cfg)
    status = {
        "area": run.area,
        "ran_at": format_time(now),
        "last_valid": None if last is None else format_time(last.valid),
        "lag_h": lag,
        "stale": started if lag is None else lag > run.cfg.run.stale_after_h,
        "hours_added": progress.added,
        "outlook_h": progress.outlook_h,
        "model": run.stamp,
        "error": error,
    }
    store.write_status(run.data_dir, status)
    return status


def _advance(run, now, fetch_row, max_hours, progress):
    """Catch the archive and the published hours up. Returns the state at progress.last, or None
    while there is no archive."""
    start = config.season_start(run.cfg)
    if now < start:
        return None
    state, prev = _replay(run, now)
    if prev is None:
        prev = fetch_row(start)
        if prev is None:
            return None
        prev = points.append_row(run.data_dir, run.area, run.zones.slugs, prev)
    progress.last = prev
    while progress.added < max_hours and prev.valid + HOUR <= now:
        row = fetch_row(prev.valid + HOUR)
        if row is None:
            break
        # archived before stepping, and stepped from the archived (rounded) row, so a later replay
        # of this hour gives exactly the same state
        row = points.append_row(run.data_dir, run.area, run.zones.slugs, row)
        state = _hour(run, state, prev, row)
        prev = progress.last = row
        progress.added += 1
    return state


def _write_days(run, issued):
    """Bring the day files up to the newest analysed hour. A complete one is never rewritten."""
    day = days.local_day(config.season_start(run.cfg) + HOUR, run.cfg)
    while day <= days.local_day(issued, run.cfg):
        old = store.read_day(run.data_dir, run.area, day)
        if not (old and old["complete"]):
            first = days.first_valid(day, run.cfg)
            records = store.read_hours(run.data_dir, run.area, first, first + (days.SLOTS - 1) * HOUR)
            if records:
                store.write_day(run.data_dir, run.area, days.document(day, records, issued, run.cfg, run.params))
        day += timedelta(days=1)


def _forecast(run, state, prev, fetch_forecast):
    """Records for the hours after prev, as far as the forecast reaches. Nothing is archived:
    the state carried on from here is thrown away."""
    records = []
    for _ in range(run.cfg.outlook.hours):
        row = fetch_forecast(prev.valid + HOUR)
        if row is None:
            break
        # rounded as an archived row is, so the hour is stepped just as it will be once analysed
        row = points.rounded(row)
        state, forcing, out = advance(state, prev, row, run.zones, run.ground_m, run.cfg, run.params)
        records.append(record(run.area, run.zones, row, forcing, out, run.stamp))
        prev = row
    return records


def levels(params, cfg):
    """Where each concern level starts, on the scale the zone lists are written in."""
    lines = {"watch": cfg.site.watch, "elevated": params.levels.considerable, "strong": params.levels.high}
    return {name: round(v * INDEX_SCALE) for name, v in lines.items()}


def _whole_h(cfg):
    """The forecast hours the newest hourly cycle gives on its own. An outlook with fewer has
    hours missing: it is made again by the next run and is not one to keep for the archive."""
    return cfg.hrrr.max_lead_h - 1


def _outlook(run, now, state, prev, fetch_forecast):
    """Step on through the forecast and publish the outlook. Returns its forecast hours, or None
    when there is nothing to say yet."""
    old = store.read_outlook(run.data_dir, run.area)
    same = old and old["issued"] == format_time(prev.valid) and old["model"] == run.stamp
    if same and old["hours"] >= _whole_h(run.cfg):
        # no new hour since; the forecast is a large download to repeat for little
        return old["hours"]
    forecast = _forecast(run, state, prev, fetch_forecast)
    first = days.first_valid(days.local_day(prev.valid, run.cfg), run.cfg)
    today = store.read_hours(run.data_dir, run.area, first, prev.valid)
    if not today and not forecast:
        return None
    doc = outlook.document(run.area, prev.valid, now, run.stamp, run.zones, config.area_peaks(run.cfg, run.area),
                           levels(run.params, run.cfg), today, forecast, run.cfg, run.params)  # fmt: skip
    store.write_outlook(run.data_dir, run.area, doc, run.cfg.outlook.archive_block_h, _whole_h(run.cfg))
    return len(forecast)


def run_area(area, data_dir, now: datetime, cfg, zones, ground_m, fetch_row, stamp, max_hours, fetch_forecast=None):
    """Bring one area up to now. fetch_row(valid) returns the HRRR row for an hour, or None if
    nothing is published for it yet. With fetch_forecast(valid), which answers for hours still
    ahead, the day files and an outlook are published too. Returns the status that was written."""
    run = Run(area, str(data_dir), cfg, zones, ground_m, stamp, load_params())
    progress = Progress()
    try:
        state = _advance(run, now, fetch_row, max_hours, progress)
        if state is not None and fetch_forecast is not None:
            _write_days(run, progress.last.valid)
            # a run stopped by its cap is still catching up; what lies ahead of it is not a forecast
            if progress.added < max_hours or progress.last.valid + HOUR > now:
                progress.outlook_h = _outlook(run, now, state, progress.last, fetch_forecast)
    except Exception as e:
        # the status file has to say so, or the last good run's "fresh" would stand; the error still propagates
        _status(run, now, progress, error=f"{type(e).__name__}: {e}")
        raise
    return _status(run, now, progress)
