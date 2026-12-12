"""Field reports from Kickstep Community set beside the model at the same place and time.

Community exports the tapped answers of its live conditions reports with no name, note or photo.
A report is paired through its route's point with the nearest peak, and its surface, snow line
and signs of instability are compared with the published hours of that time of day.
"""
import hashlib
import json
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


def _zones(report, head):
    """The zones a report names: the band of its elevation, the sector of each aspect."""
    if report["surface_ft"] is None or not report["aspects"]:
        return []
    edges = head["band_edges_m"]
    height = report["surface_ft"] / FT_PER_M
    if not edges[0] <= height < edges[-1]:
        return []
    band = max(b for b, low in enumerate(edges[:-1]) if height >= low)
    letters = [a.lower() for a in head["aspects"]]
    return sorted(band * len(letters) + letters.index(a) for a in report["aspects"] if a in letters)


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


def _snow_line(report, hours, slug):
    if not report["no_snow"] and report["snow_line_ft"] is None:
        return None
    head, peak = hours[-1], hours[-1]["peaks"][slug]
    letters = [a.lower() for a in head["aspects"]]
    sectors = [letters.index(a) for a in report["aspects"] if a in letters] or range(len(letters))
    bands = range(len(head["band_edges_m"]) - 1)
    snowy = [b for b in bands if any(peak["snow_mm"][b * len(letters) + s] > 0 for s in sectors)]
    if report["no_snow"]:
        return {"said_no_snow": True, "model_has_snow": bool(snowy)}
    if not snowy:
        return {"said_ft": report["snow_line_ft"], "model_has_snow": False}
    model_ft = round(head["band_edges_m"][snowy[0]] * FT_PER_M)
    if snowy[0] == 0:
        # snow in the lowest band: the model's line is somewhere below what it covers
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


def _digest(report):
    return hashlib.sha256(json.dumps(report, sort_keys=True).encode()).hexdigest()[:12]


def pair(report, read, levels, cfg):
    """One report beside the model. read(area, first, last) gives the published hours in a span.
    A report that cannot be placed comes back with `unpaired` and the reason."""
    row = {"id": report["id"], "digest": _digest(report)}
    place, why = _place(report["route"], cfg)
    hours = place and read(place[0], *_span(report, cfg))
    if place and not hours:
        why = WAITING
    if why:
        return {**row, "unpaired": why}
    area, slug = place
    zones = _zones(report, hours[0])
    return {
        **row,
        "seen_on": report["seen_on"],
        "time_of_day": report["time_of_day"],
        "area": area,
        "peak": slug,
        "zones": zones,
        "surface": _surface(report, zones, hours, slug),
        "snow_line": _snow_line(report, hours, slug),
        "signs": _signs(report, zones, hours, slug, levels),
        "unknown": [word for word in report["surface"] if word not in SURFACES and word not in NOT_SCORED],
    }


def sync(export, kept, read, levels, cfg):
    """The rows for an export, reusing kept rows whose report has not changed. A report that is
    no longer in the export has no row, so one taken down is gone at the next run."""
    if export.get("schema") != SCHEMA or not isinstance(export.get("reports"), list):
        raise ValueError(f"the export is not schema {SCHEMA} with a list of reports")
    had = {row["id"]: row for row in kept}
    rows = []
    for report in export["reports"]:
        old = had.get(report["id"])
        fresh = old and old["digest"] == _digest(report) and old.get("unpaired") != WAITING
        rows.append(old if fresh else pair(report, read, levels, cfg))
    return rows


def _count(table, key):
    table[key] = table.get(key, 0) + 1


def summary(rows, now):
    """Counts only: nothing here names a report, its day or its route."""
    paired = [row for row in rows if "unpaired" not in row]
    unpaired, by_peak, by_word, unknown = {}, {}, {}, set()
    seen, none_seen, differences = {}, {}, []
    no_snow = {"scored": 0, "model_agrees": 0}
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
            no_snow["scored"] += 1
            no_snow["model_agrees"] += not line["model_has_snow"]
        elif line and "model_minus_said_ft" in line:
            differences.append(line["model_minus_said_ft"])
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
        "snow_line": {"scored": len(differences), "model_minus_said_ft": sorted(differences), "no_snow": no_snow},
        "signs": {"seen": seen, "none_seen": none_seen},
        "unknown_words": sorted(unknown),
    }


# the roadmap's own line for when the counts start to mean something
ENOUGH = 50


def _table(head, rows):
    lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    return "\n".join(lines + ["| " + " | ".join(str(cell) for cell in row) + " |" for row in rows])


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
        out += [f"{made['reports']} reports so far, {made['paired']} of them paired with a peak.{few}", ""]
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
        if line["scored"] or line["no_snow"]["scored"]:
            out += ["## Snow line", ""]
            if line["scored"]:
                out += [
                    "The model's line is the lower edge of its lowest band holding snow, so it moves in steps of about 1,000 ft. "
                    f"Model less reported, in feet: {', '.join(str(d) for d in line['model_minus_said_ft'])}.",
                    "",
                ]
            if line["no_snow"]["scored"]:
                out += [f"No snow was reported {line['no_snow']['scored']} times; the model had none either {line['no_snow']['model_agrees']} times.", ""]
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
        "No name, note or photo is read, and a report taken down there is dropped here at the next hourly run.",
        "- A report belongs to the nearest peak within 2 km of its route's point. Its zones are the band of the elevation it gives "
        "and the sector of each aspect it gives.",
        "- The model is read over the hours of the time of day the report gives, from the hours as they were published.",
        "- Surface: powder is set beside the model's powder, wind beside wind-affected, crust and ice beside firm or ice, "
        "corn and slush beside soft or wet, rotten beside wet. Mixed is not scored.",
        f"- Counted at {made['made']}.",
        "",
    ]
    return "\n".join(out)
