"""How close the levels a method shows come to the ones forecasters published."""

import numpy as np

LEVELS = (1, 2, 3, 4, 5)
CONSIDERABLE = 3


def middle_level(shares, classes):
    """The lowest level with at least half the chance at or below it."""
    reached = np.cumsum(shares, axis=1) >= 0.5 - 1e-9
    return np.asarray(classes)[reached.argmax(axis=1)]


def kappa(shown, given):
    """Agreement beyond chance, a miss counting by the square of how many levels off it is. 1 is
    perfect, 0 is what the same levels in a random order would score. None if both never vary."""
    shown, given = np.asarray(shown, float), np.asarray(given, float)
    by_chance = shown.var() + given.var() + (shown.mean() - given.mean()) ** 2
    if by_chance == 0:
        return None
    return float(1 - ((shown - given) ** 2).mean() / by_chance)


def _share(part, whole):
    return float(part.sum() / whole.sum()) if whole.any() else None


def summary(shown, given):
    shown, given = np.asarray(shown), np.asarray(given)
    high, called = given >= CONSIDERABLE, shown >= CONSIDERABLE
    return {
        "rows": len(given),
        "exact": float((shown == given).mean()),
        "within_one": float((abs(shown - given) <= 1).mean()),
        "kappa": kappa(shown, given),
        "caught": _share(high & called, high),
        "false_calls": _share(called & ~high, called),
        "table": {g: {s: int(((given == g) & (shown == s)).sum()) for s in LEVELS} for g in LEVELS},
    }
