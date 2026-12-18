"""Whether a model of the forecasters' levels beats simpler ways of guessing them, as data and as text."""

import dataclasses
import hashlib

import numpy as np

from .. import config
from .labels import BANDS
from .score import CONSIDERABLE, LEVELS, kappa, summary
from .train import GROUPS, new_range_folds, new_winter_folds, predict, predict_problems

NAMES = {
    "model": "model",
    "storm": "storm rule",
    "commonest": "commonest level",
    "yesterday": "yesterday's rating",
}
ZONES = {"us": "zone", "norway": "region"}
# what each source's report says about its weather and its ratings
SOURCES = {
    "us": (
        "The weather is HRRR's, an hour ahead, for the 24 hours from {day_start_h:02d}:00 that a rating covers.",
    ),
    "norway": (
        "The ratings are from the [Norwegian avalanche warning service](https://www.varsom.no), under the "
        "[NLOD licence](https://data.norge.no/nlod/): Varsler fra Sn\u00f8skredvarslingen i Norge og www.varsom.no.",
        "The weather is MET Norway's NORA3 hindcast (CC BY 4.0), for the 24 hours from midnight in Norwegian winter time. "
        "A rating runs from local midnight, so from late March the weather day starts an hour after it. "
        "Its wind is taken 500 m above the ground and its sunlight is not used, so this is not the same weather the model "
        "would read in California.",
        "They give one level for a region, not one per band. It is counted for the bands the main avalanche problem "
        "reaches, for the nearest band when it reaches none, or for the above band alone when no heights are given. So the lower bands are only here on days the danger "
        "reached them, and the above band's own score is the one to trust.",
    ),
}
AHEAD_IN = 2 / 3  # of the zones, and of the winters, for the model to be called better
SOME_SKILL = 0.1  # the least kappa to call it better at all


def inputs_hash(labels, *table_sets):
    h = hashlib.sha256(labels)
    for tables in table_sets:
        for zone in sorted(tables):
            h.update(zone.encode() + b"\0" + tables[zone].encode())
    return h.hexdigest()


def _ahead(a, b):
    return a is not None and b is not None and a > b


def _in_most(pairs):
    return sum(_ahead(m, s) for m, s in pairs) >= AHEAD_IN * len(pairs)


def verdict(model, storm, zones, winters):
    """zones and winters hold a (model, storm) pair of kappas for each."""
    good = _ahead(model, storm) and model >= SOME_SKILL and _in_most(zones) and _in_most(winters)
    return "better" if good else "no better"


def _by(ex, shown, split, order):
    return {str(v): summary(shown[split == v], ex.level[split == v]) for v in order if (split == v).any()}


def _both(ex, shown, split, order):
    return {name: _by(ex, shown[name], split, order) for name in ("model", "storm")}


def _kappas(both):
    return [(both["model"][k]["kappa"], both["storm"][k]["kappa"]) for k in both["model"]]


def _winters(ex, shown, use):
    each = [kappa(shown[use & (ex.winter == w)], ex.level[use & (ex.winter == w)])
            for w in np.unique(ex.winter[use])]  # fmt: skip
    each = [k for k in each if k is not None]
    return [min(each), max(each)] if each else None


def _split(ex, shown):
    everyone, had_one = np.ones(len(ex.level), bool), ex.yesterday > 0
    methods = {}
    for name in NAMES:
        levels, use = (ex.yesterday, had_one) if name == "yesterday" else (shown[name], everyone)
        if use.any():
            methods[name] = {**summary(levels[use], ex.level[use]), "winters": _winters(ex, levels, use)}
    return {"methods": methods, "by_band": _both(ex, shown, ex.band, BANDS)}


def _problems(ex, shown):
    out = {}
    for g in GROUPS:
        named, called = ex.problems[g], shown[g]
        out[g] = {
            "named": float(named.mean()),
            "caught": float(called[named].mean()) if named.any() else None,
            "false_calls": float((~named[called]).mean()) if called.any() else None,
        }
    return out


