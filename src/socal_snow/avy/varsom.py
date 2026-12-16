"""Norway's published danger ratings, as labels for the model. They give one level for a whole
region and the heights of each avalanche problem, not a level per band."""

import csv
import io
import json
from datetime import date

from .labels import COLUMNS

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
    return out


def covers(problem, height_m):
    """Whether a problem is said to be at a height. None when it gives no heights."""
    top, bottom = problem["ExposedHeight1"], problem["ExposedHeight2"]
    if problem["ExposedHeightFill"] == 1:
        return height_m >= top
    if problem["ExposedHeightFill"] == 2:
        return height_m <= top
    if problem["ExposedHeightFill"] == 3:
        return height_m >= max(top, bottom) or height_m <= min(top, bottom)
    if problem["ExposedHeightFill"] == 4:
        return min(top, bottom) <= height_m <= max(top, bottom)
    return None


def _name(problem):
    number = problem["AvalancheProblemTypeId"]
    if number not in PROBLEMS:
        raise ValueError(f"no name of ours for avalanche problem {number} ({problem['AvalancheProblemTypeName']})")
    return PROBLEMS[number]


def rows(slug, warnings, bands_m):
    """Label rows. The region's level counts for the bands its main problem reaches, and for the
    above band alone when no problem or no height is given."""
    out = []
    for w in warnings:
        if w["IsTendency"]:
            continue
        level = int(w["DangerLevel"])
        ranked = sorted(w["problems"], key=lambda p: p["AvalancheProblemId"])
        for band, height in bands_m.items():
            if height is None:
                continue
            reached = covers(ranked[0], height) if ranked and level else None
            if reached or (reached is None and band == "above"):
                named = {_name(p) for p in ranked if p["AvalancheProblemTypeId"] != NOT_GIVEN and covers(p, height) is not False}
                out.append([slug, str(w["RegionId"]), date.fromisoformat(w["ValidFrom"][:10]).isoformat(), band, level, ";".join(sorted(named))])
    return out


def to_csv(lines):
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(COLUMNS)
    writer.writerows(lines)
    return out.getvalue()
