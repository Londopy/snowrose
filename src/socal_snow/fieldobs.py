"""Field reports from Kickstep Community set beside the model at the same place and time.

Community exports the tapped answers of its live conditions reports with no name, note or photo.
A report is paired through its route's point with the nearest peak, and its surface, snow line
and signs of instability are compared with the published hours of that time of day.
"""
import math
from datetime import date, datetime, timedelta, timezone

from socal_snowpack.grid import PROBLEMS

from . import config
from .times import format_time

SCHEMA = 1
EXPORT_URL = "https://community.kickstep.londo.me/conditions/export.json"
NOTICE = (
    "Counts of field reports set beside an unvalidated model. Each report is what one person saw on "
    "one day; agreement here says nothing about whether a slope is safe."
)
# the same reach the map shades around a summit
REACH_M = 2000.0
FT_PER_M = 3.28084
# local clock hours each answer covers, as the first and last hour's end
TIMES = {"before_sunrise": (4, 7), "morning": (8, 11), "midday": (12, 14), "afternoon": (15, 18), "night": (19, 23)}
WHOLE_DAY = (1, 24)
# Community's words for a surface and the model classes each can stand for; "mixed" names no class
SURFACES = {
    "powder": {"powder"},
    "wind": {"wind-affected"},
    "crust": {"firm", "ice"},
    "ice": {"firm", "ice"},
    "corn": {"soft", "wet"},
    "slush": {"soft", "wet"},
    "rotten": {"wet"},
}
NOT_SCORED = {"mixed"}
NONE_SEEN = "none_seen"
WORDS = ("none noted", "watch", "elevated", "strong signal")
WAITING = "no model hours yet"
UNREADABLE = "report could not be read"
STEP_FT = 1000


