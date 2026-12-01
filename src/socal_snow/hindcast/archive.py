"""Fill a points archive for a stretch of past hours, for several areas at once.

Safe to stop and run again: hours already archived are not fetched twice.
"""

from datetime import datetime, timedelta, timezone

from .. import points

HOUR = timedelta(hours=1)
# how far before a range to look for the row that a gap at its start is filled from: more
# than a month, so a gap is filled the same however the monthly runs happen to cut it
LOOK_BACK = timedelta(days=40)


def winter_bounds(year, cfg):
    """First hour of the winter that starts in a year, and the first hour after it."""

    def at(y, month_day):
        month, day = (int(v) for v in month_day.split("-"))
        return datetime(y, month, day, tzinfo=timezone.utc)

    return at(year, cfg.hindcast.winter_start), at(year + 1, cfg.hindcast.winter_end)


def _complete_hours(data_dir, slugs_by_area, start, end):
    """valid -> {area: Row} for the hours every area already has."""
    by_area = {a: {r.valid: r for r in points.load_rows(data_dir, a, start, end)} for a in slugs_by_area}
    shared = set.intersection(*(set(rows) for rows in by_area.values()))
    return {valid: {a: by_area[a][valid] for a in by_area} for valid in shared}


def _fill(data_dir, slugs_by_area, last, rows):
    """Archive interpolated rows for the hours between two archived hours; returns how many hours."""
    hours = 0
    for area, slugs in slugs_by_area.items():
        made = points.fill_gap(last[area], rows[area])
        for r in made:
            points.append_row(data_dir, area, slugs, r)
        hours = len(made)
    return hours


def archive_range(data_dir, slugs_by_area, start, end, fetch_rows):
    """Archive every hour from start to end inclusive. fetch_rows(valid) returns {area: Row}, or
    None when nothing is published for the hour; such hours are filled by interpolation once a
    later hour arrives. Returns how many hours were added, filled, already present, and left
    unfilled (at the very start with nothing earlier to fill from, or still missing at the end)."""
    have = _complete_hours(data_dir, slugs_by_area, start - LOOK_BACK, end)
    counts = {"added": 0, "filled": 0, "present": 0, "open_gap_h": 0}
    earlier = [v for v in have if v < start]
    last = have[max(earlier)] if earlier else None
    reached = start - HOUR
    valid = start
    while valid <= end:
        rows = have.get(valid)
        if rows is not None:
            counts["present"] += 1
        else:
            rows = fetch_rows(valid)
            if rows is None:
                valid += HOUR
                continue
            rows = {a: points.append_row(data_dir, a, slugs_by_area[a], r) for a, r in rows.items()}
            counts["added"] += 1
        if last is None:
            counts["open_gap_h"] += round((valid - start) / HOUR)
        else:
            counts["filled"] += _fill(data_dir, slugs_by_area, last, rows)
        last, reached = rows, valid
        valid += HOUR
    counts["open_gap_h"] += round((end - reached) / HOUR)
    return counts
