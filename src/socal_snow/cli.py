"""Command line: build the static tables and run the hourly model."""

import argparse
import dataclasses
import json
import os
import sys
import time
from collections import namedtuple
from datetime import date, datetime, timedelta, timezone
from functools import partial

import numpy as np
from socal_snowpack.params import load_params

from . import config, ensemble, fieldobs, hrrr, overview, points, run, store, terrainmap, zones
from .avy import daytable, features, incidents, join, labels, live, members, nora, norway, shown, snowstore, socalreport, trainzones, treeline, varsom
from .avy.forest import Forest
from .feed import Feed
from .hindcast import archive, coverreport, events, indexreport, report, snowcover, zonecells
from .files import write_atomic
from .times import parse_time

# the zone and cell tables ship inside the package so an installed copy has them
DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
CELLS = os.path.join(DATA, "hrrr_cells.json")
AVY_CELLS = os.path.join(os.path.dirname(DATA), "avy", "data", "hrrr_cells.json")
AVY_TREELINE = os.path.join(os.path.dirname(DATA), "avy", "data", "treeline.json")
AVY_NORWAY = os.path.join(os.path.dirname(DATA), "avy", "data", "norway.json")
AVY_MODEL = os.path.join(os.path.dirname(DATA), "avy", "data", "norway-model")
AVY_NORWAY_TREELINE = os.path.join(os.path.dirname(DATA), "avy", "data", "norway_treeline.json")


Tables = namedtuple("Tables", "zones cells ground_m grid_north")


def load_tables(area, cfg):
    """An area's packaged zone table and its peaks' HRRR cells, ground heights and grid-north angles."""
    config.area_peaks(cfg, area)
    z = zones.load_zones(zones_path(area))
    return Tables(z, *points.load_cells(CELLS, area, z.slugs))


def zones_path(area):
    return os.path.join(DATA, "zones", area + ".npz")


def cmd_zones(args, cfg):
    z = zones.build_zones(config.area_peaks(cfg, args.area), args.cache, cfg)
    zones.save_zones(z, zones_path(args.area))
    for slug, cells in zip(z.slugs, z.cells):
        print(f"{slug}: {int((cells > 0).sum())} of {cells.size} zones have steep terrain")


def cmd_terrain_map(args, cfg):
    facts, pictures = {}, {}
    for area in config.area_names(cfg):
        table = load_tables(area, cfg).zones
        for peak, cells in zip(config.area_peaks(cfg, area), table.cells):
            pixels, corners = terrainmap.raster(peak, args.cache, cfg)
            if not np.array_equal(np.bincount(pixels[..., 1].ravel(), minlength=cells.size + 1)[1:], cells.ravel()):
                raise ValueError(f"{peak[0]}: the terrain no longer gives the cells the zone tables were built from")
            pictures[peak[0]] = pixels
            facts[peak[0]] = {"corners": corners, **terrainmap.slope_facts(peak, args.cache, cfg)}
    os.makedirs(args.out, exist_ok=True)
    for slug, pixels in pictures.items():
        terrainmap.save(pixels, os.path.join(args.out, f"{slug}.png"))
    write_atomic(args.facts, json.dumps(facts, separators=(",", ":")) + "\n")
    print(f"wrote {len(pictures)} pictures to {args.out}")


def _locate(peaks_by_area, path, cfg):
    """Find and save the HRRR cell of every peak tuple, from the newest cycle that is published."""
    http = hrrr.Http(cfg.hrrr.timeout_s, cfg.hrrr.retries)
    newest = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    for back in range(2, 8):
        try:
            found = {
                area: points.locate_cells(peaks, newest - timedelta(hours=back), http, cfg)
                for area, peaks in peaks_by_area.items()
            }
        except hrrr.NotPublished:
            continue
        for area, cells in found.items():
            points.save_cells(path, area, cells)
            for slug, c in cells.items():
                print(f"{slug}: cell {c['cell']} at {c['lat']}, {c['lon']}, ground {c['ground_m']:.0f} m")
        return
    raise OSError("no HRRR cycle from 2 to 7 hours ago is published")


def cmd_cells(args, cfg):
    _locate({args.area: config.area_peaks(cfg, args.area)}, CELLS, cfg)


def cmd_avy_cells(args, cfg):
    _locate({z.slug: trainzones.peak_tuples(z) for z in trainzones.load_zones().values()}, AVY_CELLS, cfg)


