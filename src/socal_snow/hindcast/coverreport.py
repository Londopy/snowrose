"""Set the model's snow cover beside what Sentinel-2 saw, zone by zone, and write up what came of it."""

import calendar
from dataclasses import dataclass
from types import SimpleNamespace

import numpy as np
from socal_snowpack.grid import ASP_NAMES, BAND_NAMES

from .. import config, points
from . import cover, snowcover
from .archive import HOUR, winter_bounds
from .replay import daily, replay

MIN_WINTERS = 3  # the gate asks for at least three
# a label, the settings moved for both sides, and those moved for reading the scenes' spells only
VARIANTS = (
    ("model_swe_mm 5", {"model_swe_mm": 5.0}, {}),
    ("model_swe_mm 20", {"model_swe_mm": 20.0}, {}),
    ("snow_frac 0.3", {"snow_frac": 0.3}, {}),
    ("snow_frac 0.7", {"snow_frac": 0.7}, {}),
    ("min_episode_days 3", {"min_episode_days": 3}, {}),
    ("min_episode_days 7", {"min_episode_days": 7}, {}),
    ("short scene spells kept", {}, {"min_episode_days": 1}),
)
COUNTED = ("scored", "bound")
ON_THE_DAY = ("both_snow", "both_bare", "model_bare_scene_snow", "model_snow_scene_bare")


@dataclass(frozen=True)
class Season:
    """One area over one winter: the model's days and what the scenes showed."""

    year: int
    area: str
    cells: np.ndarray  # (P, NB, 8) steep cells per zone
    dates: list
    swe_mm: np.ndarray  # (D, P, NB, 8) at each day's last hour
    observations: list


def _winter(year):
    return f"{year}-{(year + 1) % 100:02d}"


def _season(data_dir, cfg, params, year, area, tables):
    """An area's winter replayed and its scenes loaded, and what is wrong with it if anything."""
    start, end = winter_bounds(year, cfg)
    rows = points.load_rows(data_dir, area, start, end - HOUR)
    if len(rows) < 2:
        return None, "no weather archive"
    try:
        days = daily(replay(rows, tables.zones, tables.ground_m, cfg, params), cfg)
    except ValueError as e:
        return None, str(e)
    seen = snowcover.load_winter(data_dir, area, year)
    return Season(year, area, tables.zones.cells, days.dates, days.swe_mm, seen), None if seen else "no scenes archived"


def _check(season):
    for o in season.observations:
        if (o.valid > season.cells).any():
            raise ValueError(
                f"the scenes archived for {season.area} {_winter(season.year)} were counted on other zones: "
                f"{o.scene_id} has more cells in a zone than the zone table"
            )


def _pairs(season, seen, settings, spells=None):
    """How each zone with steep terrain is counted: (winter, band, sector, kind, days, and
    whether the scenes' last snow fell after the model's last day). spells is the settings the
    scenes' snow spells are read with, where those are not the model's."""
    spells = spells or settings
    snow = cover.model_snow(season, settings)
    dates, state = seen
    out = []
    for p, b, s in zip(*np.nonzero(season.cells)):
        model = cover.melt_out_model(snow[:, p, b, s], season.dates, settings)
        bracket = cover.melt_out_observed(dates, state[:, p, b, s], spells)
        late_snow = cover.new_snow_after(dates, state[:, p, b, s], season.dates[-1], spells)
        out.append((season.year, int(b), int(s), *cover.compare(model, bracket, season.dates[-1], settings), late_snow))
    return out


def _all_pairs(seasons, settings, spells):
    return {
        test: [
            pair
            for s in seasons
            for pair in _pairs(s, cover.observed_states(s.observations, s.cells, settings, test), settings, spells)
        ]
        for test in cover.TESTS
    }


