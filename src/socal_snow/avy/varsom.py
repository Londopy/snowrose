"""Norway's published danger ratings, as labels for the model. They give one level for a whole
region and the heights of each avalanche problem, not a level per band."""

import csv
import io
import json
from datetime import date, timedelta

from .labels import BANDS, COLUMNS

# their problem type to ours
PROBLEMS = {
    3: "dry_loose",
    5: "wet_loose",
    7: "storm_slab",
    10: "wind_slab",
    30: "persistent_slab",
    37: "deep_slab",
    45: "wet_slab",
    50: "glide",
}
NOT_GIVEN = 0
KEPT = ("ValidFrom", "DangerLevel", "RegionId", "IsTendency")
KEPT_OF_PROBLEM = ("AvalancheProblemId", "AvalancheProblemTypeId", "AvalancheProblemTypeName", "ExposedHeight1", "ExposedHeight2", "ExposedHeightFill")  # fmt: skip


def fetch(http, region, first, last, cfg):
    """The ratings from first to last, with only what the labels need."""
    url = f"{cfg.norway.ratings_url}/AvalancheWarningByRegion/Detail/{region}/2/{first}/{last}"
    out = []
    for w in json.loads(http.get(url)):
        if w["RegionId"] != region:
            raise ValueError(f"asked for region {region}, got {w['RegionId']}")
        problems = [{k: p[k] for k in KEPT_OF_PROBLEM} for p in w["AvalancheProblems"] or []]
        out.append({**{k: w[k] for k in KEPT}, "problems": problems})
    start, days = date.fromisoformat(first), (date.fromisoformat(last) - date.fromisoformat(first)).days + 1
    if sorted(w["ValidFrom"][:10] for w in out) != [(start + timedelta(n)).isoformat() for n in range(days)]:
        raise ValueError(f"region {region}: {len(out)} ratings from {first} to {last}, not one for each of the {days} days")
    return out


def gap_m(problem, height_m):
    """How far a height is from where a problem is said to be: 0 inside it, None when it gives no heights."""
    low, high = sorted((problem["ExposedHeight1"], problem["ExposedHeight2"]))
    if problem["ExposedHeightFill"] == 1:
        return max(0, problem["ExposedHeight1"] - height_m)
    if problem["ExposedHeightFill"] == 2:
        return max(0, height_m - problem["ExposedHeight1"])
    if problem["ExposedHeightFill"] == 3:
        return 0 if height_m >= high or height_m <= low else min(high - height_m, height_m - low)
    if problem["ExposedHeightFill"] == 4:
        return max(0, low - height_m, height_m - high)
    return None


def _name(problem):
    number = problem["AvalancheProblemTypeId"]
    if number not in PROBLEMS:
        raise ValueError(f"no name of ours for avalanche problem {number} ({problem['AvalancheProblemTypeName']})")
    return PROBLEMS[number]


def _counted(main, heights):
    """The bands a level counts for: those its main problem reaches, or the nearest one when it
    reaches none, the higher of two as near. The above band alone with no problem or no heights."""
    gaps = {band: gap_m(main, h) for band, h in heights.items()} if main else {}
    if None in gaps.values() or not gaps:
        return [band for band in heights if band == "above"]
    least = min(gaps.values())
    nearest = [band for band, gap in gaps.items() if gap == least]
    return nearest if least == 0 else nearest[-1:]


def rows(slug, warnings, bands_m):
    """Label rows, a region's one level set on the bands it counts for."""
    heights = {band: bands_m[band] for band in BANDS if bands_m[band] is not None}
    out = []
    for w in warnings:
        if w["IsTendency"]:
            continue
        level = int(w["DangerLevel"])
        ranked = sorted(w["problems"], key=lambda p: p["AvalancheProblemId"])
        main = ranked[0] if ranked and level else None
        for band in _counted(main, heights):
            named = {_name(p) for p in ranked if p["AvalancheProblemTypeId"] != NOT_GIVEN and (p is main or not gap_m(p, heights[band]))}
            out.append([slug, str(w["RegionId"]), date.fromisoformat(w["ValidFrom"][:10]).isoformat(), band, level, ";".join(sorted(named))])
    return out


def to_csv(lines):
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(COLUMNS)
    writer.writerows(lines)
    return out.getvalue()
