"""Replay every archived winter, match the documented incidents, and write up what came of it."""

from dataclasses import asdict, dataclass

import numpy as np
from socal_snowpack.grid import BAND_NAMES, PROBLEMS

from .. import config, points
from .archive import HOUR, winter_bounds
from .replay import daily, replay
from .score import Run, baseline_flags, chance, match, model_flags, skill, untested

CONCERNS = ("any", *PROBLEMS)


@dataclass(frozen=True)
class Winter:
    """One area over one winter, replayed."""

    year: int
    area: str
    zones: object
    days: object
    flags: dict
    baseline: np.ndarray


def _coverage(year, area, expected, rows):
    return {"winter": year, "area": area, "expected_hours": expected, "hours": len(rows), "filled_hours": 0,
            "problem": None, "precip_mm": 0.0, "snowfall_mm_by_band": [0.0] * len(BAND_NAMES), "peak_swe_mm": 0.0,
            "peak_days": 0, "flagged_peak_days": {k: 0 for k in (*CONCERNS, "ice")}, "baseline_peak_days": 0}  # fmt: skip


def _replay_winter(data_dir, cfg, params, year, area, tables):
    """Coverage numbers for one area's winter, and the replayed Winter (None if it could not be run)."""
    start, end = winter_bounds(year, cfg)
    rows = points.load_rows(data_dir, area, start, end - HOUR)
    cover = _coverage(year, area, round((end - start) / HOUR), rows)
    if len(rows) < 2:
        cover["problem"] = "no archive for this winter"
        return cover, None
    try:
        series = replay(rows, tables.zones, tables.ground_m, cfg, params)
    except ValueError as e:
        cover["problem"] = str(e)
        return cover, None
    days = daily(series, cfg)
    winter = Winter(year, area, tables.zones, days, model_flags(days, params), baseline_flags(days, cfg))
    terrain = tables.zones.cells > 0

    def peak_days(flag):
        return int((flag & terrain).any(axis=(2, 3)).sum())

    cover.update(
        filled_hours=int(series.filled.sum()),
        precip_mm=round(float(series.precip_mm.sum(axis=0).mean()), 1),
        snowfall_mm_by_band=[round(float(v), 1) for v in series.snow_mm.sum(axis=0)[..., 0].mean(axis=0)],
        peak_swe_mm=round(float(series.swe_mm.max()), 1),
        peak_days=len(days.dates) * len(tables.zones.slugs),
        flagged_peak_days={k: peak_days(f) for k, f in winter.flags.items()},
        baseline_peak_days=peak_days(winter.baseline),
    )
    return cover, winter


def _match(event, winters, key, cfg, use_baseline=False):
    """One incident against one concern's flags, in whichever replayed winter holds its date."""
    home = next((w for w in winters if w.area == event.area and event.date in w.days.dates), None)
    if home is None:
        return untested(event, event.why_not or f"the hindcast has no full day for {event.area} on that date")
    if use_baseline:
        return match(event, home.days, home.baseline, home.baseline.astype(np.float32), home.zones, cfg)
    values = home.days.ice.astype(np.float32) if key == "ice" else home.days.index[key]
    return match(event, home.days, home.flags[key], values, home.zones, cfg)


def _plain(outcome, runs, cfg):
    return {"status": outcome.status, "why": outcome.why, "peak_hit": outcome.peak_hit, "zone_hit": outcome.zone_hit,
            "chance": None if outcome.status == "untested" else chance(outcome, runs, cfg)[0],
            "values": [None if v is None else round(v, 2) for v in outcome.values]}  # fmt: skip


def _runs(winters, flag_of, params):
    def per_peak(w, zone_flag):
        return (zone_flag & (w.zones.cells > 0)).any(axis=(2, 3))

    return [
        Run(w.area, w.zones.slugs, w.days.dates, per_peak(w, flag_of(w)),
            per_peak(w, w.days.swe_mm >= params.daily.problem_min_swe_mm))
        for w in winters
    ]  # fmt: skip


def _skill(events, winters, key, runs, cfg, with_baseline):
    out = {"model": asdict(skill([_match(e, winters, key, cfg) for e in events], runs[key], cfg)), "baseline": None}
    if with_baseline:
        base = skill([_match(e, winters, key, cfg, True) for e in events], runs["baseline"], cfg)
        out["baseline"] = asdict(base)
    return out


