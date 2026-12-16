"""Forecaster ratings lined up with a zone's daily weather, and a count of what did not line up."""

import csv
import io

from .daytable import FULL_DAY_H


def _weather(text):
    return {(r["date"], r["band"]): r for r in csv.DictReader(io.StringIO(text))}


def join(labels, tables, zone_of_center):
    """Rows of weather plus level and problems, and why the rest are missing.

    tables holds each zone's daily table as CSV text; zone_of_center maps a center to our zone.
    A day short of 24 hours of weather is not used."""
    weather = {zone: _weather(text) for zone, text in tables.items()}
    counts = dict.fromkeys(("joined", "no_rating", "no_weather", "short_day", "other_center", "unrated_weather"), 0)
    rows, used = [], set()
    for lab in labels:
        zone = zone_of_center.get(lab.center)
        key = (zone, lab.day.isoformat(), lab.band)
        if zone is not None and key in used:
            raise ValueError(f"{lab.center} has two ratings for {lab.day} {lab.band}; ratings are matched by center")
        used.add(key)
        line = weather.get(zone, {}).get(key[1:])
        if zone is None:
            counts["other_center"] += 1
        elif lab.level == 0:
            counts["no_rating"] += 1
        elif line is None:
            counts["no_weather"] += 1
        elif int(line["hours"]) < FULL_DAY_H:
            counts["short_day"] += 1
        else:
            counts["joined"] += 1
            rows.append({"zone": zone, **line, "level": str(lab.level), "problems": ";".join(lab.problems)})
    counts["unrated_weather"] = sum(
        int(line["hours"]) >= FULL_DAY_H and (zone, *key) not in used
        for zone, lines in weather.items()
        for key, line in lines.items()
    )
    return rows, counts


def to_csv(rows):
    out = io.StringIO()
    writer = csv.DictWriter(out, list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue()
