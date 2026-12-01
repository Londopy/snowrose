"""Replay every archived winter, match the documented incidents, and write up what came of it."""

from dataclasses import asdict, dataclass

import numpy as np
from socal_snowpack.grid import BAND_NAMES, PROBLEMS

from .. import config, points
from .archive import HOUR, winter_bounds
from .replay import daily, replay
from .score import AROUND_DAYS, Outcome, Run, baseline_flags, match, model_flags, skill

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
        why = event.why_not if not event.tested else "its date is outside the archived winters"
        return Outcome(event, event.level, "untested", why, None, None, [])
    if use_baseline:
        return match(event, home.days, home.baseline, home.baseline.astype(np.float32), home.zones, cfg)
    values = home.days.ice.astype(np.float32) if key == "ice" else home.days.index[key]
    return match(event, home.days, home.flags[key], values, home.zones, cfg)


def _plain(outcome):
    return {"status": outcome.status, "why": outcome.why, "peak_hit": outcome.peak_hit,
            "zone_hit": outcome.zone_hit, "values": [None if v is None else round(v, 2) for v in outcome.values]}  # fmt: skip


def _runs(winters, flag_of):
    return [
        Run(w.area, w.zones.slugs, w.days.dates, (flag_of(w) & (w.zones.cells > 0)).any(axis=(2, 3))) for w in winters
    ]


def _skill(events, winters, key, cfg, with_baseline):
    model = skill([_match(e, winters, key, cfg) for e in events], _runs(winters, lambda w: w.flags[key]), cfg)
    out = {"model": asdict(model), "baseline": None}
    if with_baseline:
        base = skill([_match(e, winters, key, cfg, True) for e in events], _runs(winters, lambda w: w.baseline), cfg)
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
    outcomes = []
    for e in events:
        key = "ice" if e.kind == "ice" else "any"
        model = _match(e, winters, key, cfg)
        base = _match(e, winters, key, cfg, True) if e.kind == "avalanche" else None
        outcomes.append({
            "id": e.id, "kind": e.kind, "date": e.date.isoformat(), "date_slack_days": e.date_slack_days,
            "area": e.area, "peak": e.peak, "level": e.level, "problem": e.problem, "summary": e.summary,
            "sources": list(e.sources), "model": _plain(model), "baseline": base and _plain(base),
        })  # fmt: skip
    scores = {"any": _skill(avalanches, winters, "any", cfg, True)}
    for k in PROBLEMS:
        scores[k] = _skill([e for e in avalanches if e.problem == k], winters, k, cfg, True)
    scores["ice"] = _skill(ice, winters, "ice", cfg, False)
    h = cfg.hindcast
    rules = {"flag_index": params.levels.considerable, "match_days": h.match_days, "utc_offset_h": h.utc_offset_h,
             "ice_from_h": h.ice_from_h, "ice_to_h": h.ice_to_h, "ice_min_hours": h.ice_min_hours,
             "baseline_storm_mm": h.baseline_storm_mm, "baseline_window_days": h.baseline_window_days,
             "baseline_flag_days": h.baseline_flag_days, "around_days": AROUND_DAYS, "min_events": h.min_events}  # fmt: skip
    return {"notice": config.NOTICE, "model": stamp, "rules": rules, "bands": BAND_NAMES,
            "winters": covers, "outcomes": outcomes, "skill": scores}  # fmt: skip


def _count(n, one, many):
    return f"{n} {one if n == 1 else many}"


def _share(x):
    return "no data" if x is None else f"{100 * x:.0f}%"


def _signed(x):
    return "no data" if x is None else f"{x:+.2f}"


def _status(side, level):
    if side["status"] == "untested":
        return "not tested"
    if level == "zone" and side["status"] == "hit":
        return (
            "hit, on the right aspect and elevation"
            if side["zone_hit"]
            else "hit on the peak, but not on the stated aspect and elevation"
        )
    return {"hit": f"hit ({level} level)", "miss": "miss"}[side["status"]]


def _incident(o, around):
    place = o["peak"] or o["area"]
    slack = f", give or take {_count(o['date_slack_days'], 'day', 'days')}" if o["date_slack_days"] else ""
    lines = [f"### {o['id']}", "", f"{o['date']}{slack}, {place}. {o['summary']}", ""]
    lines += [f"- Source: <{s}>" for s in o["sources"]]
    lines.append(f"- Model: **{_status(o['model'], o['level'])}**")
    if o["baseline"]:
        lines.append(f"- Storm baseline: {_status(o['baseline'], o['level'])}")
    if o["model"]["values"]:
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


def _verdict(s, min_events):
    m, b = s["model"], s["baseline"]
    if m["events"] == 0:
        return "no events of this type"
    if b is None or m["tss"] is None or b["tss"] is None:
        verdict = "no baseline to compare"
    elif m["tss"] > b["tss"]:
        verdict = "ahead of the baseline"
    else:
        verdict = "level with the baseline" if m["tss"] == b["tss"] else "behind the baseline"
    if m["events"] < min_events:
        verdict += f", on only {_count(m['events'], 'incident', 'incidents')}, too few to rely on"
    return verdict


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
        f"Nothing was tuned to produce these results. Model: {stamp}.",
        "",
        "## How to read this",
        "",
        f"- A day is a local day (UTC{rules['utc_offset_h']:+d}). The model flags a zone on a day when a problem index reaches {rules['flag_index']}, its own elevated line.",
        f"- An ice morning is a zone whose surface reads ice for at least {rules['ice_min_hours']} of the hours from {rules['ice_from_h']}:00 to {rules['ice_to_h']}:00.",
        f"- An incident is a hit when any steep terrain on its peak is flagged within {_count(rules['match_days'], 'day', 'days')} of its date (more if the date is uncertain). Where sources give an aspect or elevation, the report also says whether the flag was there.",
        f"- The storm baseline flags a peak and band, on every aspect, when {rules['baseline_storm_mm']:.0f} mm of snow water (about 12 inches of snow) falls within {_count(rules['baseline_window_days'], 'day', 'days')}, that day and the next {rules['baseline_flag_days']}.",
        "- Skill is the share of incidents flagged minus the share of quiet peak-days flagged. An avalanche nobody reported counts as a false alarm, so the second share is overstated for both methods.",
        "",
        "## Incidents",
        "",
    ]  # fmt: skip
    for o in outs:
        if o["model"]["status"] != "untested":
            lines += _incident(o, rules["around_days"])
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
    lines += ["", "## Skill against the baseline", "",
              "| concern | incidents | model hits | model: quiet days flagged | model skill | baseline hits | baseline: quiet days flagged | baseline skill | verdict |",
              "|---|---|---|---|---|---|---|---|---|"]  # fmt: skip
    for key, s in r["skill"].items():
        m, b = s["model"], s["baseline"]
        base = [str(b["hits"]), _share(b["pofd"]), _signed(b["tss"])] if b else ["-", "-", "-"]
        lines.append(
            f"| {key} | {m['events']} | {m['hits']} | {_share(m['pofd'])} | {_signed(m['tss'])} | {' | '.join(base)} | {_verdict(s, rules['min_events'])} |"
        )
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