def build(ex, counts, cfg, source="us"):
    """The report's numbers from rated examples and what join counted."""
    ranges = new_range_folds(ex)
    shown = predict(ex, ranges, cfg)
    new_range = _split(ex, shown)
    by_zone, by_winter = (_both(ex, shown, split, np.unique(split)) for split in (ex.zone, ex.winter))
    other = predict(dataclasses.replace(ex, moved={}), new_winter_folds(ex), cfg)
    a, h = cfg.avy, cfg.hindcast
    return {
        "notice": config.NOTICE,
        "source": source,
        "verdict": verdict(*(new_range["methods"][m]["kappa"] for m in ("model", "storm")), _kappas(by_zone), _kappas(by_winter)),
        "rows": len(ex.level),
        "days": len(set(zip(ex.zone.tolist(), ex.day.tolist()))),
        "winters": sorted(set(ex.winter.tolist())),
        "levels": {n: int((ex.level == n).sum()) for n in LEVELS},
        "left_out": {"too_early": ex.too_early, **{k: counts[k] for k in ("no_rating", "no_weather", "other_center", "short_day")}},
        "rules": {"trees": a.trees, "min_leaf_rows": a.min_leaf_rows, "max_leaves": a.max_leaves, "new_snow_mm": a.new_snow_mm,
                  "day_start_h": a.day_start_h, "storm_mm": h.baseline_storm_mm, "storm_window_days": h.baseline_window_days,
                  "storm_flag_days": h.baseline_flag_days},
        "new_range": new_range,
        "new_winter": _split(ex, other),
        "by_zone": by_zone,
        "by_winter": by_winter,
        "moved": {name: summary(shown[name], ex.level) for name in ex.moved},
        "problems": _problems(ex, predict_problems(ex, ranges, cfg)),
        "unseen": float(ex.unseen.mean()),
    }  # fmt: skip


def _pct(x):
    return "-" if x is None else f"{100 * x:.0f}%"


def _num(x):
    return "-" if x is None else f"{round(x, 2) + 0.0:+.2f}"


