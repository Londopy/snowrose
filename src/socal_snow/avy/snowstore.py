"""Whether a band has snow on the ground, from its daily table: what fell, less a melt for each
degree above freezing. It stands for the shaded slopes, where snow lies longest, because calling
snow bare is the mistake that matters."""

import numpy as np
from socal_snowpack.grid import ASP_NAMES, BANDS_M

from ..hindcast.cover import TESTS

SHADED = [ASP_NAMES.index(a) for a in ("N", "NE", "NW")]


def on_ground(series, cfg, melt=None):
    """The snow water on the ground at the end of each day, from nothing each winter. A day
    without weather leaves it as it was."""
    melt = cfg.avy.melt_mm_per_c_day if melt is None else melt
    first = tuple(map(int, cfg.hindcast.winter_start.split("-")))
    out, there = np.zeros(len(series.values["snow_mm"])), 0.0
    for k, (day, snow, t) in enumerate(zip(series.days(), series.values["snow_mm"], series.values["t_mean_c"])):
        if (day.month, day.day) == first:
            there = 0.0
        if np.isfinite(snow):
            there = max(there + snow - melt * max(t, 0.0), 0.0)
        out[k] = there
    return out


def looks(observations, cells, height_m, settings, cfg):
    """(day, share of snow) of the shaded slopes in the model band nearest a height, over all an
    area's peaks, for each scene that saw enough of them, by each way of telling snow."""
    band = int(np.abs(BANDS_M - height_m).argmin())

    def total(counts):
        return int(counts[:, band][:, SHADED].sum())

    there, out = total(cells), {test: [] for test in TESTS}
    for o in observations:
        valid = total(o.valid)
        if not there or valid < settings.min_valid_frac * there:
            continue
        for test, snow in (("classification", o.snow), ("index", o.index)):
            if snow is not None:
                out[test].append((o.when.date(), total(snow) / valid))
    return out


def check(bands, melt, settings, cfg):
    """How often the store agrees with the scenes. bands holds (series, looks) pairs. kept is the
    share of snow-covered looks where the store has snow, found that of bare ones where it has none."""
    out = {}
    for test in TESTS:
        snowy, bare = [], []
        for series, seen in bands:
            known, there = np.isfinite(series.values["snow_mm"]), on_ground(series, cfg, melt) >= cfg.avy.bare_mm
            # the scenes go on for months after the weather ends
            has = {day: on for day, on, k in zip(series.days(), there, known) if k}
            for day, share in seen[test]:
                if day not in has:
                    continue
                if share >= settings.snow_frac:
                    snowy.append(has[day])
                elif share == 0:
                    bare.append(not has[day])
        out[test] = {"snow": len(snowy), "kept": float(np.mean(snowy)) if snowy else None,
                     "bare": len(bare), "found": float(np.mean(bare)) if bare else None}  # fmt: skip
    return out


def fastest(checks, keep):
    """The largest melt whose store keeps the snow on at least that share of the looks, both ways."""
    good = [melt for melt, c in checks.items() if min(c[test]["kept"] for test in TESTS) >= keep]
    if not good:
        raise ValueError(f"no melt of {', '.join(map(str, checks))} keeps {keep:.0%} of the snow the scenes saw")
    return max(good)