def _distance_m(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 2 * 6371000.0 * math.asin(math.sqrt(a))


def _place(route, cfg):
    """The area and peak a route's point belongs to, or the reason it has none."""
    if not route or route.get("lat") is None or route.get("lon") is None:
        return None, "route has no point"
    near = min(
        ((_distance_m(route["lat"], route["lon"], lat, lon), area, slug)
         for area in config.area_names(cfg) for slug, _, _, lat, lon, _ in config.area_peaks(cfg, area)),
    )  # fmt: skip
    if near[0] > REACH_M:
        return None, "no peak within 2 km"
    return near[1:], None


def _span(report, cfg):
    first, last = TIMES.get(report["time_of_day"], WHOLE_DAY)
    day = date.fromisoformat(report["seen_on"])
    midnight = datetime(day.year, day.month, day.day, tzinfo=timezone.utc) - timedelta(hours=cfg.site.utc_offset_h)
    return midnight + timedelta(hours=first), midnight + timedelta(hours=last)


def _band(report, head):
    """The band a report's elevation falls in, or None when it gives none or one outside the model's bands."""
    if report["surface_ft"] is None:
        return None
    edges = head["band_edges_m"]
    height = report["surface_ft"] / FT_PER_M
    if not edges[0] <= height < edges[-1]:
        return None
    return max(b for b, low in enumerate(edges[:-1]) if height >= low)


def _sectors(report, head):
    letters = [a.lower() for a in head["aspects"]]
    return [letters.index(a) for a in report["aspects"] if a in letters]


def _zones(report, head):
    """The zones a report names: the band of its elevation, the sector of each aspect."""
    band = _band(report, head)
    if band is None:
        return []
    return sorted(band * len(head["aspects"]) + s for s in _sectors(report, head))


def _surface(report, zones, hours, slug):
    said = [word for word in report["surface"] if word in SURFACES]
    if not said or not zones:
        return None
    names = hours[0]["surface_names"]
    seen = {names[h["peaks"][slug]["surface"][z]] for h in hours for z in zones if h["peaks"][slug]["has_terrain"][z]}
    if not seen:
        return None
    model = [name for name in names if name in seen]
    return {"said": said, "model": model, "agrees": any(SURFACES[word] & seen for word in said)}


def _snowy(head, peak, sectors):
    """For each band with steep ground on those aspects, whether the model has snow lying there.
    Snow on the ground is any surface but "none"; snow_mm is only what fell in the hour."""
    bare = head["surface_names"].index("none")
    across = len(head["aspects"])
    found = {}
    for band in range(len(head["band_edges_m"]) - 1):
        judged = [band * across + s for s in sectors if peak["has_terrain"][band * across + s]]
        if judged:
            found[band] = any(peak["surface"][z] != bare for z in judged)
    return found


def _snow_line(report, hours, slug):
    if not report["no_snow"] and report["snow_line_ft"] is None:
        return None
    head, peak = hours[-1], hours[-1]["peaks"][slug]
    bands = _snowy(head, peak, _sectors(report, head) or range(len(head["aspects"])))
    if report["no_snow"]:
        # no snow where the party went: the model is asked about that band and the ones below it
        top = _band(report, head)
        return {"said_no_snow": True, "model_has_snow": None if top is None else any(has for b, has in bands.items() if b <= top)}
    snowy = [b for b, has in bands.items() if has]
    if not snowy:
        return {"said_ft": report["snow_line_ft"], "model_has_snow": False}
    model_ft = round(head["band_edges_m"][snowy[0]] * FT_PER_M)
    if snowy[0] == min(bands):
        # snow in the lowest band the model judges there: its line is somewhere at or below that
        return {"said_ft": report["snow_line_ft"], "model_ft": model_ft, "model_at_or_below": True}
    return {"said_ft": report["snow_line_ft"], "model_ft": model_ft, "model_minus_said_ft": model_ft - report["snow_line_ft"]}


def _signs(report, zones, hours, slug, levels):
    if not report["instability"]:
        return None
    lines = sorted(levels.values())
    top = 0
    for h in hours:
        peak = h["peaks"][slug]
        where = zones or [z for z, there in enumerate(peak["has_terrain"]) if there]
        top = max([top, *(peak[key][z] for key in PROBLEMS for z in where)])
    return {"seen": [s for s in report["instability"] if s != NONE_SEEN], "model": WORDS[sum(top >= line for line in lines)]}


def pair(report, read, levels, cfg):
    """One report beside the model. read(area, first, last) gives the published hours in a span.
    A report that cannot be placed comes back with `unpaired` and the reason. The row names no report."""
    place, why = _place(report["route"], cfg)
    hours = place and read(place[0], *_span(report, cfg))
    if place and not hours:
        why = WAITING
    if why:
        return {"unpaired": why}
    area, slug = place
    zones = _zones(report, hours[0])
    return {
        "area": area,
        "peak": slug,
        "zones": zones,
        "surface": _surface(report, zones, hours, slug),
        "snow_line": _snow_line(report, hours, slug),
        "signs": _signs(report, zones, hours, slug, levels),
        "unknown": [word for word in report["surface"] if word not in SURFACES and word not in NOT_SCORED],
    }


def _pair_or_set_aside(report, read, levels, cfg):
    try:
        return pair(report, read, levels, cfg)
    except (KeyError, TypeError, ValueError):
        # one report of an unexpected shape must not stop the others being counted
        return {"unpaired": UNREADABLE}


def sync(export, read, levels, cfg):
    """A row for each report in the export, paired afresh every run: nothing is kept between runs,
    so a report taken down is out of the next count and one seen early is read again once its hours exist."""
    if export.get("schema") != SCHEMA or not isinstance(export.get("reports"), list):
        raise ValueError(f"the export is not schema {SCHEMA} with a list of reports")
    return [_pair_or_set_aside(report, read, levels, cfg) for report in export["reports"]]


def _count(table, key):
    table[key] = table.get(key, 0) + 1


def summary(rows, now):
    """Counts only: nothing here names a report, its day or its route."""
    paired = [row for row in rows if "unpaired" not in row]
    unpaired, by_peak, by_word, unknown = {}, {}, {}, set()
    seen, none_seen, steps = {}, {}, {}
    no_snow = {"scored": 0, "model_agrees": 0, "no_elevation": 0}
    model_no_snow = model_at_or_below = 0
    for row in rows:
        if "unpaired" in row:
            _count(unpaired, row["unpaired"])
    for row in paired:
        _count(by_peak, row["peak"])
        unknown.update(row["unknown"])
        if row["surface"]:
            for word in row["surface"]["said"]:
                tally = by_word.setdefault(word, {"scored": 0, "agree": 0})
                tally["scored"] += 1
                tally["agree"] += bool(SURFACES[word] & set(row["surface"]["model"]))
        line = row["snow_line"]
        if line and "said_no_snow" in line:
            if line["model_has_snow"] is None:
                no_snow["no_elevation"] += 1
            else:
                no_snow["scored"] += 1
                no_snow["model_agrees"] += not line["model_has_snow"]
        elif line and "model_minus_said_ft" in line:
            # steps of 1,000 ft, the model's own resolution: single differences would name single reports
            _count(steps, line["model_minus_said_ft"] // STEP_FT * STEP_FT)
        elif line:
            model_no_snow += line.get("model_has_snow") is False
            model_at_or_below += line.get("model_at_or_below", False)
        if row["signs"]:
            _count(seen if row["signs"]["seen"] else none_seen, row["signs"]["model"])
    scored = [row["surface"] for row in paired if row["surface"]]
    return {
        "schema": SCHEMA,
        "notice": NOTICE,
        "made": format_time(now),
        "reports": len(rows),
        "paired": len(paired),
        "unpaired": unpaired,
        "by_peak": dict(sorted(by_peak.items())),
        "surface": {"scored": len(scored), "agree": sum(s["agrees"] for s in scored), "by_word": dict(sorted(by_word.items()))},
        "snow_line": {
            "scored": sum(steps.values()),
            "by_1000_ft": {str(step): steps[step] for step in sorted(steps)},
            "model_no_snow": model_no_snow,
            "model_at_or_below": model_at_or_below,
            "no_snow": no_snow,
        },
        "signs": {"seen": seen, "none_seen": none_seen},
        "unknown_words": sorted(unknown),
    }


# the roadmap's own line for when the counts start to mean something
ENOUGH = 50


def _table(head, rows):
    lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    return "\n".join(lines + ["| " + " | ".join(str(cell) for cell in row) + " |" for row in rows])


def _times(n):
    return {1: "once", 2: "twice"}.get(n, f"{n} times")


def _step_name(step):
    """A 1,000 ft step of model less reported, in words: where the model's line sits beside the reported one."""
    if step >= 0:
        return f"{step:,} to {step + STEP_FT - 1:,} above"
    return f"{-step - STEP_FT + 1:,} to {-step:,} below"


def to_markdown(made):
    """The counts as a report. It says how many reports there are before it says anything else."""
    out = [
        "# Field reports beside the model",
        "",
        "> **Experimental model run. Not validated against field observations. Not an avalanche forecast.**",
        "",
    ]
    if not made["reports"]:
        out += ["No reports yet.", ""]
    else:
        few = "" if made["reports"] >= ENOUGH else " That is far too few to say how well the model does."
        count = "1 report" if made["reports"] == 1 else f"{made['reports']} reports"
        out += [f"{count} so far, {made['paired']} of them paired with a peak.{few}", ""]
        surface = made["surface"]
        if surface["scored"]:
            out += [
                "## Surface",
                "",
                f"{surface['agree']} of {surface['scored']} reports named a surface the model showed in that zone at that time of day.",
                "",
                _table(["reported", "times", "model agreed"], [[w, t["scored"], t["agree"]] for w, t in surface["by_word"].items()]),
                "",
            ]
        line = made["snow_line"]
        no_snow = line["no_snow"]
        if line["scored"] or line["model_no_snow"] or line["model_at_or_below"] or no_snow["scored"] or no_snow["no_elevation"]:
            out += ["## Snow line", ""]
            if line["scored"]:
                out += [
                    "The model's line is the lower edge of its lowest band with snow on the ground, so it moves in steps of about 1,000 ft.",
                    "",
                    _table(["model's line, ft from the reported one", "reports"],
                           [[_step_name(int(step)), n] for step, n in line["by_1000_ft"].items()]),
                    "",
                ]  # fmt: skip
            if line["model_at_or_below"]:
                out += [f"The model had snow down to the lowest ground it judges {_times(line['model_at_or_below'])}, so its line could not be set beside the reported one.", ""]
            if line["model_no_snow"]:
                out += [f"A snow line was reported {_times(line['model_no_snow'])} where the model had no snow on the ground.", ""]
            if no_snow["scored"]:
                out += [f"No snow was reported {_times(no_snow['scored'])} with an elevation; the model had none at or below it {_times(no_snow['model_agrees'])}.", ""]
            if no_snow["no_elevation"]:
                out += [f"No snow was reported {_times(no_snow['no_elevation'])} without an elevation, which cannot be set beside the model.", ""]
        signs = made["signs"]
        if signs["seen"] or signs["none_seen"]:
            out += [
                "## Signs of instability",
                "",
                "A table, not a score: one party seeing no sign is weak evidence that there was none.",
                "",
                _table(["model's highest level", "a sign was seen", "none was seen"],
                       [[w, signs["seen"].get(w, 0), signs["none_seen"].get(w, 0)] for w in WORDS if w in signs["seen"] or w in signs["none_seen"]]),
                "",
            ]  # fmt: skip
        if made["unpaired"]:
            out += ["## Reports not paired", "", _table(["why", "reports"], sorted(made["unpaired"].items())), ""]
        if made["unknown_words"]:
            out += [f"Surface words the comparison does not know: {', '.join(made['unknown_words'])}.", ""]
    out += [
        "## How a report is paired",
        "",
        "- The reports are the tapped answers of conditions reports on [Kickstep Community](https://community.kickstep.londo.me/). "
        "No name, note or photo is read. Every hourly run counts afresh from the reports that are up, so one taken down "
        "is out of the next count; counts already published stay in the data branch's history.",
        "- A report belongs to the nearest peak within 2 km of its route's point. Its zones are the band of the elevation it gives "
        "and the sector of each aspect it gives.",
        "- Snow on the ground is any surface the model does not call none, on steep ground of the aspects the report gives. "
        "A report of no snow is set beside the model at its elevation and below.",
        "- The model is read over the hours of the time of day the report gives, from the hours as they were published.",
        "- Surface: powder is set beside the model's powder, wind beside wind-affected, crust and ice beside firm or ice, "
        "corn and slush beside soft or wet, rotten beside wet. Mixed is not scored.",
        f"- Counted at {made['made']}.",
        "",
    ]
    return "\n".join(out)