def cmd_run(args, cfg):
    failed = False
    tables = {}
    for area in args.area or config.area_names(cfg):
        try:
            tables[area] = load_tables(area, cfg)
        except (ValueError, OSError) as e:
            print(f"socal-snow: {area}: {e}", file=sys.stderr)
            failed = True
    cells = {area: t.cells for area, t in tables.items()}
    north = {area: t.grid_north for area, t in tables.items()}
    http = hrrr.Http(cfg.hrrr.timeout_s, cfg.hrrr.retries)

    now = datetime.now(timezone.utc)
    newest_cycle = now.replace(minute=0, second=0, microsecond=0)

    def fetch_rows(valid):
        # an hour already past has no cycle after newest_cycle, so this serves analysed hours too
        return points.fetch_rows(valid, cells, north, http, cfg, newest_cycle)

    with Feed(fetch_rows, cfg.hrrr.hours_ahead, now + timedelta(hours=cfg.outlook.hours)) as feed:
        for area, t in tables.items():
            fetch_row = partial(feed.row, area)
            try:
                status = run.run_area(
                    area,
                    args.data,
                    now,
                    cfg,
                    t.zones,
                    t.ground_m,
                    fetch_row,
                    config.model_stamp(),
                    args.max_hours or cfg.run.max_hours,
                    fetch_forecast=fetch_row,
                )
            except (ValueError, OSError, hrrr.GridChanged) as e:
                print(f"socal-snow: {area}: {e}", file=sys.stderr)
                failed = True
                continue
            failed |= _stuck(area, status)
            if args.cache:
                failed |= not _ensemble(area, args, cfg, t, fetch_row)
    _write_overview(args.data, now, cfg)
    return int(failed)


def _ensemble(area, args, cfg, tables, fetch_row):
    """The area's ensemble, after its run. A failure here is said and leaves what the run published."""
    try:
        ensemble.run_area(area, args.data, args.cache, cfg, tables.zones, tables.ground_m, config.model_stamp(),
                          fetch_forecast=fetch_row)  # fmt: skip
    except (ValueError, OSError, hrrr.GridChanged) as e:
        print(f"socal-snow: {area}: ensemble: {e}", file=sys.stderr)
        return False
    return True


def _write_overview(data_dir, now, cfg):
    """Every configured area from what is published, whether or not this run reached it."""
    levels = run.levels(load_params(), cfg)
    entries = {}
    for area in config.area_names(cfg):
        newest = store.read_latest(data_dir, area)
        records = []
        if newest:
            last = parse_time(newest["valid"])
            records = store.read_hours(data_dir, area, last - timedelta(days=cfg.overview.days), last)
        entries[area] = overview.entry(records, levels, cfg)
    store.write_overview(data_dir, overview.document(entries, now, levels))


def _stuck(area, status):
    """Say where an area's run got to. True when it is behind and gained nothing."""
    if status["stale"] and status["hours_added"] == 0:
        # exit non-zero so the scheduled job goes red instead of idling quietly behind
        print(f"socal-snow: {area} is stuck at {status['last_valid']}, lag {status['lag_h']} h", file=sys.stderr)
        return True
    if status["last_valid"] is None:
        print(f"{area}: the season has not started")
    else:
        print(f"{area}: {status['last_valid']}, +{status['hours_added']} h, lag {status['lag_h']} h")
    return False


def _time(text, option):
    try:
        return parse_time(text)
    except ValueError:
        raise ValueError(f"{option} {text!r} is not a time like 2017-01-20T00:00Z") from None


def _archive(args, slugs, cells, north, cfg):
    """Archive the hours an archive command was asked for; each argument after args is by area."""
    start, end = _time(args.start, "--from"), _time(args.end, "--to")
    if start.minute or end.minute:
        raise ValueError("--from and --to have to be on the hour, like 2017-01-20T00:00Z")
    if start > end:
        raise ValueError(f"--from {args.start} is after --to {args.end}")
    http = hrrr.Http(cfg.hrrr.timeout_s, cfg.hrrr.retries)

    def fetch_rows(valid):
        return points.fetch_rows(valid, cells, north, http, cfg)

    c = archive.archive_range(args.data, slugs, start, end, fetch_rows)
    print(
        f"{args.start} to {args.end}: {c['added']} added, {c['filled']} filled, "
        f"{c['present']} already there, {c['open_gap_h']} left unfilled"
    )


def cmd_archive(args, cfg):
    tables = {area: load_tables(area, cfg) for area in args.area or config.area_names(cfg)}
    _archive(
        args,
        {area: t.zones.slugs for area, t in tables.items()},
        {area: t.cells for area, t in tables.items()},
        {area: t.grid_north for area, t in tables.items()},
        cfg,
    )


def cmd_avy_archive(args, cfg):
    slugs = _known_zones(args.zone)
    if not os.path.exists(AVY_CELLS):
        raise ValueError(f"{AVY_CELLS} is missing; run: socal-snow avy-cells")
    cells, north = {}, {}
    for zone, names in slugs.items():
        cells[zone], _, north[zone] = points.load_cells(AVY_CELLS, zone, names)
    _archive(args, slugs, cells, north, cfg)


def _known_zones(asked):
    known = trainzones.load_zones()
    unknown = [z for z in asked or [] if z not in known]
    if unknown:
        raise ValueError(f"no training zone named {unknown[0]!r}; known zones: {sorted(known)}")
    return {z: [p.slug for p in known[z].points] for z in asked or known}


def _socal_areas(asked, cfg):
    return {a: [p[0] for p in config.area_peaks(cfg, a)] for a in asked or config.area_names(cfg)}