def _methods(split):
    lines = [
        "| method | rows | exact | within one | kappa | worst and best winter | caught | false calls |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for name, s in split["methods"].items():
        span = "-" if s["winters"] is None else f"{_num(s['winters'][0])} to {_num(s['winters'][1])}"
        lines.append(
            f"| {NAMES[name]} | {s['rows']} | {_pct(s['exact'])} | {_pct(s['within_one'])} | {_num(s['kappa'])} | "
            f"{span} | {_pct(s['caught'])} | {_pct(s['false_calls'])} |"
        )
    return lines


def _pairs(title, by):
    lines = [f"| {title} | rows | model exact | model kappa | storm rule kappa |", "|---|---|---|---|---|"]
    for key, m in by["model"].items():
        lines.append(f"| {key} | {m['rows']} | {_pct(m['exact'])} | {_num(m['kappa'])} | {_num(by['storm'][key]['kappa'])} |")
    return lines


def opening(r):
    m, s = (r["new_range"]["methods"][k] for k in ("model", "storm"))
    text = (
        f"In ranges and winters it never saw, the model is {r['verdict']} than the storm rule at giving the level "
        f"forecasters published: kappa {_num(m['kappa'])} against {_num(s['kappa'])}. It had the level exactly right "
        f"{_pct(m['exact'])} of the time and within one level {_pct(m['within_one'])}."
    )
    if m["kappa"] is None or m["kappa"] < SOME_SKILL:
        text += f" No skill: a kappa under {SOME_SKILL} is as good as none."
    return text


def markdown(r):
    rules, left = r["rules"], r["left_out"]
    table = r["new_range"]["methods"]["model"]["table"]
    first, last = r["winters"][0], r["winters"][-1]
    lines = [
        "# A model of the danger level, tried where it never learned",
        "",
        f"> **{r['notice']}**",
        "",
        opening(r),
        "",
        "Southern California has no published levels, so nothing here says how the model does there.",
        "",
        "## What was done",
        "",
        f"- {r['rows']} published ratings on {r['days']} zone-days, winters {first}-{(first + 1) % 100:02d} to {last}-{(last + 1) % 100:02d}. Ratings by level: "
        + ", ".join(f"{n}: {c}" for n, c in r["levels"].items())
        + ".",
        f"- Left out: {left['no_rating']} with no rating given, {left['no_weather']} with no weather, {left['other_center']} from other centers, {left['short_day']} on a day short of 24 hours of weather and {left['too_early']} without three whole days of weather behind them.",
        *("- " + text.format(**rules) for text in SOURCES[r["source"]]),
        "- That weather is close to what happened. A forecast made ahead of the day knows less, so a live level will do worse than this.",
        f"- The model is a random forest: {rules['trees']} trees, at least {rules['min_leaf_rows']} ratings in a leaf, at most {rules['max_leaves']} leaves. It is told the band but not the zone, the height or the date, though the season's snow and the temperature give it a fair idea of the month. The level is the lowest with half the chance at or below it. These settings were fixed before any rating was seen.",
        f"- The storm rule: {rules['storm_mm']:.0f} mm of snow water in {rules['storm_window_days']} days flags that day and the next {rules['storm_flag_days']}. For each band it is given the pair of levels, quiet and flagged, that suits it best in the ratings the model learned from.",
        "- Kappa is agreement beyond chance, with a miss counted by the square of how many levels off it is: 1 is perfect, 0 is no better than the same levels in a random order.",
        f"- Caught is the share of days published at {CONSIDERABLE} or more that were shown at {CONSIDERABLE} or more. False calls is the share of those shown that were published lower.",
        f"- The model is called better only if its kappa is at least {SOME_SKILL}, and ahead of the storm rule's overall, in at least two thirds of the zones and in at least two thirds of the winters.",
        "",
        "## A range it never saw",
        "",
        "For each zone and winter the model learned from the other zones' other winters.",
        "",
        *_methods(r["new_range"]),
        "",
        "Yesterday's rating is there for scale. A range with no forecasters has none to use.",
        "",
        *_pairs(ZONES[r["source"]], r["by_zone"]),
        "",
        *_pairs("winter", r["by_winter"]),
        "",
        *_pairs("band", r["new_range"]["by_band"]),
        "",
        "Published level down the side, the model's across:",
        "",
        "| | " + " | ".join(str(n) for n in LEVELS) + " |",
        "|---" * (len(LEVELS) + 1) + "|",
        *(f"| {g} | " + " | ".join(str(table[g][s]) for s in LEVELS) + " |" for g in LEVELS),
        "",
        "## A winter it never saw",
        "",
        "Here it learned from every zone's other winters, the same zone included.",
        "",
        *_methods(r["new_winter"]),
        "",
        *_pairs("band", r["new_winter"]["by_band"]),
        "",
    ]
    if r["moved"]:
        base = r["new_range"]["methods"]["model"]
        lines += [
            "## If treeline is in the wrong place",
            "",
            "The same models, shown the unseen range's weather with each band 150 m lower and 150 m higher.",
            "",
            "| heights | exact | kappa |",
            "|---|---|---|",
            f"| as worked out | {_pct(base['exact'])} | {_num(base['kappa'])} |",
            *(f"| {name} | {_pct(s['exact'])} | {_num(s['kappa'])} |" for name, s in r["moved"].items()),
            "",
        ]
    lines += [
        "## The problem",
        "",
        "Whether the model names the kind of problem the forecasters did, in a range it never saw. Here caught is the share of ratings naming it on which the model did too, and false calls the share of the model's that the forecasters did not name.",
        "",
        "| problem | named by forecasters | caught | false calls |",
        "|---|---|---|---|",
        *(f"| {g} | {_pct(p['named'])} | {_pct(p['caught'])} | {_pct(p['false_calls'])} |" for g, p in r["problems"].items()),
        "",
        f"On {_pct(r['unseen'])} of ratings the forecasters named a persistent or deep slab, a cornice or glide. Weather alone does not show those, and the model says nothing about them.",
    ]
    return "\n".join(lines) + "\n"