def _row(name, pairs, within_days):
    errors = [p[4] for p in pairs if p[3] in COUNTED]
    kinds = [p[3] for p in pairs]
    return {
        "group": name,
        "zone_winters": len(pairs),
        "compared": len(errors),
        "within": sum(abs(e) <= within_days for e in errors),
        "early": sum(e < -within_days for e in errors),
        "late": sum(e > within_days for e in errors),
        "median_days": float(np.median(errors)) if errors else None,
        "bounds": kinds.count("bound"),
        "censored": kinds.count("censored"),
        "left_out": kinds.count("left out"),
        "winters": len({p[0] for p in pairs if p[3] in COUNTED}),
        "after_record": sum(p[5] for p in pairs if p[3] in COUNTED),
    }


def _melt_out(pairs, years, within_days):
    def rows(names, where):
        return [_row(name, [p for p in pairs if p[where] == key], within_days) for key, name in names]

    return {
        "aspect": rows(enumerate(ASP_NAMES), 2),
        "band": rows(enumerate(BAND_NAMES), 1),
        "winter": rows(((y, _winter(y)) for y in years), 0),
        "all": _row("all", pairs, within_days),
    }


def _share(n, of):
    return "-" if not of else f"{100 * n / of:.0f}%"


def _verdict(row):
    """What an aspect's row comes to, as a kind and in words."""
    if row["winters"] < MIN_WINTERS:
        return "few", "too few winters"
    if 2 * row["within"] >= row["compared"]:
        return "within", "within about a week"
    median = row["median_days"]
    if median == 0:
        early, late = _share(row["early"], row["compared"]), _share(row["late"], row["compared"])
        return "mixed", f"mixed: {early} over a week early, {late} over a week late"
    kind = "early" if median < 0 else "late"
    return kind, f"{kind} by a median of {abs(median):g} {'day' if abs(median) == 1 else 'days'}"


def _verdicts(melt):
    out = []
    for c, i in zip(melt["classification"]["aspect"], melt["index"]["aspect"]):
        (c_kind, c_text), (i_kind, i_text) = _verdict(c), _verdict(i)
        out.append({"aspect": c["group"], "classification": c_text, "index": i_text, "agree": c_kind == i_kind})
    return out


def _tally(seasons, seen, settings):
    """Zone-scenes by calendar month and aspect: how many there were, how many each test judged,
    and how each judged one sits beside the model's snow on that day."""
    there = np.zeros((12, 8), int)
    judged = {t: np.zeros((12, 8), int) for t in cover.TESTS}
    day = {t: np.zeros((12, 8, len(ON_THE_DAY)), int) for t in cover.TESTS}
    for season, by_test in zip(seasons, seen):
        model = cover.model_snow(season, settings)
        at = {d: i for i, d in enumerate(season.dates)}
        for d in by_test["classification"][0]:
            there[d.month - 1] += (season.cells > 0).sum(axis=(0, 1))
        for test, (dates, state) in by_test.items():
            for d, zones in zip(dates, state):
                saw, snow = zones != cover.UNSEEN, zones == cover.SNOW
                judged[test][d.month - 1] += saw.sum(axis=(0, 1))
                if d in at:
                    has = model[at[d]]
                    sides = (has & snow, ~has & ~snow, ~has & snow, has & ~snow)
                    day[test][d.month - 1] += np.stack([(saw & x).sum(axis=(0, 1)) for x in sides], axis=-1)
    return there, judged, day


def _months(used):
    """The calendar months in use, in a winter's order, as indexes from 0."""
    return sorted(np.flatnonzero(used), key=lambda m: (m - 6) % 12)


def _day_row(name, counts):
    both_snow, both_bare, scene_only, model_only = (int(v) for v in counts)
    return {"group": name, "judged": both_snow + both_bare + scene_only + model_only, "agree": both_snow + both_bare,
            "model_bare_scene_snow": scene_only, "model_snow_scene_bare": model_only}  # fmt: skip


