"""The level the page would have shown on every archived day in Southern California, scored on
the avalanches on record there."""

from dataclasses import asdict

import numpy as np

from .. import config, dangerindex
from ..hindcast.report import _count, _hits, _share, _signed
from . import incidents, shown
from .daytable import winter_of
from .score import CONSIDERABLE

LEVELS = range(1, 6)
METHODS = {
    "storm_alone": "storm rule, the weather as archived",
    "storm": "storm rule, as shown",
    "model_alone": "model, the weather as archived",
    "model": "model, as shown",
}
BANDS = {"below": "below treeline", "near": "near treeline", "above": "above treeline"}


def _flags(calls, level):
    """{day: whether any band is at Considerable or more}; level reads it off a call."""
    out = {}
    for c in calls:
        out[c.day] = out.get(c.day, False) or level(c) >= CONSIDERABLE
    return out


def _tally(calls):
    """How many band-days were shown each level, and why the rest had none."""
    n = len(calls)
    levels = np.bincount([c.level for c in calls], minlength=6)
    return {
        "band_days": n,
        "levels": {str(k): int(levels[k]) for k in LEVELS},
        "bare": sum(c.why == "bare" for c in calls),
        "spread": sum(c.why == "spread" for c in calls),
    }


def _around(calls, event, cfg):
    """What each band showed over the days an avalanche is looked for on."""
    reach = event.date_slack_days + cfg.hindcast.match_days
    out = {}
    for c in calls:
        if abs((c.day - event.date).days) <= reach:
            out.setdefault(c.band, []).append({"day": c.day.isoformat(), "level": c.level, "why": c.why})
    return out


def _verdict(model, storm):
    if not storm["events"]:
        return None
    if model["skill"] == storm["skill"]:
        return "level with"
    return "ahead of" if model["skill"] > storm["skill"] else "behind"


def build(tables, forest, made, events, snow_check, index, cfg):
    """Everything the report says. tables holds each area's daily table for every member; made is
    the model's own model.json; snow_check is what snowstore.check found and index the danger
    index's score from its own report."""
    judges = {"storm": shown.storm(made["storm_levels"]), "model": shown.model(forest)}
    calls = {name: {a: shown.area(t, judge, cfg) for a, t in tables.items()} for name, judge in judges.items()}
    snow = {a: {} for a in tables}
    for a, found in calls["storm"].items():
        for c in found:
            snow[a][c.day] = snow[a].get(c.day, False) or c.why != "bare"
    flags = {}
    for name, by_area in calls.items():
        flags[name] = {a: _flags(found, lambda c: c.level) for a, found in by_area.items()}
        flags[f"{name}_alone"] = {a: _flags(found, lambda c: c.first) for a, found in by_area.items()}
    scored = {name: incidents.score(flags[name], events, cfg, snow) for name in METHODS}
    skills = {name: asdict(s) for name, (_, s) in scored.items()}
    outcomes = []
    for k, first in enumerate(scored["storm"][0]):
        e = first.event
        outcomes.append({
            "id": e.id, "date": e.date.isoformat(), "area": e.area, "summary": e.summary, "why": first.why,
            "status": {name: scored[name][0][k].status for name in METHODS},
            "shown": {name: _around(calls[name].get(e.area, []), e, cfg) for name in judges} if first.status != "untested" else {},
        })  # fmt: skip
    winters = sorted({winter_of(c.day, cfg) for found in calls["storm"].values() for c in found})
    every = {name: [c for found in by_area.values() for c in found] for name, by_area in calls.items()}
    i, a, h = cfg.index, cfg.avy, cfg.hindcast
    return {
        "notice": config.NOTICE,
        "label": dangerindex.LABEL,
        "model": {**{k: made[k] for k in ("source", "learned_with", "inputs")}, "verdict_there": made["verdict"]},
        "rules": {"members": cfg.ensemble.members, "percentile": i.percentile, "no_index_spread": i.no_index_spread,
                  "storm_levels": {b: list(p) for b, p in made["storm_levels"].items()}, "storm_mm": h.baseline_storm_mm,
                  "storm_window_days": h.baseline_window_days, "storm_flag_days": h.baseline_flag_days,
                  "match_days": h.match_days, "min_events": h.min_events, "melt_mm_per_c_day": a.melt_mm_per_c_day,
                  "melt_keep": a.melt_keep, "bare_mm": a.bare_mm, "snow_floor_mm": i.snow_floor_mm, "snow_floor_h": i.snow_floor_h,
                  "wind_floor_ms": i.wind_floor_ms},
        "snow_check": snow_check,
        "verdict": _verdict(skills["model"], skills["storm"]),
        "skill": skills | {"index": index},
        "outcomes": outcomes,
        "all": {name: _tally(found) for name, found in every.items()},
        "by_area": {name: {a: _tally(found) for a, found in by_area.items()} for name, by_area in calls.items()},
        "by_winter": {name: {str(w): _tally([c for c in found if winter_of(c.day, cfg) == w]) for w in winters} for name, found in every.items()},
    }  # fmt: skip