def cmd_avy_days(args, cfg):
    socal = args.set == "socal"
    slugs = _socal_areas(args.zone, cfg) if socal else _known_zones(args.zone)
    with open(AVY_TREELINE, encoding="utf-8") as f:
        heights = json.load(f)
    missing = [z for z in slugs if z not in heights]
    if missing:
        raise ValueError(f"{AVY_TREELINE} has no heights for {missing[0]}; run: socal-snow avy-treeline")
    params = load_params()
    for zone, names in slugs.items():
        _, ground, _ = points.load_cells(CELLS if socal else AVY_CELLS, zone, names)
        _write_days(args.out, zone, daytable.table(args.data, zone, ground, _moved(heights[zone], args.shift_m), cfg, params))


def _moved(entry, by_m):
    return {"bands_m": {b: None if h is None else h + by_m for b, h in entry["bands_m"].items()}}


def cmd_avy_members(args, cfg):
    with open(AVY_TREELINE, encoding="utf-8") as f:
        heights = json.load(f)
    params = load_params()
    for area, names in _socal_areas(args.area, cfg).items():
        _, ground, _ = points.load_cells(CELLS, area, names)
        reached = daytable.bands(heights[area])
        rows = points.load_rows(args.data, area, *daytable.span(args.data, area))
        found = members.member_days(rows, ground, np.array([h for _, h in reached]), cfg, params, cfg.avy.day_start_h)
        for m, days in enumerate(found):
            write_atomic(os.path.join(args.out, f"{m:02d}", f"{area}.csv"), daytable.text(days, reached))
        print(f"{area}: {len(found)} members, {len(found[0]) // len(reached)} days", flush=True)


def _snow_looks(data_dir, tables, cfg):
    """Each area and band's daily series beside what the satellite saw of it, over every winter."""
    settings = snowcover.load_settings()
    with open(AVY_TREELINE, encoding="utf-8") as f:
        heights = json.load(f)
    pairs = []
    for area, text in tables.items():
        cells = load_tables(area, cfg).zones.cells
        seen = [o for year in cfg.hindcast.winters for o in snowcover.load_winter(data_dir, area, year)]
        for band, s in daytable.series(text).items():
            pairs.append((s, snowstore.looks(seen, cells, heights[area]["bands_m"][band], settings, cfg)))
    return pairs, settings


def _part(share):
    return "none" if share is None else f"{share:.1%}"


def cmd_avy_snowstore(args, cfg):
    pairs, settings = _snow_looks(args.archive, _tables(args.days, config.area_names(cfg)), cfg)
    checks = {k / 10: snowstore.check(pairs, k / 10, settings, cfg) for k in range(5, 31)}
    for melt, c in checks.items():
        print(f"{melt:.1f} mm: " + ", ".join(f"{t} keeps {_part(v['kept'])} of {v['snow']}, finds {_part(v['found'])} of {v['bare']} bare" for t, v in c.items()))
    print(f"fastest that keeps {cfg.avy.melt_keep:.0%}: {snowstore.fastest(checks, cfg.avy.melt_keep)}; set to {cfg.avy.melt_mm_per_c_day}")


def cmd_avy_socal_report(args, cfg):
    folders = [os.path.join(args.members, f"{m:02d}") for m in range(cfg.ensemble.members)]
    each = [_tables(folder, config.area_names(cfg)) for folder in folders]
    forest = Forest.load(os.path.join(args.model, "level.npz"))
    with open(os.path.join(args.model, "model.json"), encoding="utf-8") as f:
        made = json.load(f)
    with open(args.index, encoding="utf-8") as f:
        index = json.load(f)["skill"]["index"]
    pairs, settings = _snow_looks(args.archive, each[0], cfg)
    r = socalreport.build(
        {area: [tables[area] for tables in each] for area in each[0]}, forest, made, events.load_events(cfg=cfg),
        snowstore.check(pairs, cfg.avy.melt_mm_per_c_day, settings, cfg), index, cfg,
    )  # fmt: skip
    write_atomic(os.path.join(args.out, "avy-socal.md"), socalreport.markdown(r))
    write_atomic(os.path.join(args.out, "avy-socal.json"), json.dumps(r, indent=1) + "\n")
    print(socalreport.opening(r))


