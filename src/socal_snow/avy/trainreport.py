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
AHEAD_IN = 2 / 3  # of the zones, for the model to be called better


def inputs_hash(labels, tables):
    h = hashlib.sha256(labels)
    for zone in sorted(tables):
        h.update(zone.encode() + b"\0" + tables[zone].encode())
    return h.hexdigest()


def _ahead(a, b):
    return a is not None and b is not None and a > b


def verdict(model, storm, zones):
    """zones holds a (model, storm) pair of kappas for each zone."""
    won = sum(_ahead(m, s) for m, s in zones)
    return "better" if _ahead(model, storm) and won >= AHEAD_IN * len(zones) else "no better"


def _by(ex, shown, split, order):
    return {str(v): summary(shown[split == v], ex.level[split == v]) for v in order if (split == v).any()}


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
    return {"methods": methods}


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


def build(ex, counts, cfg):
    """The report's numbers from rated examples and what join counted."""
    ranges = new_range_folds(ex)
    shown = predict(ex, ranges, cfg)
    new_range = _split(ex, shown)
    by_zone = {name: _by(ex, shown[name], ex.zone, np.unique(ex.zone)) for name in ("model", "storm")}
    other = predict(dataclasses.replace(ex, moved={}), new_winter_folds(ex), cfg)
    a, h = cfg.avy, cfg.hindcast
    pairs = [(by_zone["model"][z]["kappa"], by_zone["storm"][z]["kappa"]) for z in by_zone["model"]]
    return {
        "notice": config.NOTICE,
        "verdict": verdict(*(new_range["methods"][m]["kappa"] for m in ("model", "storm")), pairs),
        "rows": len(ex.level),
        "days": len(set(zip(ex.zone.tolist(), ex.day.tolist()))),
        "winters": sorted(set(ex.winter.tolist())),
        "levels": {n: int((ex.level == n).sum()) for n in LEVELS},
        "left_out": {"too_early": ex.too_early, **{k: counts[k] for k in ("no_rating", "no_weather", "short_day")}},
        "rules": {"trees": a.trees, "min_leaf_rows": a.min_leaf_rows, "max_leaves": a.max_leaves, "new_snow_mm": a.new_snow_mm,
                  "day_start_h": a.day_start_h, "storm_mm": h.baseline_storm_mm, "storm_window_days": h.baseline_window_days,
                  "storm_flag_days": h.baseline_flag_days},
        "new_range": new_range,
        "new_winter": _split(ex, other),
        "by_zone": by_zone,
        "by_band": {name: _by(ex, shown[name], ex.band, BANDS) for name in ("model", "storm")},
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
    return (
        f"In ranges and winters it never saw, the model is {r['verdict']} than the storm rule at giving the level "
        f"forecasters published: kappa {_num(m['kappa'])} against {_num(s['kappa'])}. It had the level exactly right "
        f"{_pct(m['exact'])} of the time and within one level {_pct(m['within_one'])}."
    )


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
        f"- Left out: {left['no_rating']} with no rating given, {left['no_weather']} with no weather, {left['short_day']} on a day short of 24 hours of weather and {left['too_early']} without three whole days of weather behind them.",
        f"- The weather is HRRR's, an hour ahead, for the 24 hours from {rules['day_start_h']:02d}:00 that a rating covers. A forecast made that morning knows less, so a live level will do worse than this.",
        f"- The model is a random forest: {rules['trees']} trees, at least {rules['min_leaf_rows']} ratings in a leaf, at most {rules['max_leaves']} leaves. It is not told the zone, the height or the date. The level is the lowest with half the chance at or below it. These settings were fixed before any rating was seen.",
        f"- The storm rule: {rules['storm_mm']:.0f} mm of snow water in {rules['storm_window_days']} days flags that day and the next {rules['storm_flag_days']}. It is given the pair of levels that suits it best in the ratings the model learned from.",
        "- Kappa is agreement beyond chance, with a miss counted by the square of how many levels off it is: 1 is perfect, 0 is no better than the same levels in a random order.",
        f"- Caught is the share of days published at {CONSIDERABLE} or more that were shown at {CONSIDERABLE} or more. False calls is the share of those shown that were published lower.",
        "- The model is called better only if its kappa is ahead overall and in at least two thirds of the zones.",
        "",
        "## A range it never saw",
        "",
        "For each zone and winter the model learned from the other zones' other winters.",
        "",
        *_methods(r["new_range"]),
        "",
        "Yesterday's rating is there for scale. A range with no forecasters has none to use.",
        "",
        *_pairs("zone", r["by_zone"]),
        "",
        *_pairs("band", r["by_band"]),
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
    ]
    if r["moved"]:
        base = r["new_range"]["methods"]["model"]
        lines += [
            "## If treeline is in the wrong place",
            "",
            "The same models, shown the unseen range's weather at other heights.",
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
        "Whether the model names the kind of problem the forecasters did, in a range it never saw.",
        "",
        "| problem | named by forecasters | caught | false calls |",
        "|---|---|---|---|",
        *(f"| {g} | {_pct(p['named'])} | {_pct(p['caught'])} | {_pct(p['false_calls'])} |" for g, p in r["problems"].items()),
        "",
        f"On {_pct(r['unseen'])} of ratings the forecasters named a persistent or deep slab, a cornice or glide. Weather alone does not show those, and the model says nothing about them.",
    ]
    return "\n".join(lines) + "\n"