def opening(r):
    storm, model = r["skill"]["storm"], r["skill"]["model"]
    if r["verdict"] is None:
        return "None of the avalanches on record could be tested, so there is nothing to say about either level yet."
    few = storm["events"] < r["rules"]["min_events"]
    return (
        f"On {_count(storm['events'], 'avalanche', 'avalanches')} the model trained in Norway is {r['verdict']} the storm rule: "
        f"{model['hits']} caught with skill {_signed(model['skill'])}, against {storm['hits']} with {_signed(storm['skill'])}."
        + (" That is too few to rank them by." if few else "")
    )


def _levels_row(name, t):
    n = t["band_days"] or 1
    return f"| {name} | {t['band_days']} | " + " | ".join(_share(t["levels"][str(k)] / n) for k in LEVELS) + f" | {_share(t['bare'] / n)} | {_share(t['spread'] / n)} |"


def _shown_text(by_band):
    def one(d):
        return str(d["level"]) if d["level"] else d["why"]

    return "; ".join(f"{BANDS[b]} {', '.join(one(d) for d in days)}" for b, days in by_band.items()) or "nothing"


def _missed(share):
    return _share(None if share is None else 1 - share)


def markdown(r):
    rules, check = r["rules"], r["snow_check"]
    head = "| | band-days | 1 | 2 | 3 | 4 | 5 | bare ground | too far apart |"
    line = "|---|---|---|---|---|---|---|---|---|"
    pairs = "; ".join(f"{BANDS[b]} {q} and {on}" for b in BANDS if b in rules["storm_levels"] for q, on in [rules["storm_levels"][b]])
    out = [
        "# An avalanche level for Southern California, tried on ten winters",
        "",
        f"> **{r['notice']}**",
        ">",
        f"> **{r['label']}**",
        "",
        opening(r),
        "",
        "Nobody publishes avalanche danger ratings for these mountains, so there is nothing to check an ordinary day's level against. "
        "Only the days with a recorded avalanche can be checked, and most avalanches here are never recorded.",
        "",
        "## How a level is made",
        "",
        f"- The storm rule comes first, because the model did worse than it here. {rules['storm_mm']:.0f} mm of snow water in {rules['storm_window_days']} days flags that day and the next {rules['storm_flag_days']}. A quiet day and a flagged one get the pair of levels that fits Norway's published above treeline ratings best: {pairs}. Those are the only levels it has: never 1, 4 or 5, however big the storm.",
        "- A first run fitted a pair to each band, and showed 4 below treeline when it showed 3 above. Norway's lower ratings only exist on days the danger reached that low, so they run high. The change to one pair came after seeing that run. It could not change what counts as caught, since 3 and 4 both do.",
        "- The model beside it learned from Norway's published ratings and weather, not from here. See the credits in the README.",
        f"- Each is worked out {rules['members']} times with slightly different weather. The level shown is the one {rules['percentile']}% of the way up, so doubt raises it. When the levels a fifth of the way in from each end are {rules['no_index_spread']} or more apart there is none.",
        f"- It may not read 1 with {rules['snow_floor_mm']:.0f} mm of new snow water in {rules['snow_floor_h']} hours, with rain, in the 48 hours after wind of {rules['wind_floor_ms']:.0f} m/s on snow less than a week old, or on the first day above freezing after such a snowfall.",
        f"- Bare ground has no level. Snow on the ground is what fell less {rules['melt_mm_per_c_day']} mm for each degree of the day's mean above freezing; under {rules['bare_mm']:.0f} mm is bare. The melt was set on satellite pictures, as the fastest that keeps snow on at least {rules['melt_keep']:.0%} of the looks where shaded slopes had it. Even so, by the scene classification it calls bare {_missed(check['classification']['kept'])} of the looks where shaded slopes had snow, and shows a level on {_missed(check['classification']['found'])} of the bare ones. No level does not mean no snow.",
        "- A 1 would mean only that nothing here saw a reason for more. It does not mean safe: the model cannot see cornices, gully cross-loading, a weak layer it missed, or rockfall, and ice is a separate hazard.",
        "- The weather is close to what happened, up to the morning after each day. A level made ahead of the day knows less.",
        "- Levels are for a whole area and treeline band. Areas where the trees never clearly thin out have only the lowest band.",
        "- The model's misses had been looked at before the rules on this page were written. Nothing was changed to turn them into hits.",
        "",
        "## Against the avalanches on record",
        "",
        f"An avalanche is caught when any band in its area shows 3 or more within {_count(rules['match_days'], 'day', 'days')} of its date. Skill is the share caught less the share the same looks would catch on other dates.",
        "",
        "| method | avalanches | caught | expected, dates with snow | skill | expected, any date | skill |",
        "|---|---|---|---|---|---|---|",
    ]
    for name, label in METHODS.items():
        s = r["skill"][name]
        if s["events"]:
            out.append(f"| {label} | {s['events']} | {s['hits']} | {_hits(s['expected'])} | {_signed(s['skill'])} | {_hits(s['expected_any_date'])} | {_signed(s['skill_any_date'])} |")
    s = r["skill"]["index"]
    out += [
        f"| [danger index](index.md), by peak | {s['events']} | {s['hits']} | {_hits(s['expected'])} | {_signed(s['skill'])} | {_hits(s['expected_any_date'])} | {_signed(s['skill_any_date'])} |",
        "",
        "The danger index is the snowpack model's, scored on the peaks an avalanche was on and not on the whole area, so its chances are not quite the same.",
    ]
    out += ["", "| avalanche | storm rule | model | the storm rule showed | the model showed |", "|---|---|---|---|---|"]
    tested = [o for o in r["outcomes"] if not o["why"]]
    for o in tested:
        out.append(f"| {o['id']} | {o['status']['storm']} | {o['status']['model']} | {_shown_text(o['shown']['storm'])} | {_shown_text(o['shown']['model'])} |")
    out += ["", "Levels run over the days each avalanche was looked for on, a day either side of its date and more where the date is loose.", ""]
    out += [f"- {o['id']} was not tested: {o['why']}." for o in r["outcomes"] if o["why"]]
    for name, label in (("storm", "The storm rule"), ("model", "The model")):
        out += ["", f"## {label}, day by day", "", head, line, _levels_row("all", r["all"][name])]
        out += [_levels_row(a, t) for a, t in r["by_area"][name].items()]
        out += [_levels_row(f"{w}-{(int(w) + 1) % 100:02d}", t) for w, t in r["by_winter"][name].items()]
    out += ["", "## Snow on the ground against the satellite", "",
            "| way of telling snow | looks with snow | had snow here too | bare looks | bare here too |", "|---|---|---|---|---|"]  # fmt: skip
    for test, c in check.items():
        out.append(f"| {test} | {c['snow']} | {_share(c['kept'])} | {c['bare']} | {_share(c['found'])} |")
    out += ["", "A look is one scene's view of an area's shaded slopes at one height. Snow means at least half of what it could see, bare means none; looks in between are in neither count. "
            "Most bare looks come before a winter's first snow, when any melt would pass."]
    out += ["", "Contains modified Copernicus Sentinel data 2016-2026, processed by ESA.", ""]
    return "\n".join(out)
