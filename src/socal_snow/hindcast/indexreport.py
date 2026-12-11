"""Replay every archived winter with the ensemble and set the danger index beside the storm baseline."""

import dataclasses

import numpy as np
from socal_snowpack.state import empty_state

from .. import config, dangerindex, ensemble, points
from . import report
from .archive import HOUR, winter_bounds
from .replay import whole_days
from .score import skill

KEY = "index"
LEVELS = 6  # 0, no index, and 1 to 5


def replay_index(rows, zones, ground_m, cfg, params):
    """The index hour by hour, (H, P, NB, 8), from an empty snowpack through consecutive archive rows."""
    peaks = len(zones.slugs)
    state = empty_state((cfg.ensemble.members, peaks), params)
    recent = dangerindex.start(peaks, cfg)
    found = np.zeros((len(rows) - 1, *zones.cells.shape), np.int8)
    for i, (prev, row) in enumerate(zip(rows, rows[1:])):
        state, forcing, out = ensemble.advance(state, prev, row, zones, ground_m, cfg, params)
        recent = dangerindex.update(recent, *(ensemble.Published(part) for part in (forcing, out, state)), cfg)
        found[i] = dangerindex.index(dangerindex.members_level(out, cfg), dangerindex.floors(recent, cfg), False, cfg)
    return found


def _winter(data_dir, cfg, params, year, area, tables):
    """One area's winter with the index's day-highs and flags added to the single run's, and its numbers."""
    _, winter = report._replay_winter(data_dir, cfg, params, year, area, tables)
    numbers = {"winter": year, "area": area, "problem": None, "peak_days": 0, "flagged_peak_days": 0,
               "baseline_peak_days": 0, "share_by_level": [0.0] * LEVELS}  # fmt: skip
    if winter is None:
        numbers["problem"] = "no archive for this winter"
        return numbers, None
    start, end = winter_bounds(year, cfg)
    rows = points.load_rows(data_dir, area, start, end - HOUR)
    dates, by_day = whole_days([r.valid for r in rows[1:]], cfg)
    top = by_day(replay_index(rows, tables.zones, tables.ground_m, cfg, params)).max(axis=1)
    flag = top >= cfg.index.flag_at
    terrain = tables.zones.cells > 0
    counts = np.bincount(top[:, terrain].ravel(), minlength=LEVELS)

    def peak_days(zone_flag):
        return int((zone_flag & terrain).any(axis=(2, 3)).sum())

    numbers.update(
        peak_days=len(dates) * len(tables.zones.slugs),
        flagged_peak_days=peak_days(flag),
        baseline_peak_days=peak_days(winter.baseline),
        share_by_level=[float(c) / max(int(counts.sum()), 1) for c in counts],
    )
    days = dataclasses.replace(winter.days, index={**winter.days.index, KEY: top.astype(np.float32)})
    return numbers, dataclasses.replace(winter, days=days, flags={**winter.flags, KEY: flag})


def _verdict(index, baseline):
    if not index["events"]:
        return None
    if index["skill"] > baseline["skill"]:
        return "ahead of"
    return "level with" if index["skill"] == baseline["skill"] else "behind"


def build(data_dir, cfg, params, tables_by_area, events, stamp):
    """Everything the report says, as plain data."""
    numbers, winters = [], []
    for year in cfg.hindcast.winters:
        for area, tables in tables_by_area.items():
            n, winter = _winter(data_dir, cfg, params, year, area, tables)
            numbers.append(n)
            if winter:
                winters.append(winter)
    avalanches = [e for e in events if e.kind == "avalanche"]
    runs = report._runs(winters, lambda w: w.flags[KEY], params)
    base_runs = report._runs(winters, lambda w: w.baseline, params)
    matched = [(e, report._match(e, winters, KEY, cfg), report._match(e, winters, KEY, cfg, True)) for e in avalanches]
    outcomes = [
        {"id": e.id, "date": e.date.isoformat(), "area": e.area, "peak": e.peak, "summary": e.summary,
         "index": report._plain(index, runs, cfg), "baseline": report._plain(base, base_runs, cfg)}
        for e, index, base in matched
    ]  # fmt: skip
    scores = {
        "index": dataclasses.asdict(skill([index for _, index, _ in matched], runs, cfg)),
        "baseline": dataclasses.asdict(skill([base for _, _, base in matched], base_runs, cfg)),
    }
    i, h = cfg.index, cfg.hindcast
    rules = {"lines": list(i.lines), "percentile": i.percentile, "members": cfg.ensemble.members, "flag_at": i.flag_at,
             "snow_floor_mm": i.snow_floor_mm, "snow_floor_h": i.snow_floor_h, "wind_floor_ms": i.wind_floor_ms,
             "wind_floor_hours": i.wind_floor_hours, "warm_floor_h": i.warm_floor_h, "no_index_spread": i.no_index_spread,
             "match_days": h.match_days, "baseline_storm_mm": h.baseline_storm_mm,
             "baseline_window_days": h.baseline_window_days, "baseline_flag_days": h.baseline_flag_days,
             "min_events": h.min_events}  # fmt: skip
    return {"notice": config.NOTICE, "label": dangerindex.LABEL, "model": stamp, "rules": rules, "winters": numbers,
            "outcomes": outcomes, "skill": scores, "verdict": _verdict(scores["index"], scores["baseline"])}  # fmt: skip


