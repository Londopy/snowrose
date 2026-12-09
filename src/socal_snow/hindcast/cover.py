"""When a zone's snow went, by the model's replay and by the archived scene counts.

The model gives a date. The scenes give a bracket: the last one that showed snow and the first
bare one after it. Cloud and shadow only ever widen a bracket.
"""

from datetime import timedelta
from itertools import groupby

import numpy as np

SNOW, BARE, UNSEEN = 1, 0, -1
TESTS = ("classification", "index")
DAY = timedelta(days=1)


def observed_states(observations, cells, settings, test):
    """Each scene day and, per zone, 1 for snow, 0 for bare and -1 for not judged, by the scene
    classification or the snow index. Of several scenes on a day a zone takes the one that saw
    most of it. The day is the UTC one; the satellite passes here in the local morning."""
    if test not in TESTS:
        raise ValueError(f"no snow test called {test!r}; there are {' and '.join(TESTS)}")
    by_index = test == "index"
    usable = sorted((o for o in observations if not by_index or o.index is not None), key=lambda o: o.when)
    days = [(day, list(seen)) for day, seen in groupby(usable, key=lambda o: o.when.date())]
    state = np.full((len(days),) + cells.shape, UNSEEN, np.int8)
    for i, (_, seen) in enumerate(days):
        valid = np.stack([o.valid for o in seen])
        fullest = valid.argmax(axis=0)[None]
        valid = np.take_along_axis(valid, fullest, 0)[0]
        snow = np.take_along_axis(np.stack([o.index if by_index else o.snow for o in seen]), fullest, 0)[0]
        judged = (cells > 0) & (valid >= settings.min_valid_frac * cells)
        state[i][judged] = snow[judged] >= settings.snow_frac * valid[judged]
    return [day for day, _ in days], state


def model_snow(days, settings):
    """Where the replayed model has snow on the ground at the end of each day."""
    return days.swe_mm >= settings.model_swe_mm


def _spells(flags):
    """The first index and the one past the last of each run of true values."""
    edges = np.flatnonzero(np.diff(np.concatenate(([False], flags, [False])).astype(np.int8)))
    return edges.reshape(-1, 2)


def melt_out_model(snow, dates, settings):
    """The first day after a zone's last snow, "still" when snow reaches the last day, or "never"
    for a winter with too little snow to have one. A spell the satellite could have missed does
    not count: one that starts after a bare day, ends before the last day and is shorter than
    the revisit."""
    kept = [(a, b) for a, b in _spells(snow) if a == 0 or b == len(snow) or b - a >= settings.min_episode_days]
    if sum(b - a for a, b in kept) < settings.min_snow_days:
        return "never"
    last = kept[-1][1]
    return "still" if last == len(snow) else dates[last]


def _seen_spells(dates, state, settings):
    """The days of the scenes that judged a zone, and the snow spells among them that count, as
    the first scene of each and the one past its last. Snow between bare scenes whose first and
    last snowy scenes are under the revisit apart is set aside. That goes further than the
    model's rule for short spells: snow seen in one scene is dropped however long it may have
    lain. A spell's days are those from its first to its last snowy scene, and none count in a
    winter with too few."""
    judged = [d for d, s in zip(dates, state) if s != UNSEEN]
    kept, days = [], 0
    for a, b in _spells(state[state != UNSEEN] == SNOW):
        span = (judged[b - 1] - judged[a]).days + 1
        if a == 0 or b == len(judged) or span >= settings.min_episode_days:
            kept.append((a, b))
            days += span
    return judged, kept if days >= settings.min_snow_days else []


def melt_out_observed(dates, state, settings):
    """The last scene that showed snow on a zone and the first bare one after it (None while the
    snow is still there at the last scene judged), or "never"."""
    judged, kept = _seen_spells(dates, state, settings)
    if not kept:
        return "never"
    after = kept[-1][1]
    return judged[after - 1], judged[after] if after < len(judged) else None


def new_snow_after(dates, state, day, settings):
    """Whether the snow that sets a zone's bracket first showed after a day, on ground a scene
    had shown bare."""
    judged, kept = _seen_spells(dates, state, settings)
    if not kept:
        return False
    first = kept[-1][0]
    return bool(first > 0 and judged[first] > day)


def error_days(model_date, bracket):
    """How far the model's melt-out is outside the scenes' bracket, negative when it is early."""
    last_snow, first_bare = bracket
    if model_date < last_snow:
        return (model_date - last_snow).days
    return max(0, (model_date - first_bare).days)


def compare(model, bracket, last_day, settings):
    """How one zone-winter is counted. "scored" with the error in days; "bound" when one side
    still had snow at the end of its record and the other was bare more than within_days
    before, with the least the error can be; "censored" when it cannot be told; "left out"
    when either side has no melt-out. last_day is the model's last day."""
    if model == "never" or bracket == "never":
        return "left out", None
    last_snow, first_bare = bracket
    if model == "still":
        late = (last_day + DAY - first_bare).days if first_bare else 0
        return ("bound", late) if late > settings.within_days else ("censored", None)
    if first_bare is None:
        early = (model - last_snow).days
        return ("bound", early) if early < -settings.within_days else ("censored", None)
    return "scored", error_days(model, bracket)