def cmd_avy_run(args, cfg):
    with open(AVY_TREELINE, encoding="utf-8") as f:
        heights = json.load(f)
    with open(os.path.join(args.model, "model.json"), encoding="utf-8") as f:
        made = json.load(f)
    forests = {name: Forest.load(os.path.join(args.model, f"{name}.npz")) for name in made["models"]}
    judges = {"storm": shown.storm(made["storm_levels"]), "model": shown.model(forests.pop("level"))}
    stamp = {"learned_from": made["source"], "inputs": made["inputs"][:12], "ingest": config.model_stamp()["ingest"]}
    params, now = load_params(), datetime.now(timezone.utc)
    found = {a: points.load_cells(CELLS, a, names) for a, names in _socal_areas(args.area, cfg).items()}
    cells, north = {a: c for a, (c, _, _) in found.items()}, {a: n for a, (_, _, n) in found.items()}
    http, newest_cycle = hrrr.Http(cfg.hrrr.timeout_s, cfg.hrrr.retries), now.replace(minute=0, second=0, microsecond=0)
    last = live.ends(live.day_of(now, cfg) + timedelta(days=1), cfg)
    failed = False
    with Feed(lambda valid: points.fetch_rows(valid, cells, north, http, cfg, newest_cycle), cfg.hrrr.hours_ahead, last) as feed:
        for area, (_, ground, _) in found.items():
            try:
                rows = points.load_rows(args.data, area, config.season_start(cfg), now)
                if not rows:
                    raise ValueError(f"{args.data} has no hours for this season")
                ahead = live.forecast_rows(rows[-1].valid, last, partial(feed.row, area))
                doc = live.document(area, rows, ahead, now, heights[area], ground, judges, forests, stamp, cfg, params)
                live.write(args.out, doc)
            # a points file with a broken hour raises a KeyError or TypeError, and the other areas still have theirs
            except (ValueError, OSError, KeyError, TypeError, hrrr.GridChanged) as e:
                print(f"socal-snow: {area}: {type(e).__name__}: {e}", file=sys.stderr)
                failed = True
                continue
            print(f"{area}: {len(doc['days'])} days, {len(ahead)} forecast hours", flush=True)
    return int(failed)


def _write_days(folder, zone, text):
    write_atomic(os.path.join(folder, f"{zone}.csv"), text)
    hours = {line.split(",")[0]: int(line.split(",")[3]) for line in text.splitlines()[1:]}
    print(f"{zone}: {len(hours)} days, {sum(h < 24 for h in hours.values())} of them short of 24 hours")


def _zone_of_center():
    by_center = {}
    for z in trainzones.load_zones().values():
        if by_center.setdefault(z.center, z.slug) != z.slug:
            raise ValueError(f"zones {by_center[z.center]} and {z.slug} both use center {z.center}")
    return by_center


def _tables(folder, zones):
    tables = {}
    for slug in zones:
        path = os.path.join(folder, f"{slug}.csv")
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                tables[slug] = f.read()
    if not tables:
        raise ValueError(f"{folder} holds no daily tables; run: socal-snow avy-days")
    return tables


def _say_joined(c):
    print(
        f"{c['joined']} joined, {c['no_weather']} with no weather, {c['short_day']} on a short weather day, "
        f"{c['no_rating']} with no rating given, {c['other_center']} from other centers, "
        f"{c['unrated_weather']} full weather lines with no rating"
    )


def cmd_avy_join(args, cfg):
    by_center = _zone_of_center()
    tables = _tables(args.days, by_center.values())
    rows, c = join.join(labels.read_labels(args.labels), tables, by_center)
    _say_joined(c)
    if not rows:
        raise ValueError(f"no rating lined up with weather, so {args.out} was not written")
    write_atomic(args.out, join.to_csv(rows))


def cmd_avy_incidents(args, cfg):
    tables = _tables(args.days, config.area_names(cfg))
    flags = incidents.model_flags(tables, Forest.load(args.model), cfg) if args.model else incidents.storm_flags(tables, cfg)
    outcomes, s = incidents.score(flags, events.load_events(cfg=cfg), cfg)
    for o in outcomes:
        print(f"{o.event.id}: {o.status}" + (f", {o.why}" if o.why else ""))
    if not s.events:
        raise ValueError(f"{args.days} has no weather for any avalanche on record")
    print(f"{'model' if args.model else 'storm rule'}: {s.hits} of {s.events}, {s.expected_any_date:.1f} expected on any winter date, skill {s.skill_any_date:+.2f}")


def cmd_avy_train(args, cfg):
    # scikit-learn comes with the train extra, which nothing that runs hourly installs
    from .avy import train, trainreport

    if args.source == "norway":
        # each region is its own center in avy-norway-ratings' file, and NORA3 has no sunlight to show
        by_center, names = {r: r for r in _norway_cells(None)}, tuple(n for n in features.NAMES if n != "sun")
    else:
        by_center, names = _zone_of_center(), features.NAMES
    tables, low, high = (_tables(folder, by_center.values()) for folder in (args.days, args.low, args.high))
    rows, c = join.join(labels.read_labels(args.labels), tables, by_center)
    _say_joined(c)
    ex = train.examples(rows, tables, cfg, moved={"lower": low, "higher": high}, names=names)
    r = trainreport.build(ex, c, cfg, args.source)
    models = dict.fromkeys(("level", *train.GROUPS))
    models["level"] = train.fit(ex.x, ex.level, cfg, names)
    models |= {g: train.fit(ex.x, named.astype(int), cfg, names) for g, named in ex.problems.items() if named.any()}
    with open(args.labels, "rb") as f:
        made = trainreport.inputs_hash(f.read(), tables, low, high)
    write_atomic(os.path.join(args.out, "report.json"), json.dumps(r, indent=1) + "\n")
    write_atomic(os.path.join(args.out, "report.md"), trainreport.markdown(r))
    for name, forest in models.items():
        path = os.path.join(args.models, f"{name}.npz")
        if forest:
            forest.save(path)
        elif os.path.exists(path):
            os.remove(path)
    # Norway's level reaches the lower bands only on days the danger did, so those ratings run high
    pairs = train.storm_pairs(ex, "above" if args.source == "norway" else None)
    doc = {"notice": config.NOTICE, "models": [n for n, forest in models.items() if forest],
           "learned_with": train.LIBRARY, "source": args.source, "features": list(names), "rows": len(ex.level),
           "storm_levels": pairs, "inputs": made, "rules": r["rules"], "verdict": r["verdict"]}  # fmt: skip
    write_atomic(os.path.join(args.models, "model.json"), json.dumps(doc, indent=1) + "\n")
    print(trainreport.opening(r))


