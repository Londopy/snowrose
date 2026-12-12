"""Twenty runs of the model beside the published one, each given slightly different weather.

Member 0 is the published run. The others say how far the outputs move when the snow level,
the precipitation and the wind are wrong by about as much as a forecast usually is. Every
number that sets how much is in config.toml under [ensemble].
"""

import dataclasses
import json
import math
import os
import zipfile
from datetime import UTC, datetime, timedelta

import numpy as np
from socal_snowpack.grid import PROBLEMS
from socal_snowpack.params import load_params
from socal_snowpack.state import State, empty_state
from socal_snowpack.step import step

from . import config, dangerindex, days, points, store
from .forcing import build_forcing
from .run import INDEX_SCALE, levels
from .times import format_time, parse_time

EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
DAY = timedelta(days=1)
HOUR = timedelta(hours=1)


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


def _share(a):
    """Whole percent of members that read as member 0 does, per zone."""
    return np.rint((a == a[0]).mean(axis=0) * 100).astype(int)


def _levels(index, lines, scale):
    """Concern levels from an index, read from the whole number it is published as."""
    whole = np.rint(index * scale)
    return sum((whole >= line).astype(int) for line in lines)


def agreement(out, lines, scale):
    """How far the members agree with the published run: for each problem the share on its
    concern level, and for the surface the share in its class. lines are where the levels start."""
    shares = {key: _share(_levels(getattr(out, key), lines, scale)) for key in PROBLEMS}
    shares["surface"] = _share(out.surface)
    return shares


@dataclasses.dataclass(frozen=True)
class Cache:
    """The members at an hour, each problem's highest index so far in that hour's local day,
    and what the danger index's floors need of the hours before."""
    valid: datetime
    model: dict
    state: State
    high: np.ndarray
    recent: dangerindex.Recent


def _cache_path(cache_dir, area):
    return os.path.join(str(cache_dir), f"{area}.npz")


def save_cache(cache_dir, area, cache):
    os.makedirs(str(cache_dir), exist_ok=True)
    final = _cache_path(cache_dir, area)
    tmp = final[:-4] + ".tmp.npz"
    head = json.dumps({"valid": format_time(cache.valid), "model": cache.model})
    fields = {f.name: getattr(cache.state, f.name) for f in dataclasses.fields(State)}
    # one file, replaced whole, so the state can never be from another hour than the one named
    recent = {f"recent_{k}": v for k, v in dataclasses.asdict(cache.recent).items()}
    np.savez_compressed(tmp, head=np.array(head), high=cache.high, **recent, **fields)
    os.replace(tmp, final)


def load_cache(cache_dir, area):
    """The kept members, or None when there are none or the file cannot be read: one cut short,
    or written by a model with other fields. The run then steps the season again."""
    path = _cache_path(cache_dir, area)
    if not os.path.exists(path):
        return None
    try:
        with np.load(path) as z:
            head = json.loads(str(z["head"]))
            fields = {f.name: z[f.name] for f in dataclasses.fields(State)}
            high = z["high"]
            recent = dangerindex.Recent(**{f.name: z[f"recent_{f.name}"] for f in dataclasses.fields(dangerindex.Recent)})
        fields["hour_index"] = int(fields["hour_index"])
        return Cache(parse_time(head["valid"]), head["model"], State(**fields), high, recent)
    except (OSError, ValueError, KeyError, EOFError, zipfile.BadZipFile):
        return None


@dataclasses.dataclass(frozen=True)
class _Run:
    area: str
    data_dir: str
    cfg: object
    zones: object
    ground_m: np.ndarray
    stamp: dict
    params: object
    lines: list

    def step(self, at, prev, row, lead_h=0):
        """The members an hour on from at, and that hour's outputs."""
        state, forcing, out = advance(at.state, prev, row, self.zones, self.ground_m, self.cfg, self.params, lead_h)
        now = np.stack([getattr(out, key) for key in PROBLEMS])
        same_day = days.local_day(row.valid, self.cfg) == days.local_day(prev.valid, self.cfg)
        high = np.maximum(at.high, now) if same_day else now
        recent = dangerindex.update(at.recent, *(Published(part) for part in (forcing, out, state)), self.cfg)
        return Cache(row.valid, self.stamp, state, high, recent), out

    def lists(self, shares):
        return {
            slug: {key: [int(v) for v in share[i].ravel()] for key, share in shares.items()}
            for i, slug in enumerate(self.zones.slugs)
        }


class Published:
    """The published run's part of something that holds every member's arrays."""

    def __init__(self, whole):
        self.whole = whole

    def __getattr__(self, name):
        return getattr(self.whole, name)[0]