def build(data_dir, cfg, params, tables_by_area, events, stamp):
    """Everything the report says, as plain data."""
    covers, winters = [], []
    for year in cfg.hindcast.winters:
        for area, tables in tables_by_area.items():
            cover, winter = _replay_winter(data_dir, cfg, params, year, area, tables)
            covers.append(cover)
            if winter:
                winters.append(winter)
    avalanches = [e for e in events if e.kind == "avalanche"]
    ice = [e for e in events if e.kind == "ice"]
    runs = {k: _runs(winters, lambda w, k=k: w.flags[k], params) for k in (*CONCERNS, "ice")}
    runs["baseline"] = _runs(winters, lambda w: w.baseline, params)
    outcomes = []
    for e in events:
        key = "ice" if e.kind == "ice" else "any"
        model = _match(e, winters, key, cfg)
        base = _match(e, winters, key, cfg, True) if e.kind == "avalanche" else None
        outcomes.append({
            "id": e.id, "kind": e.kind, "date": e.date.isoformat(), "date_slack_days": e.date_slack_days,
            "area": e.area, "peak": e.peak, "level": e.level, "aspects": list(e.aspects),
            "elev_m": e.elev_m and list(e.elev_m), "problem": e.problem, "summary": e.summary,
            "sources": list(e.sources), "model": _plain(model, runs[key], cfg),
            "baseline": base and _plain(base, runs["baseline"], cfg),
        })  # fmt: skip
    scores = {"any": _skill(avalanches, winters, "any", runs, cfg, True)}
    # the baseline names no problem, so only the any-concern row can be set against it
    for k in PROBLEMS:
        scores[k] = _skill([e for e in avalanches if e.problem == k], winters, k, runs, cfg, False)
    scores["ice"] = _skill(ice, winters, "ice", runs, cfg, False)
    h = cfg.hindcast
    rules = {"flag_index": params.levels.considerable, "match_days": h.match_days, "utc_offset_h": h.utc_offset_h,
             "ice_from_h": h.ice_from_h, "ice_to_h": h.ice_to_h, "ice_min_hours": h.ice_min_hours,
             "baseline_storm_mm": h.baseline_storm_mm, "baseline_window_days": h.baseline_window_days,
             "baseline_flag_days": h.baseline_flag_days, "snow_mm": params.daily.problem_min_swe_mm,
             "min_events": h.min_events}  # fmt: skip
    return {"notice": config.NOTICE, "model": stamp, "rules": rules, "bands": BAND_NAMES,
            "winters": covers, "outcomes": outcomes, "skill": scores}  # fmt: skip


def _count(n, one, many):
    return f"{n} {one if n == 1 else many}"


def _share(x):
    return "no data" if x is None else f"{100 * x:.0f}%"


def _signed(x):
    return "no data" if x is None else f"{x:+.2f}"


def _hits(x):
    return "no data" if x is None else f"{x:.1f}"


def _status(side, o):
    if side["status"] == "untested":
        return "not tested"
    if o["level"] == "zone" and side["status"] == "hit":
        stated = " and ".join(name for name, given in (("aspect", o["aspects"]), ("elevation", o["elev_m"])) if given)
        return f"hit, on the stated {stated}" if side["zone_hit"] else f"hit on the peak, but not on the stated {stated}"
    return {"hit": f"hit ({o['level']} level)", "miss": "miss"}[side["status"]]


def _at_random(side):
    return f" On a date picked at random with snow there, the same check is a hit {_share(side['chance'])} of the time."


def _incident(o):
    place = o["peak"] or o["area"]
    slack = f", give or take {_count(o['date_slack_days'], 'day', 'days')}" if o["date_slack_days"] else ""
    lines = [f"### {o['id']}", "", f"{o['date']}{slack}, {place}. {o['summary']}", ""]
    lines += [f"- Source: <{s}>" for s in o["sources"]]
    lines.append(f"- Model: **{_status(o['model'], o)}**.{_at_random(o['model'])}")
    if o["baseline"]:
        lines.append(f"- Storm baseline: {_status(o['baseline'], o)}.{_at_random(o['baseline'])}")
    if o["model"]["values"]:
        around = len(o["model"]["values"]) // 2
        offsets = range(-around, around + 1)
        what = "ice morning" if o["kind"] == "ice" else "highest index"
        lines += [
            "",
            f"| day | {' | '.join(f'{k:+d}' if k else 'the day' for k in offsets)} |",
            "|---|" + "---|" * len(offsets),
        ]

        def cell(v, as_flag):
            if v is None:
                return "-"
            return ("yes" if v >= 0.5 else "no") if as_flag else f"{v:.2f}"

        lines.append(f"| model, {what} | {' | '.join(cell(v, o['kind'] == 'ice') for v in o['model']['values'])} |")
        if o["baseline"] and o["baseline"]["values"]:
            lines.append(f"| baseline flag | {' | '.join(cell(v, True) for v in o['baseline']['values'])} |")
    return lines + [""]