def _norway_http(cfg):
    return hrrr.Http(cfg.norway.timeout_s, cfg.norway.retries, retry_missing=True)


def cmd_avy_norway_points(args, cfg):
    doc = norway.find_points(_norway_http(cfg), cfg, dataclasses.asdict(cfg.norway_regions))
    write_atomic(AVY_NORWAY, json.dumps(doc, indent=1) + "\n")
    for slug, r in doc.items():
        print(f"{slug}: {len(r['points'])} points, {', '.join(str(round(p['ground_m'])) for p in r['points'])} m")


def _norway_cells(asked):
    with open(AVY_NORWAY, encoding="utf-8") as f:
        known = json.load(f)
    unknown = [r for r in asked or [] if r not in known]
    if unknown:
        raise ValueError(f"no Norwegian region named {unknown[0]!r}; known regions: {sorted(known)}")
    return {r: [(p["row"], p["column"]) for p in known[r]["points"]] for r in asked or known}


def cmd_avy_norway_archive(args, cfg):
    cells, http, missed = _norway_cells(args.region), _norway_http(cfg), []
    for winter in range(args.first_winter, args.last_winter + 1):
        for year, month in nora.winter_months(winter):
            # one month for every region before the next: the server is slow only to open a file
            for slug, where in cells.items():
                path, what = nora.month_path(args.data, slug, year, month), f"{year}-{month:02d} {slug}"
                if os.path.exists(path):
                    continue
                try:
                    got = nora.fetch_month(http, year, month, where, cfg)
                except OSError as e:
                    missed.append(what)
                    print(f"socal-snow: {what}: {e}", file=sys.stderr, flush=True)
                    continue
                nora.save(path, got, where)
                print(what, flush=True)
    if missed:
        print(f"socal-snow: {len(missed)} not fetched: {', '.join(missed)}", file=sys.stderr)
    return 1 if missed else 0


def cmd_avy_norway_ratings(args, cfg):
    with open(AVY_NORWAY_TREELINE, encoding="utf-8") as f:
        heights = json.load(f)
    numbers, http, lines = dataclasses.asdict(cfg.norway_regions), _norway_http(cfg), []
    for slug in _norway_cells(args.region):
        for winter in range(args.first_winter, args.last_winter + 1):
            path = os.path.join(args.raw, slug, f"{winter}.json")
            if not os.path.exists(path):
                if date(winter + 1, 4, 30) >= date.today():
                    raise ValueError(f"the winter of {winter} is not over, so its ratings are not all there to keep")
                got = varsom.fetch(http, numbers[slug], f"{winter}-11-01", f"{winter + 1}-04-30", cfg)
                write_atomic(path, json.dumps(got) + "\n")
                time.sleep(cfg.norway.pause_s)
            with open(path, encoding="utf-8") as f:
                lines += varsom.rows(slug, json.load(f), heights[slug]["bands_m"])
    write_atomic(args.out, varsom.to_csv(lines))
    print(f"{len(lines)} ratings, one per region, day and band, in {args.out}")


def cmd_avy_norway_days(args, cfg):
    with open(AVY_NORWAY, encoding="utf-8") as f:
        places = json.load(f)
    with open(AVY_NORWAY_TREELINE, encoding="utf-8") as f:
        heights = json.load(f)
    params = load_params()
    for slug, cells in _norway_cells(args.region).items():
        ground = np.array([p["ground_m"] for p in places[slug]["points"]])
        reached = daytable.bands(_moved(heights[slug], args.shift_m))
        days = nora.region_days(nora.load_all(args.data, slug, cells), ground, np.array([h for _, h in reached]), cfg, params)
        _write_days(args.out, slug, daytable.text(days, reached))


def cmd_avy_treeline(args, cfg):
    if args.set == "norway":
        with open(AVY_NORWAY, encoding="utf-8") as f:
            groups = {slug: [(p["lat"], p["lon"]) for p in r["points"]] for slug, r in json.load(f).items()}
        cfg = dataclasses.replace(cfg, treeline=dataclasses.replace(cfg.treeline, half_width_m=cfg.norway.half_width_m))
        return _write_treelines(AVY_NORWAY_TREELINE, groups, args.cache, cfg)
    groups = {z.slug: [(p.lat, p.lon) for p in z.points] for z in trainzones.load_zones().values()}
    for area in config.area_names(cfg):
        groups[area] = [(p[3], p[4]) for p in config.area_peaks(cfg, area)]
    _write_treelines(AVY_TREELINE, groups, args.cache, cfg)