def _start(run, cache, newest):
    """The members to step on from and the archived rows from their hour to the newest. A cache
    made by another model, ahead of the archive or with no row to stand on is not used."""
    if cache and cache.model == run.stamp and cache.valid <= newest:
        rows = points.load_rows(run.data_dir, run.area, cache.valid, newest)
        if rows and rows[0].valid == cache.valid:
            return cache, rows
    start = config.season_start(run.cfg)
    shape = (run.cfg.ensemble.members, len(run.zones.slugs))
    blank = Cache(start, run.stamp, empty_state(shape, run.params), np.zeros((len(PROBLEMS), *shape, 1, 1)),
                  dangerindex.start(shape[1], run.cfg))  # fmt: skip
    return blank, points.load_rows(run.data_dir, run.area, start, newest)


def _lines(cfg):
    return {"high": cfg.ensemble.confidence_high, "medium": cfg.ensemble.confidence_medium}


def _hour(run, row, out, since):
    return {
        "schema": 1,
        "notice": config.NOTICE,
        "area": run.area,
        "valid": format_time(row.valid),
        # the first hour there is a file for, so a page does not ask for one from before it
        "since": since or format_time(row.valid),
        "model": run.stamp,
        "members": run.cfg.ensemble.members,
        "confidence": _lines(run.cfg),
        "peaks": run.lists(agreement(out, run.lines, INDEX_SCALE)),
    }


def _index(run, at, out):
    """The danger index at an hour, for the record. An analysed hour's weather is its own, so never stale here."""
    found = dangerindex.index(dangerindex.members_level(out, run.cfg), dangerindex.floors(at.recent, run.cfg), False, run.cfg)
    return {
        "schema": 1,
        "notice": config.NOTICE,
        "label": dangerindex.LABEL,
        "area": run.area,
        "valid": format_time(at.valid),
        "model": run.stamp,
        "members": run.cfg.ensemble.members,
        "peaks": {slug: [int(v) for v in found[i].ravel()] for i, slug in enumerate(run.zones.slugs)},
    }


def _day(run, at, lead_h):
    shares = {key: _share(_levels(at.high[k], run.lines, INDEX_SCALE)) for k, key in enumerate(PROBLEMS)}
    day = days.local_day(at.valid, run.cfg)
    return {"day": day.isoformat(), "lead_h": lead_h, "peaks": run.lists(shares)}


def _outlook(run, at, prev, fetch_forecast):
    """Step the members on beside the published outlook and say, for each local day in it, how far
    they agree on the day's highest level. The stepped members are thrown away."""
    single = store.read_outlook(run.data_dir, run.area)
    if not single or single["issued"] != format_time(at.valid) or single["model"] != run.stamp:
        return
    old = store.read_ensemble_outlook(run.data_dir, run.area)
    if old and all(old[key] == single[key] for key in ("issued", "model", "hours")):
        return
    found = []
    for lead_h in range(1, single["hours"] + 1):
        row = fetch_forecast(prev.valid + HOUR)
        if row is None:
            raise ValueError(f"the forecast for {format_time(prev.valid + HOUR)} is no longer to be had")
        row = points.rounded(row)
        ahead, _ = run.step(at, prev, row, lead_h)
        if days.local_day(row.valid, run.cfg) != days.local_day(prev.valid, run.cfg):
            found.append(_day(run, at, lead_h - 1))
        at, prev = ahead, row
    found.append(_day(run, at, single["hours"]))
    doc = {
        "schema": 1,
        "notice": config.NOTICE,
        "area": run.area,
        "issued": single["issued"],
        "model": run.stamp,
        "hours": single["hours"],
        "members": run.cfg.ensemble.members,
        "confidence": _lines(run.cfg),
        "days": found,
    }
    store.write_ensemble_outlook(run.data_dir, run.area, doc)


def run_area(area, data_dir, cache_dir, cfg, zones, ground_m, stamp, fetch_forecast=None):
    """Bring the area's ensemble level with its newest published hour, and publish how far the
    members agree for each hour not yet published; before the first, only for the newest.
    With fetch_forecast the days of the published outlook get the same. The members are kept in
    cache_dir between runs; without them every hour of the archive is stepped again."""
    newest = store.read_latest(data_dir, area)
    if not newest:
        return
    params = load_params()
    run = _Run(area, str(data_dir), cfg, zones, ground_m, stamp, params, sorted(levels(params, cfg).values()))
    at, rows = _start(run, load_cache(cache_dir, area), parse_time(newest["valid"]))
    published = store.read_ensemble_latest(data_dir, area)
    after = parse_time(published["valid"]) if published else rows[-1].valid - HOUR
    prev = rows[0]
    for row in rows[1:]:
        at, out = run.step(at, prev, row)
        if row.valid > after:
            store.write_ensemble_hour(data_dir, area, _hour(run, row, out, published and published["since"]))
            store.write_index_hour(data_dir, area, _index(run, at, out))
        prev = row
    save_cache(cache_dir, area, at)
    if fetch_forecast is not None:
        _outlook(run, at, prev, fetch_forecast)
