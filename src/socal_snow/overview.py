"""overview.json: a few numbers for each area, for a page that lists them all."""

from datetime import timedelta

from socal_snowpack.grid import PROBLEMS

from .config import NOTICE
from .times import format_time, parse_time

HOUR = timedelta(hours=1)
DAY = timedelta(days=1)
ASPECTS = 8


def _steep(peak):
    return [z for z, cells in enumerate(peak["has_terrain"]) if cells]


def _level(value, levels):
    """0 to 3, an index into the four level words."""
    return sum(value >= levels[name] for name in ("watch", "elevated", "strong"))


def _new_snow(hours, cfg):
    newest, record = hours[-1]
    recent = [r for valid, r in hours if newest - valid < cfg.overview.new_snow_h * HOUR]
    totals = []
    for slug, peak in record["peaks"].items():
        # snowfall is the same on every aspect of a band
        top = max(_steep(peak)) // ASPECTS * ASPECTS
        totals.append(sum(r["peaks"][slug]["snow_mm"][top] for r in recent))
    return round(max(totals), 1)


def _storm(hours, cfg):
    """The newest run of wet hours at the wettest peak that adds up to a storm, or None."""
    o = cfg.overview
    slug = max(hours[-1][1]["peaks"], key=lambda s: sum(r["peaks"][s]["weather"]["precip_mm"] for _, r in hours))
    runs = []
    for valid, r in hours:
        weather = r["peaks"][slug]["weather"]
        if weather["precip_mm"] < o.wet_mm:
            continue
        if runs and valid - runs[-1][-1][0] <= o.dry_gap_h * HOUR:
            runs[-1].append((valid, weather))
        else:
            runs.append([(valid, weather)])
    for run in reversed(runs):
        mm = sum(w["precip_mm"] for _, w in run)
        if mm >= o.storm_mm:
            level = sum(w["precip_mm"] * w["snow_level_m"] for _, w in run) / mm
            return {"ended": format_time(run[-1][0]), "snow_level_m": round(level / 10) * 10}
    return None


def _low(hours, cfg):
    """The coldest night hour at the low band over the area's peaks. Tonight counts once the
    newest hour is far enough into it; before that the last finished night is used."""
    o = cfg.overview
    offset = timedelta(hours=cfg.site.utc_offset_h)
    local = hours[-1][0] + offset
    start = local.replace(hour=o.night_from_h)
    if start > local:
        start -= DAY
    if local < start.replace(hour=o.night_counts_from_h) + DAY:
        start -= DAY
    end = start.replace(hour=o.night_to_h) + DAY
    cold = [
        min(p["weather"]["t_c"][o.low_band] for p in r["peaks"].values())
        for valid, r in hours
        if start <= valid + offset <= end
    ]
    return {"night_of": start.date().isoformat(), "t_c": min(cold)} if cold else None


def _wind(peaks):
    weather = max((p["weather"] for p in peaks.values()), key=lambda w: w["wind_ms"])
    return {"speed_ms": weather["wind_ms"], "from_deg": weather["wind_from_deg"]}


def _worst(peak, problem):
    return max(peak[problem][z] for z in _steep(peak))


def _concerns(peaks, levels):
    """Up to two problems at watch or above, highest first, each with the peak it is highest on."""
    found = []
    for problem in PROBLEMS:
        slug = max(peaks, key=lambda s: _worst(peaks[s], problem))
        value = _worst(peaks[slug], problem)
        if value >= levels["watch"]:
            found.append((value, {"problem": problem, "level": _level(value, levels), "peak": slug}))
    # the sort is stable, so equal values stay in the order of PROBLEMS
    return [concern for _, concern in sorted(found, key=lambda f: -f[0])[:2]]


def _peak(peak, ice, levels):
    steep = _steep(peak)
    return {
        "level": _level(max(_worst(peak, problem) for problem in PROBLEMS), levels),
        "ice": [sum(peak["surface"][z] == ice for z in steep), len(steep)],
    }


def entry(records, levels, cfg):
    """One area's part of the overview, from its hour records, oldest first. Only steep zones
    count. An area with no hours yet has a null valid and nothing else."""
    if not records:
        return {"valid": None}
    hours = [(parse_time(r["valid"]), r) for r in records]
    newest = records[-1]
    ice = newest["surface_names"].index("ice")
    peaks = {slug: _peak(peak, ice, levels) for slug, peak in newest["peaks"].items()}
    return {
        "valid": newest["valid"],
        "new_snow_mm": _new_snow(hours, cfg),
        "storm": _storm(hours, cfg),
        "low": _low(hours, cfg),
        "wind": _wind(newest["peaks"]),
        "ice": [sum(p["ice"][k] for p in peaks.values()) for k in range(2)],
        "concerns": _concerns(newest["peaks"], levels),
        "peaks": peaks,
    }


def document(entries, ran_at, levels):
    """entries maps each area to its entry, in the order the page lists them."""
    return {"schema": 1, "notice": NOTICE, "ran_at": format_time(ran_at), "levels": levels, "areas": entries}