def _by_winter(numbers):
    """The areas of each winter added up; the level shares weighted by each area's peak-days."""
    out = {}
    for n in numbers:
        w = out.setdefault(n["winter"], {"peak_days": 0, "flagged": 0, "baseline": 0, "levels": np.zeros(LEVELS), "problems": []})
        w["peak_days"] += n["peak_days"]
        w["flagged"] += n["flagged_peak_days"]
        w["baseline"] += n["baseline_peak_days"]
        w["levels"] += np.array(n["share_by_level"]) * n["peak_days"]
        if n["problem"]:
            w["problems"].append(f"{n['area']}: {n['problem']}")
    return out


def _opening(r):
    index, base = r["skill"]["index"], r["skill"]["baseline"]
    if r["verdict"] is None:
        return "The index is not shown on any page. On these winters no incident could be tested, so there is nothing to say about it yet."
    few = index["events"] < r["rules"]["min_events"]
    return (
        f"On {report._count(index['events'], 'avalanche incident', 'avalanche incidents')} the index is {r['verdict']} "
        f"the storm baseline: {index['hits']} hits with skill {report._signed(index['skill'])}, against {base['hits']} "
        f"with {report._signed(base['skill'])}"
        + (". That is too few to rely on either way." if few else ".")
        + " The index is not shown on any page."
    )


def to_markdown(r):
    """The report as Markdown."""
    rules, index, base = r["rules"], r["skill"]["index"], r["skill"]["baseline"]
    stamp = ", ".join(f"{k} {v}" for k, v in r["model"].items())
    lines = [
        "# The danger index on ten winters",
        "",
        f"> **{r['notice']}**",
        ">",
        f"> **{r['label']}**",
        "",
        _opening(r),
        "",
        "## What the index is",
        "",
        f"- The model is run {rules['members']} times with slightly different weather. In each run a zone's level is 1 to 5, from its highest problem index against the lines {', '.join(str(v) for v in rules['lines'])}.",
        f"- The index is the level of the run {rules['percentile']}% of the way up, so runs that disagree push it up and never down.",
        f"- It may not read 1 with {rules['snow_floor_mm']:.0f} mm of new snow water at the band in the last {rules['snow_floor_h']} hours, with {rules['wind_floor_hours']} or more hours of ridge wind at {rules['wind_floor_ms']:.0f} m/s on dry snow in that time, during rain on snow, or in the {rules['warm_floor_h']} hours from the first hour above freezing after such a snowfall. It reads 2 then.",
        f"- When the runs a fifth of the way in from each end are {rules['no_index_spread']} or more levels apart there is no index, written 0.",
        f"- Here a day is flagged on a peak when any steep zone reaches {rules['flag_at']} in any hour of the local day. Hits, chance and skill are worked out as in the [hindcast report](hindcast.md): an incident is a hit when its peak is flagged within {report._count(rules['match_days'], 'day', 'days')} of its date, and skill is hits less the hits random snowy dates would score, per incident.",
        f"- The storm baseline flags a peak and band when {rules['baseline_storm_mm']:.0f} mm of snow water falls within {report._count(rules['baseline_window_days'], 'day', 'days')}, that day and the next {rules['baseline_flag_days']}.",
        f"- No setting was changed after seeing these results. Model: {stamp}.",
        "",
        "## Skill against the baseline",
        "",
        "| method | incidents | hits | expected by chance | skill |",
        "|---|---|---|---|---|",
        f"| index | {index['events']} | {index['hits']} | {report._hits(index['expected'])} | {report._signed(index['skill'])} |",
        f"| storm baseline | {base['events']} | {base['hits']} | {report._hits(base['expected'])} | {report._signed(base['skill'])} |",
        "",
        "## Incidents",
        "",
        "| incident | date | index | highest index around it | chance | baseline |",
        "|---|---|---|---|---|---|",
    ]  # fmt: skip
    tested = [o for o in r["outcomes"] if o["index"]["status"] != "untested"]
    for o in tested:
        top = max((v for v in o["index"]["values"] if v is not None), default=0)
        lines.append(
            f"| {o['id']} | {o['date']} | {o['index']['status']} | {top:.0f} | {report._share(o['index']['chance'])} | {o['baseline']['status']} |"
        )
    lines += ["", "## Misses", ""]
    lines += [f"- {o['id']} ({o['date']}): {o['summary']}" for o in tested if o["index"]["status"] == "miss"] or [
        "The index flagged every incident it was tested on."
    ]
    lines += ["", "## Each winter", "",
              "Flagged peak-days, and the share of zone-days on steep ground whose highest index that day was each level. "
              "A zone-day counts as no index only when every hour of it had none.", "",
              "| winter | peak-days | index flagged | baseline flagged | no index all day | 1 | 2 | 3 | 4 | 5 | problems |",
              "|---|---|---|---|---|---|---|---|---|---|---|"]  # fmt: skip
    for year, w in sorted(_by_winter(r["winters"]).items()):
        shares = w["levels"] / max(w["peak_days"], 1)
        lines.append(
            f"| {year}-{(year + 1) % 100:02d} | {w['peak_days']} | {w['flagged']} | {w['baseline']} | "
            + " | ".join(report._share(float(s)) for s in shares)
            + f" | {'; '.join(w['problems']) or '-'} |"
        )
    lines += ["", "## Not tested", ""]
    lines += [f"- {o['id']} ({o['date']}): {o['index']['why']}. {o['summary']}" for o in r["outcomes"] if o["index"]["status"] == "untested"]
    lines += [
        "- Ice falls are not an avalanche index's to catch; the [hindcast report](hindcast.md) scores them on the surface.",
        "- The model cannot see cornices, gully cross-loading, rockfall, or a weak layer it failed to form. A hit does not mean it understood why a slope failed.",
        "",
    ]  # fmt: skip
    return "\n".join(lines)