def _on_the_day(day, seasons):
    modelled = np.zeros(12, bool)
    modelled[[d.month - 1 for s in seasons for d in s.dates]] = True
    return {
        test: {
            "aspect": [_day_row(name, counts[:, k].sum(axis=0)) for k, name in enumerate(ASP_NAMES)],
            "month": [_day_row(calendar.month_name[m + 1], counts[m].sum(axis=0)) for m in _months(modelled)],
        }
        for test, counts in day.items()
    }


def _coverage(there, judged):
    months = _months(there.any(axis=1))
    return {
        "months": [calendar.month_name[m + 1] for m in months],
        "zone_scenes": there[months].T.tolist(),
        "judged": {test: counts[months].T.tolist() for test, counts in judged.items()},
    }


def _winters(seasons, seen):
    out = []
    for year in sorted({s.year for s in seasons}):
        mine = [(s, by_test) for s, by_test in zip(seasons, seen) if s.year == year]
        out.append({
            "winter": _winter(year),
            "scenes": len({o.scene_id for s, _ in mine for o in s.observations}),
            "scene_days": len({d for _, by_test in mine for d in by_test["classification"][0]}),
            "zone_scenes": sum(int((s.cells > 0).sum()) * len(by_test["classification"][0]) for s, by_test in mine),
            "judged": {t: sum(int((by_test[t][1] != cover.UNSEEN).sum()) for _, by_test in mine) for t in cover.TESTS},
        })  # fmt: skip
    return out


def _tests_agree(seen):
    """The two snow tests on every zone and day both judged."""
    counts = dict.fromkeys(("judged_by_both", "both_snow", "both_bare", "classification_only", "index_only"), 0)
    for by_test in seen:
        (c_dates, c_state), (i_dates, i_state) = by_test["classification"], by_test["index"]
        at = {d: k for k, d in enumerate(c_dates)}
        for d, by_index in zip(i_dates, i_state):
            by_class = c_state[at[d]]
            both = (by_class != cover.UNSEEN) & (by_index != cover.UNSEEN)
            c, i = by_class == cover.SNOW, by_index == cover.SNOW
            for key, where in (("judged_by_both", both), ("both_snow", both & c & i), ("both_bare", both & ~c & ~i),
                               ("classification_only", both & c & ~i), ("index_only", both & ~c & i)):  # fmt: skip
                counts[key] += int(where.sum())
    return counts


def _sensitivity(seasons, settings, as_set):
    def within(pairs):
        rows = _melt_out(pairs, [], settings.within_days)["aspect"]
        return [[r["within"], r["compared"]] for r in rows]

    out = [{"label": "as set", "within": {t: within(p) for t, p in as_set.items()}}]
    for label, both, scenes in VARIANTS:
        moved = SimpleNamespace(**{**vars(settings), **both})
        spells = SimpleNamespace(**{**vars(moved), **scenes})
        out.append({"label": label, "within": {t: within(p) for t, p in _all_pairs(seasons, moved, spells).items()}})
    return out


def summarize(seasons, notes, settings, stamp):
    """Everything the report says, as plain data, from replayed winters and their scenes."""
    if not seasons:
        raise ValueError("no winter could be replayed, so there is nothing to set beside the scenes")
    for s in seasons:
        _check(s)
    seen = [{t: cover.observed_states(s.observations, s.cells, settings, t) for t in cover.TESTS} for s in seasons]
    years = sorted({s.year for s in seasons})
    pairs = {t: [p for s, by_test in zip(seasons, seen) for p in _pairs(s, by_test[t], settings)] for t in cover.TESTS}
    melt = {t: _melt_out(p, years, settings.within_days) for t, p in pairs.items()}
    there, judged, day = _tally(seasons, seen, settings)
    last = max(s.dates[-1] for s in seasons)
    return {
        "notice": config.NOTICE,
        "source": snowcover.SOURCE.format(years[0], years[-1] + 1),
        "model": stamp,
        "model_ends": f"{last.day} {last:%B}",
        "settings": {k: getattr(settings, k) for k in ("min_valid_frac", "snow_frac", "model_swe_mm", "min_episode_days",
                                                       "min_snow_days", "within_days")} | {"min_winters": MIN_WINTERS},
        "tests": list(cover.TESTS),
        "notes": list(notes),
        "winters": _winters(seasons, seen),
        "melt_out": melt,
        "verdicts": _verdicts(melt),
        "on_the_day": _on_the_day(day, seasons),
        "coverage": _coverage(there, judged),
        "sensitivity": _sensitivity(seasons, settings, pairs),
        "tests_agree": _tests_agree(seen),
    }  # fmt: skip