def _by_winter(covers):
    """Per winter, summed over areas: snowfall in the middle band and flagged peak-days."""
    out = {}
    for c in covers:
        w = out.setdefault(c["winter"], {"snow": [], "peak_days": 0, "any": 0, "baseline": 0, "ice": 0, "hours": 0,
                                         "expected": 0, "filled": 0, "problems": []})  # fmt: skip
        w["snow"].append(c["snowfall_mm_by_band"][2])
        for key, src in (("peak_days", c["peak_days"]), ("any", c["flagged_peak_days"]["any"]), ("ice", c["flagged_peak_days"]["ice"]),
                         ("baseline", c["baseline_peak_days"]), ("hours", c["hours"]), ("expected", c["expected_hours"]),
                         ("filled", c["filled_hours"])):  # fmt: skip
            w[key] += src
        if c["problem"]:
            w["problems"].append(f"{c['area']}: {c['problem']}")
    return out


def _verdict(s, min_events, which):
    m, b = s["model"], s["baseline"]
    if m["events"] == 0:
        return "no events of this type"
    if b is None:
        verdict = "no baseline to compare"
    elif m[which] > b[which]:
        verdict = "ahead of the baseline"
    else:
        verdict = "level with the baseline" if m[which] == b[which] else "behind the baseline"
    if m["events"] < min_events:
        verdict += f", on only {_count(m['events'], 'incident', 'incidents')}, too few to rely on"
    return verdict


def _skill_table(scores, min_events, suffix=""):
    """The skill rows, on dates with snow (no suffix) or on every date ("_any_date")."""
    lines = [
        "| concern | incidents | model hits | model, expected by chance | model skill | baseline hits | baseline, expected by chance | baseline skill | verdict |",
        "|---|---|---|---|---|---|---|---|---|",
    ]  # fmt: skip
    for key, s in scores.items():
        cells = []
        for side in (s["model"], s["baseline"]):
            cells += [str(side["hits"]), _hits(side["expected" + suffix]), _signed(side["skill" + suffix])] if side else ["-"] * 3
        lines.append(f"| {key} | {s['model']['events']} | {' | '.join(cells)} | {_verdict(s, min_events, 'skill' + suffix)} |")
    return lines