def _write_treelines(path, groups, cache, cfg):
    http = hrrr.Http(cfg.hrrr.timeout_s, cfg.hrrr.retries)
    doc = {}
    for name, where in groups.items():
        elev, cover = treeline.zone_cells(where, cache, http, cfg)
        centres, share = treeline.tree_profile(elev, cover, cfg)
        line = treeline.treeline_m(centres, share, cfg)
        top = float(elev.max())
        doc[name] = {
            "treeline_m": None if line is None else round(line),
            "top_m": top,
            "bands_m": {b: None if h is None else round(h) for b, h in treeline.band_heights(line, top, cfg).items()},
            "profile": {"centres_m": centres.tolist(), "tree_share": [round(float(v), 3) for v in share]},
        }
        print(f"{name}: " + ("forest to the top" if line is None else f"treeline {line:.0f} m") + f", terrain to {top:.0f} m")
    write_atomic(path, json.dumps(doc, indent=1, sort_keys=True) + "\n")


def cmd_snowcover(args, cfg):
    settings = snowcover.load_settings()
    http = hrrr.Http(cfg.hrrr.timeout_s, cfg.hrrr.retries)
    layouts = {}
    for area in args.areas or config.area_names(cfg):
        tables = load_tables(area, cfg)
        cells = zonecells.cells_for(config.area_peaks(cfg, area), tables.zones, args.terrain, cfg)
        for year in args.winters:
            c = snowcover.archive_winter(args.data, area, year, cells, tables.zones, http, cfg, settings, layouts)
            print(
                f"{area} {year}-{(year + 1) % 100:02d}: {c['added']} added ({c['no_index']} without an index), "
                f"{c['present']} already there, {c['missing']} missing, {c['skipped']} on another grid, "
                f"{c['unreadable']} unreadable"
            )


def _now():
    return datetime.now(timezone.utc)


def _read_json(path, default):
    if not os.path.exists(path):
        return default
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def cmd_observations(args, cfg):
    try:
        body = hrrr.Http(cfg.hrrr.timeout_s, 2).get(args.url)
    except hrrr.NotPublished:
        raise OSError(f"{args.url}: not found") from None
    try:
        export = json.loads(body)
    except ValueError:
        raise ValueError(f"{args.url}: the answer is not JSON") from None
    # nothing about a single report is written anywhere: every run pairs the export afresh and keeps the counts
    rows = fieldobs.sync(export, partial(store.read_hours, args.data), run.levels(load_params(), cfg), cfg)
    path = os.path.join(args.data, "observations", "summary.json")
    made = fieldobs.summary(rows, _now())
    was = _read_json(path, {})
    if {**was, "made": None} != {**made, "made": None}:
        write_atomic(path, json.dumps(made, indent=1, sort_keys=True) + "\n")
        write_atomic(os.path.join(args.data, "observations", "report.md"), fieldobs.to_markdown(made))
    print(f"observations: {made['reports']} in the export, {made['paired']} paired")


def cmd_report(args, cfg):
    tables = {area: load_tables(area, cfg) for area in config.area_names(cfg)}
    result = report.build(args.data, cfg, load_params(), tables, events.load_events(cfg=cfg), config.model_stamp())
    write_atomic(os.path.join(args.out, "hindcast.md"), report.to_markdown(result))
    write_atomic(os.path.join(args.out, "hindcast.json"), json.dumps(result, indent=1) + "\n")
    print(f"wrote hindcast.md and hindcast.json to {args.out}")


def cmd_index_report(args, cfg):
    tables = {area: load_tables(area, cfg) for area in config.area_names(cfg)}
    result = indexreport.build(args.data, cfg, load_params(), tables, events.load_events(cfg=cfg), config.model_stamp())
    write_atomic(os.path.join(args.out, "index.md"), indexreport.to_markdown(result))
    write_atomic(os.path.join(args.out, "index.json"), json.dumps(result, indent=1) + "\n")
    print(f"wrote index.md and index.json to {args.out}")


