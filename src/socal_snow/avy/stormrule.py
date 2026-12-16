"""The storm rule on a zone's daily table: what any model of ours has to beat."""

import numpy as np


def flags(series, cfg):
    """True on each day the rule flags: enough snow water within a few days, then that day and
    some after it. The numbers are the hindcast's own."""
    h = cfg.hindcast
    snow = series.values["snow_mm"]
    fell = np.nan_to_num(snow)
    recent = sum(np.concatenate([np.zeros(k), fell[: len(fell) - k]]) for k in range(h.baseline_window_days))
    storm = recent >= h.baseline_storm_mm
    flagged = np.zeros_like(storm)
    for k in range(h.baseline_flag_days + 1):
        flagged[k:] |= storm[: len(storm) - k]
    return flagged & np.isfinite(snow)