def to_markdown(r):
    """The report as Markdown."""
    rules, outs = r["rules"], r["outcomes"]
    tested = [o for o in outs if o["model"]["status"] != "untested"]
    n_av = sum(o["kind"] == "avalanche" for o in tested)
    n_ice = sum(o["kind"] == "ice" for o in tested)
    stamp = ", ".join(f"{k} {v}" for k, v in r["model"].items())
    lines = [
        "# Ten-winter hindcast",
        "",
        f"> **{r['notice']}**",
        "",
        "This replays the snowpack model over archived HRRR weather and sets its flags beside documented incidents.",
        f"It tests {_count(n_av, 'avalanche incident', 'avalanche incidents')} and {_count(n_ice, 'ice fall', 'ice falls')}.",
        "That is far too few to show the model is right, or wrong. Read the incidents one by one; treat the scores as a sketch.",
        f"No setting was fitted to these incidents, but two things were changed after the first results; both are described below. Model: {stamp}.",
        "",
        "## How to read this",
        "",
        f"- A day is a local day (UTC{rules['utc_offset_h']:+d}). The model flags a zone on a day when a problem index reaches {rules['flag_index']}, its own elevated line.",
        f"- An ice morning is a zone whose surface reads ice for at least {rules['ice_min_hours']} of the hours from {rules['ice_from_h']}:00 to {rules['ice_to_h']}:00, the hours around dawn.",
        "- That rule was changed after the first results. It used to count the hours from 6:00 to 12:00, which east, south-east and south slopes could never meet: the model has them frozen all night and soft within an hour or two of sunrise. The change was made for that reason and not to move any incident, but the ice scores here are no longer from a rule fixed in advance.",
        "- The model itself was changed once after the first results. It used to count a thaw as unbroken until the air fell below -1 C or new snow fell, and once a thaw had lasted a day it raised the wet index by half. That now needs 24 hours in a row of air above freezing. This is close to the model's daily version, which raises a day whose low stays above freezing; an hourly step cannot see the coming night. The fault was found while looking into why the first results flagged wet snow on 40% of peak-days, using replays of four of these winters. The new rule was chosen to match the daily version on simulated winters, and no incident was used. It removed 8% of the wet flags and changed no hit or miss.",
        f"- An incident is a hit when any steep terrain on its peak is flagged within {_count(rules['match_days'], 'day', 'days')} of its date (more if the date is uncertain). An incident with no named peak is matched on every peak of its area, which is easier to hit. Where sources give an aspect or elevation, the report also says whether the flag was there.",
        f"- The storm baseline flags a peak and band when {rules['baseline_storm_mm']:.0f} mm of snow water (about 12 inches of snow) falls within {_count(rules['baseline_window_days'], 'day', 'days')}, that day and the next {rules['baseline_flag_days']}. It flags every aspect, so it cannot miss on aspect.",
        f"- A method that flags often hits often, whatever it knows. So each incident's check is repeated, on the same peaks and with the same window, on every date of the ten winters that had snow on those peaks (at least {rules['snow_mm']:.0f} mm of water somewhere on them, the least the model raises a concern on). Expected by chance is the hits that dates picked at random from those would score. Skill is hits minus expected, per incident; flagging at random earns zero, however often it flags.",
        "- An avalanche nobody reported makes a flag on its date look like luck, so expected by chance is somewhat overstated for both methods.",
        "",
        "## Incidents",
        "",
    ]  # fmt: skip
    for o in outs:
        if o["model"]["status"] != "untested":
            lines += _incident(o)
    lines += ["## Misses", ""]
    misses = [o for o in tested if o["model"]["status"] == "miss"]
    lines += [f"- {o['id']} ({o['date']}): {o['summary']}" for o in misses] or [
        "The model flagged every incident it was tested on."
    ]
    winters = _by_winter(r["winters"])
    lines += ["", "## Quiet winters against snowy ones", "",
              f"Flagged peak-days per winter, driest first. Snowfall is the mean over areas at {r['bands'][2]}, in mm of water.", "",
              "| winter | snowfall | peak-days | model, any avalanche concern | storm baseline | model, ice mornings |", "|---|---|---|---|---|---|"]  # fmt: skip
    for year, w in sorted(winters.items(), key=lambda kv: float(np.mean(kv[1]["snow"]))):
        lines.append(
            f"| {year}-{(year + 1) % 100:02d} | {np.mean(w['snow']):.0f} | {w['peak_days']} | {w['any']} | {w['baseline']} | {w['ice']} |"
        )
    lines += ["", "## Skill against the baseline", ""]
    lines += _skill_table(r["skill"], rules["min_events"])
    lines += ["", "The same with every winter date counted, snow or not, which is kinder to both methods:", ""]
    lines += _skill_table(r["skill"], rules["min_events"], "_any_date")
    lines += [
        "",
        "## Coverage",
        "",
        "| winter | hours archived | of | filled by interpolation | problems |",
        "|---|---|---|---|---|",
    ]
    for year, w in sorted(winters.items()):
        lines.append(
            f"| {year}-{(year + 1) % 100:02d} | {w['hours']} | {w['expected']} | {w['filled']} | {'; '.join(w['problems']) or '-'} |"
        )
    lines += ["", "## Not tested", ""]
    lines += [
        f"- {o['id']} ({o['date']}): {o['model']['why']}. {o['summary']}"
        for o in outs
        if o["model"]["status"] == "untested"
    ]
    lines += [
        "- The So Cal Snow Avalanche Center's observation record was not used. It is the fullest record of avalanches in these ranges, and their content is not ours to harvest. The incidents here come from news reports and public trip reports.",
        "- The model cannot see cornices, gully cross-loading, rockfall, or a weak layer it failed to form. A hit does not mean it understood why a slope failed.",
        "",
    ]  # fmt: skip
    return "\n".join(lines)