def build(data_dir, cfg, params, tables_by_area, settings, stamp):
    """Replay every archived winter and set it beside the scenes archived for it."""
    seasons, notes = [], []
    for year in cfg.hindcast.winters:
        for area, tables in tables_by_area.items():
            season, why = _season(data_dir, cfg, params, year, area, tables)
            if season:
                seasons.append(season)
            if why:
                notes.append(f"{area} {_winter(year)}: {why}")
    return summarize(seasons, notes, settings, stamp)


def _both(c, i, show):
    return f"{show(c)} / {show(i)}"


def _days(x):
    return "-" if x is None else f"{x:g}"


def _melt_table(first, c_rows, i_rows, within_days):
    lines = [
        f"| {first} | zone-winters | compared | within {within_days} days | median error, days "
        f"| over {within_days} days early | over {within_days} days late | censored | no melt-out |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for c, i in zip(c_rows, i_rows):
        cells = [_both(c, i, lambda r: r["compared"]), _both(c, i, lambda r: _share(r["within"], r["compared"])),
                 _both(c, i, lambda r: _days(r["median_days"])), _both(c, i, lambda r: _share(r["early"], r["compared"])),
                 _both(c, i, lambda r: _share(r["late"], r["compared"])), _both(c, i, lambda r: r["censored"]),
                 _both(c, i, lambda r: r["left_out"])]  # fmt: skip
        lines.append(f"| {c['group']} | {c['zone_winters']} | {' | '.join(cells)} |")
    return lines


def _verdict_line(v):
    if not v["agree"]:
        return f"- {v['aspect']}: the two tests disagree. Classification: {v['classification']}. Index: {v['index']}."
    if v["classification"] == v["index"]:
        return f"- {v['aspect']}: {v['classification']} by both tests."
    return f"- {v['aspect']}: {v['classification']} by the classification, {v['index']} by the index."


def _day_table(first, c_rows, i_rows):
    lines = [
        f"| {first} | zone-scenes judged | agree | model bare, scene snow | model snow, scene bare |",
        "|---|---|---|---|---|",
    ]
    for c, i in zip(c_rows, i_rows):
        cells = [_both(c, i, lambda r: r["judged"])]
        cells += [_both(c, i, lambda r, k=k: _share(r[k], r["judged"]))
                  for k in ("agree", "model_bare_scene_snow", "model_snow_scene_bare")]  # fmt: skip
        lines.append(f"| {c['group']} | {' | '.join(cells)} |")
    return lines


def to_markdown(r):
    """The report as Markdown."""
    s, melt, cov, agree = r["settings"], r["melt_out"], r["coverage"], r["tests_agree"]
    c_all, i_all = melt["classification"]["all"], melt["index"]["all"]
    stamp = ", ".join(f"{k} {v}" for k, v in r["model"].items())
    week, half = s["within_days"], f"{100 * s['min_valid_frac']:.0f}%"
    close = sum(v["agree"] and v["classification"] == "within about a week" for v in r["verdicts"])
    lines = [
        "# Snow cover against Sentinel-2",
        "",
        f"> **{r['notice']}**",
        "",
        "This replays the snowpack model over archived HRRR weather and sets its snow cover beside what the Sentinel-2",
        f"satellites saw on the same slopes, over {len(r['winters'])} winters. It asks one thing: does the model's snow leave each",
        "slope when the scenes show it leaving? It is one check among several, and whatever it shows the notice above stands.",
        "The thresholds in the settings file were taken from the plan before the scene archive existed and have not been changed.",
        "The counting rules described below were written after one early look at a single area and winter, which already showed the model losing its snow early, and before the first full comparison.",
        "No rule or threshold was changed after seeing these results. What was added afterwards is the count of late snow, the last three sensitivity columns and the wording of the caveats.",
        f"Model: {stamp}.",
        "",
        r["source"],
        "",
        "## How to read this",
        "",
        "- A zone is the steep terrain of one peak in one elevation band and one of eight aspects. A zone-winter is one zone over one winter.",
        f"- The model has snow on a zone on a day when it holds at least {s['model_swe_mm']:g} mm of water there at the end of that local day.",
        f"- A scene judges a zone when at least {half} of its cells are clear ground or snow, not cloud, shadow or unknown. The zone counts as snow-covered when at least {100 * s['snow_frac']:.0f}% of those cells are snow.",
        "- Snow in a scene is told two ways, and every number that depends on it is given as classification / index. The classification is the scene classification that ships with each scene. The index is the normalised difference snow index from the green and short-wave infrared bands: at least 0.4, with green reflectance of at least 0.1.",
        "- The model's melt-out is the first day after its last day with snow. The scenes give a bracket, not a date: the last scene that showed snow and the first after it that showed the zone bare. Cloud and shadow widen the bracket.",
        "- The error is 0 when the model's date is inside the bracket, and otherwise the days to the bracket's nearer end. Negative means the model lost its snow early.",
        f"- Snow that came after a bare spell and did not last is ignored on both sides, but the two sides cannot measure that alike. In the model it is a spell shorter than {s['min_episode_days']} days, about the time between satellite passes. In the scenes it is snow whose first and last snowy scenes are under {s['min_episode_days']} days apart: in practice snow seen in a single scene, however far apart the bare scenes around it. Setting that snow aside can only make the scenes' melt-out earlier, which flatters a model that runs early. The sensitivity table gives the results with every snowy scene kept.",
        f"- A zone-winter with under {s['min_snow_days']} days of snow on either side has no melt-out to compare. The model's days are counted one by one; the scenes' are the days from the first to the last snowy scene of each spell, which runs short when scenes are sparse.",
        f"- The model's replay ends with its weather archive on {r['model_ends']}; the scenes go on past that. Where the model still has snow on its last day, or the scenes still show snow at the last one judged, the true error is not known. If the other side went bare more than {week} days before, the zone-winter is counted as early or late by at least that much, and the median uses that least value, so it understates. Otherwise it is censored: counted here, not scored.",
        f"- The gate for this check is melt-out by aspect within about a week of the scenes, over at least {s['min_winters']} winters. An aspect is called within about a week when at least half of its compared zone-winters are within {week} days.",
        "",
        "## Melt-out by aspect",
        "",
    ]  # fmt: skip
    lines += _melt_table("aspect", melt["classification"]["aspect"] + [c_all], melt["index"]["aspect"] + [i_all], week)
    lines += ["", f"Of the compared zone-winters, {c_all['bounds']} / {i_all['bounds']} are least values of the kind described above.",
              f"In {c_all['after_record']} / {i_all['after_record']} of the compared zone-winters the scenes' last snow fell after the model's record ended, on ground at least one scene had shown bare. Where that was a real melt-out the model had no weather for the new snow, and it is counted as early all the same.",
              "", "By elevation band:", ""]  # fmt: skip
    lines += _melt_table("band", melt["classification"]["band"], melt["index"]["band"], week)
    lines += ["", "By winter:", ""]
    lines += _melt_table("winter", melt["classification"]["winter"], melt["index"]["winter"], week)
    lines += ["", "## Verdict by aspect", ""]
    lines += [_verdict_line(v) for v in r["verdicts"]]
    lines += ["", f"By both tests, {close} of {len(r['verdicts'])} aspects are within about a week.",
              "", "## Snow on the day", "",
              "For every scene that judged a zone on a day the model has: did the model have snow there too?", ""]  # fmt: skip
    lines += _day_table("aspect", r["on_the_day"]["classification"]["aspect"], r["on_the_day"]["index"]["aspect"])
    lines += [""]
    lines += _day_table("month", r["on_the_day"]["classification"]["month"], r["on_the_day"]["index"]["month"])
    lines += ["", "## Coverage", "",
              "A zone-scene is one zone on one day with a scene. Judged means the scene saw enough of the zone to call it.", "",
              "| winter | scenes | days with a scene | zone-scenes | judged |", "|---|---|---|---|---|"]  # fmt: skip
    for w in r["winters"]:
        judged = _both(w["judged"]["classification"], w["judged"]["index"], lambda n: _share(n, w["zone_scenes"]))
        lines.append(f"| {w['winter']} | {w['scenes']} | {w['scene_days']} | {w['zone_scenes']} | {judged} |")
    lines += ["", "Share of zone-scenes judged, by aspect and month:", "",
              f"| aspect | {' | '.join(cov['months'])} |", "|---|" + "---|" * len(cov["months"])]  # fmt: skip
    for name, there, c, i in zip(
        ASP_NAMES, cov["zone_scenes"], cov["judged"]["classification"], cov["judged"]["index"]
    ):
        cells = [f"{_share(a, n)} / {_share(b, n)}" for n, a, b in zip(there, c, i)]
        lines.append(f"| {name} | {' | '.join(cells)} |")
    if r["notes"]:
        lines += ["", "Left out:", ""] + [f"- {note}" for note in r["notes"]]
    lines += ["", "## Sensitivity", "",
              f"The share of compared zone-winters within {week} days, as set and with one thing moved at a time: the water the model needs to count as snow-covered (model_swe_mm), the share of a zone's judged cells that must be snow (snow_frac), the shortest spell that counts on both sides (min_episode_days), and every snowy scene kept however briefly the snow was seen. An aspect is within about a week at 50% or more, so a cell that crosses 50% from one column to the next is a verdict that hangs on that choice.", "",
              "| aspect | " + " | ".join(v["label"] for v in r["sensitivity"]) + " |",
              "|---|" + "---|" * len(r["sensitivity"])]  # fmt: skip
    for k, name in enumerate(ASP_NAMES):
        cells = [
            _both(v["within"]["classification"][k], v["within"]["index"][k], lambda x: _share(*x))
            for v in r["sensitivity"]
        ]
        lines.append(f"| {name} | {' | '.join(cells)} |")
    same = agree["both_snow"] + agree["both_bare"]
    lines += [
        "",
        "## The two snow tests",
        "",
        f"On the {agree['judged_by_both']} zone-scenes both tests judged, they give the same answer on {_share(same, agree['judged_by_both'])}: "
        f"snow on {agree['both_snow']} and bare on {agree['both_bare']}. The classification alone shows snow on {agree['classification_only']}, the index alone on {agree['index_only']}.",
        "",
        "## Limits",
        "",
        "- Snow under forest canopy reads as vegetation, so a forested zone can look bare while snow lies under the trees.",
        "- The classification confuses bright cloud with snow, in both directions.",
        "- Low winter sun leaves north faces in shadow for weeks. Those scenes do not judge the zone, the bracket widens, and no date is guessed. The coverage table shows how much is lost.",
        "- A zone is judged as a whole. A slope that is half bare and half snow sits on the line and can fall either way from scene to scene.",
        "- The model's error mixes how much snow HRRR put on the slope with how fast the model melted it. This check cannot tell them apart.",
        "- The scenes say whether snow is there, not how deep it is or what state it is in.",
        "",
    ]  # fmt: skip
    return "\n".join(lines)