def cmd_cover_report(args, cfg):
    tables = {area: load_tables(area, cfg) for area in config.area_names(cfg)}
    result = coverreport.build(args.data, cfg, load_params(), tables, snowcover.load_settings(), config.model_stamp())
    write_atomic(os.path.join(args.out, "snowcover.md"), coverreport.to_markdown(result))
    write_atomic(os.path.join(args.out, "snowcover.json"), json.dumps(result, indent=1) + "\n")
    print(f"wrote snowcover.md and snowcover.json to {args.out}")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="socal-snow", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("zones", help="build an area's zone tables from terrain tiles")
    p.add_argument("--area", required=True)
    p.add_argument("--cache", default=os.path.join("data-local", "tiles"), help="where to keep downloaded tiles")
    p.set_defaults(run=cmd_zones)
    p = sub.add_parser("cells", help="find the HRRR grid cell nearest each of an area's peaks")
    p.add_argument("--area", required=True)
    p.set_defaults(run=cmd_cells)
    p = sub.add_parser("run", help="bring every area's archive, model state and published hours up to now")
    p.add_argument("--area", action="append", help="an area to run; repeat for more (default: all)")
    p.add_argument("--data", required=True, help="folder holding points/, state/, out/ and status.json")
    p.add_argument("--max-hours", type=int, help="most hours to catch up in this run")
    p.add_argument("--cache", help="folder to keep the ensemble's members in between runs; without it no ensemble is run")
    p.set_defaults(run=cmd_run)
    p = sub.add_parser("archive", help="archive HRRR values for a stretch of past hours, for every area at once")
    p.add_argument("--data", required=True, help="folder holding points/")
    p.add_argument("--from", dest="start", required=True, help="first hour, like 2017-01-20T00:00Z")
    p.add_argument("--to", dest="end", required=True, help="last hour, inclusive")
    p.add_argument("--area", action="append", help="an area to archive; repeat for more (default: all)")
    p.set_defaults(run=cmd_archive)
    p = sub.add_parser("avy-cells", help="find the HRRR grid cell nearest each point of the training zones")
    p.set_defaults(run=cmd_avy_cells)
    p = sub.add_parser("avy-archive", help="archive HRRR values for a stretch of past hours at the training zones")
    p.add_argument("--data", required=True, help="folder holding points/")
    p.add_argument("--from", dest="start", required=True, help="first hour, like 2017-01-20T00:00Z")
    p.add_argument("--to", dest="end", required=True, help="last hour, inclusive")
    p.add_argument("--zone", action="append", help="a zone to archive; repeat for more (default: all)")
    p.set_defaults(run=cmd_avy_archive)
    p = sub.add_parser("avy-days", help="write each zone's archived weather as a daily table per band")
    p.add_argument("--set", choices=("training", "socal"), default="training", help="the training zones or the SoCal areas")
    p.add_argument("--data", required=True, help="folder holding points/")
    p.add_argument("--out", required=True, help="folder to write <zone>.csv into")
    p.add_argument("--zone", action="append", help="a zone or area of the set; repeat for more (default: all)")
    p.add_argument("--shift-m", type=float, default=0.0, help="move every band up by this many metres, to see what it changes")
    p.set_defaults(run=cmd_avy_days)
    p = sub.add_parser("avy-join", help="line the forecasters' ratings up with the daily weather tables")
    p.add_argument("--labels", required=True, help="the ratings file; private, never commit it")
    p.add_argument("--days", required=True, help="folder of <zone>.csv from avy-days")
    p.add_argument("--out", required=True, help="file to write; keep it out of the repo, it holds the ratings")
    p.set_defaults(run=cmd_avy_join)
    p = sub.add_parser("avy-incidents", help="set the storm rule's calls for the SoCal areas against the avalanches on record")
    p.add_argument("--days", required=True, help="folder of <area>.csv from avy-days --set socal")
    p.add_argument("--model", help="a level.npz from avy-train to score in the storm rule's place")
    p.set_defaults(run=cmd_avy_incidents)
    p = sub.add_parser("avy-train", help="learn the forecasters' levels from weather and report how well (needs the train extra)")
    p.add_argument("--source", choices=("us", "norway"), default="us", help="whose ratings and weather these are")
    p.add_argument("--labels", required=True, help="the ratings file; private, never commit it")
    p.add_argument("--days", required=True, help="folder of <zone>.csv from avy-days")
    p.add_argument("--low", required=True, help="the same from avy-days --shift-m -150")
    p.add_argument("--high", required=True, help="the same from avy-days --shift-m 150")
    p.add_argument("--out", required=True, help="folder for the report")
    p.add_argument("--models", default=os.path.join("data-local", "avy-models"),
                   help="folder for the trained models; private until the center whose ratings they learned agrees")
    p.set_defaults(run=cmd_avy_train)
    p = sub.add_parser("avy-norway-points", help="pick the weather model cells that stand for each Norwegian region")
    p.set_defaults(run=cmd_avy_norway_points)
    p = sub.add_parser("avy-members", help="write each SoCal area's daily weather for every member of the ensemble")
    p.add_argument("--data", required=True, help="folder holding points/")
    p.add_argument("--out", required=True, help="folder to write <member>/<area>.csv into")
    p.add_argument("--area", action="append", help="an area; repeat for more (default: all)")
    p.set_defaults(run=cmd_avy_members)
    p = sub.add_parser("avy-run", help="write the avalanche level for today and tomorrow in each SoCal area")
    p.add_argument("--data", required=True, help="folder holding points/, as the hourly run leaves it")
    p.add_argument("--out", required=True, help="folder to write level/ into")
    p.add_argument("--area", action="append", help="an area; repeat for more (default: all)")
    p.add_argument("--model", default=AVY_MODEL, help="folder from avy-train --models")
    p.set_defaults(run=cmd_avy_run)
    p = sub.add_parser("avy-snowstore", help="set the snow on the ground beside the satellite's, for a range of melts")
    p.add_argument("--days", required=True, help="folder of <area>.csv from avy-days --set socal")
    p.add_argument("--archive", required=True, help="folder holding snowcover/")
    p.set_defaults(run=cmd_avy_snowstore)
    p = sub.add_parser("avy-socal-report", help="show a level on every archived SoCal day and score it on the avalanches there")
    p.add_argument("--members", required=True, help="folder from avy-members")
    p.add_argument("--archive", required=True, help="folder holding snowcover/")
    p.add_argument("--model", default=AVY_MODEL, help="folder from avy-train --models")
    p.add_argument("--index", default=os.path.join("docs", "index.json"), help="index.json from index-report, for its score")
    p.add_argument("--out", required=True, help="folder to write avy-socal.md and avy-socal.json into")
    p.set_defaults(run=cmd_avy_socal_report)
    p = sub.add_parser("avy-norway-archive", help="archive MET Norway's past weather at those cells, skipping months already there")
    p.add_argument("--data", required=True, help="folder for <region>/<month>.npz")
    p.add_argument("--first-winter", type=int, required=True, help="the year it began in, 2016 or later")
    p.add_argument("--last-winter", type=int, required=True)
    p.add_argument("--region", action="append", help="a region to archive; repeat for more (default: all)")
    p.set_defaults(run=cmd_avy_norway_archive)
    p = sub.add_parser("avy-norway-ratings", help="fetch Norway's published danger ratings (NLOD) as a ratings file")
    p.add_argument("--raw", required=True, help="folder to keep the answers in; keep it out of the repo")
    p.add_argument("--out", required=True, help="ratings file to write; keep it out of the repo")
    p.add_argument("--first-winter", type=int, required=True, help="the year it began in, 2016 or later")
    p.add_argument("--last-winter", type=int, required=True)
    p.add_argument("--region", action="append", help="a region; repeat for more (default: all)")
    p.set_defaults(run=cmd_avy_norway_ratings)
    p = sub.add_parser("avy-norway-days", help="write each Norwegian region's archived weather as a daily table per band")
    p.add_argument("--data", required=True, help="folder from avy-norway-archive")
    p.add_argument("--out", required=True, help="folder to write <region>.csv into")
    p.add_argument("--region", action="append", help="a region; repeat for more (default: all)")
    p.add_argument("--shift-m", type=float, default=0.0, help="move every band up by this many metres, to see what it changes")
    p.set_defaults(run=cmd_avy_norway_days)
    p = sub.add_parser("avy-treeline", help="work out where treeline is in each training zone and area")
    p.add_argument("--set", choices=("ours", "norway"), default="ours", help="the US zones and SoCal areas, or Norway's regions")
    p.add_argument("--cache", default=os.path.join("data-local", "tiles"), help="where to keep downloaded tiles")
    p.set_defaults(run=cmd_avy_treeline)
    p = sub.add_parser("snowcover", help="archive what Sentinel-2 saw on each zone, for whole winters")
    p.add_argument("--data", required=True, help="folder holding snowcover/")
    p.add_argument("--terrain", default=os.path.join("data-local", "tiles"), help="where to keep downloaded tiles")
    p.add_argument("--winters", type=int, nargs="+", required=True, help="the years the winters start in")
    p.add_argument("--areas", nargs="+", help="areas to archive (default: all)")
    p.set_defaults(run=cmd_snowcover)
    p = sub.add_parser("observations", help="set Kickstep Community's field reports beside the published hours")
    p.add_argument("--data", required=True, help="folder holding out/; the counts go to observations/ in it")
    p.add_argument("--url", default=fieldobs.EXPORT_URL, help="where the export is")
    p.set_defaults(run=cmd_observations)
    p = sub.add_parser("report", help="replay the archived winters and write the hindcast report")
    p.add_argument("--data", required=True, help="a checkout of the hindcast branch")
    p.add_argument("--out", required=True, help="folder to write hindcast.md and hindcast.json into")
    p.set_defaults(run=cmd_report)
    p = sub.add_parser("terrain-map", help="build each peak's slope and zone picture for the map")
    p.add_argument("--cache", default=os.path.join("data-local", "tiles"), help="where to keep downloaded tiles")
    p.add_argument("--out", default=os.path.join("site", "public", "terrain"), help="folder for the pictures")
    p.add_argument("--facts", default=os.path.join("site", "src", "terrain.json"), help="file for corners and slope facts")
    p.set_defaults(run=cmd_terrain_map)
    p = sub.add_parser("index-report", help="replay the archived winters with the ensemble and test the danger index")
    p.add_argument("--data", required=True, help="a checkout of the hindcast branch")
    p.add_argument("--out", required=True, help="folder to write index.md and index.json into")
    p.set_defaults(run=cmd_index_report)
    p = sub.add_parser("cover-report", help="replay the archived winters and set their snow cover beside the scenes")
    p.add_argument("--data", required=True, help="a checkout of the hindcast branch")
    p.add_argument("--out", required=True, help="folder to write snowcover.md and snowcover.json into")
    p.set_defaults(run=cmd_cover_report)
    args = parser.parse_args(argv)
    try:
        return args.run(args, config.load_config()) or 0
    except (ValueError, OSError, hrrr.GridChanged) as e:
        print(f"socal-snow: {e}", file=sys.stderr)
        return 1
    return 0
