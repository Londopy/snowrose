"""Learn the forecasters' levels from weather, and try the result on winters and ranges left out.

The only module that needs scikit-learn (the train extra). What it makes runs without it."""

from dataclasses import dataclass, field
from datetime import date, timedelta

import numpy as np
import sklearn
from sklearn.ensemble import RandomForestClassifier

from . import features, stormrule
from .daytable import series, winter_of
from .forest import Forest
from .score import LEVELS, kappa, middle_level

LIBRARY = f"scikit-learn {sklearn.__version__}"
# what weather can speak to; the rest (persistent and deep slabs, cornices, glide) it cannot
GROUPS = {
    "storm": ("storm_slab", "dry_loose"),
    "wind": ("wind_slab",),
    "wet": ("wet_slab", "wet_loose"),
}
SEEN = {p for group in GROUPS.values() for p in group}


@dataclass(frozen=True)
class Examples:
    """Rated zone-days with their weather, one row each."""

    zone: np.ndarray
    day: np.ndarray
    winter: np.ndarray
    band: np.ndarray
    x: np.ndarray
    level: np.ndarray
    storm: np.ndarray  # the storm rule's flag
    yesterday: np.ndarray  # the rating of the day before, 0 for none
    problems: dict  # group to whether the forecasters named one of it
    unseen: np.ndarray  # whether they named a problem that weather alone does not show
    moved: dict = field(default_factory=dict)  # x again with the bands at other heights
    too_early: int = 0  # ratings with too few whole days of weather behind them
    names: tuple = features.NAMES  # the columns of x


def _lookup(tables, cfg, names):
    out = {}
    for zone, text in tables.items():
        keys, x = features.build(text, cfg, names)
        out.update({(zone, *key): line for key, line in zip(keys, x)})
    return out


def _flags(tables, cfg):
    return {
        (zone, day, band): on
        for zone, text in tables.items()
        for band, s in series(text).items()
        for day, on in zip(s.days(), stormrule.flags(s, cfg))
    }


def examples(rated, tables, cfg, moved=None, names=features.NAMES):
    """rated is what join.join gives: a zone, date, band, level and problems per row. moved
    holds the same tables with the bands at other heights, by name."""
    weather, flags = _lookup(tables, cfg, names), _flags(tables, cfg)
    others = {name: _lookup(t, cfg, names) for name, t in (moved or {}).items()}
    rows = {(r["zone"], date.fromisoformat(r["date"]), r["band"]): r for r in rated}
    keys = sorted(k for k in rows if k in weather)
    for name, t in others.items():
        for zone, day, band in (k for k in keys if k not in t):
            raise ValueError(f"the {name} tables have no weather for {zone} on {day}, {band} treeline")
    levels = {k: int(r["level"]) for k, r in rows.items()}
    named = [set(filter(None, rows[k]["problems"].split(";"))) for k in keys]
    return Examples(
        zone=np.array([z for z, _, _ in keys]),
        day=np.array([d for _, d, _ in keys]),
        winter=np.array([winter_of(d, cfg) for _, d, _ in keys]),
        band=np.array([b for _, _, b in keys]),
        x=np.array([weather[k] for k in keys]),
        level=np.array([levels[k] for k in keys]),
        storm=np.array([flags[k] for k in keys]),
        yesterday=np.array([levels.get((z, d - timedelta(days=1), b), 0) for z, d, b in keys]),
        problems={g: np.array([bool(n & set(group)) for n in named]) for g, group in GROUPS.items()},
        unseen=np.array([bool(n - SEEN) for n in named]),
        moved={name: np.array([t[k] for k in keys]) for name, t in others.items()},
        too_early=len(rows) - len(keys),
        names=tuple(names),
    )


def fit(x, y, cfg, names=features.NAMES):
    a = cfg.avy
    grown = RandomForestClassifier(
        n_estimators=a.trees, min_samples_leaf=a.min_leaf_rows, max_leaf_nodes=a.max_leaves, random_state=a.seed, n_jobs=4
    ).fit(x, y)
    trees = []
    for t in (e.tree_ for e in grown.estimators_):
        held = t.value[:, 0, :]
        trees.append((t.children_left, t.children_right, t.feature, t.threshold, held / held.sum(axis=1, keepdims=True)))
    return Forest.of(trees, grown.classes_, names)


def new_winter_folds(ex):
    """(learn from, try on) for each winter: the others, and it."""
    return [(ex.winter != w, ex.winter == w) for w in np.unique(ex.winter)]


def new_range_folds(ex):
    """(learn from, try on) for each zone and winter: other zones in other winters, and it.
    Leaving out the zone alone would show the model the same storm next door."""
    zones = np.unique(ex.zone)
    if len(zones) < 2:
        raise ValueError(f"only {', '.join(zones)} has ratings, so there is no other range to learn from")
    folds = []
    for z in zones:
        for w in np.unique(ex.winter[ex.zone == z]):
            learn = (ex.zone != z) & (ex.winter != w)
            if not learn.any():
                raise ValueError(f"no zone but {z} has ratings outside winter {w}")
            folds.append((learn, (ex.zone == z) & (ex.winter == w)))
    return folds


def _commonest(level):
    return int(np.bincount(level).argmax())


def storm_levels(flagged, level):
    """The levels for a quiet day and a flagged one that agree best with the published ones."""
    common = _commonest(level)
    if flagged.all() or not flagged.any():
        return common, common
    pairs = [(quiet, on) for quiet in LEVELS for on in LEVELS if on >= quiet]
    scores = [kappa(np.where(flagged, on, quiet), level) or 0.0 for quiet, on in pairs]
    best = int(np.argmax(scores))
    # a pair of equal levels scores 0 but for rounding
    return pairs[best] if scores[best] > 1e-9 else (common, common)


def storm_pairs(ex, trusted=None):
    """The storm rule's levels for a quiet day and a flagged one in each band, from every rating.
    With a trusted band its pair stands for all of them."""
    if trusted and trusted not in ex.band:
        raise ValueError(f"no ratings for the {trusted} treeline band to take the storm rule's levels from")
    pairs = {}
    for band in np.unique(ex.band):
        use = ex.band == (trusted or band)
        pairs[str(band)] = storm_levels(ex.storm[use], ex.level[use])
    return pairs


def _storm_shown(ex, learn, test):
    """The storm rule's level for the rows to try, with a pair of levels for each band."""
    shown = np.zeros(test.sum(), int)
    for band in np.unique(ex.band[test]):
        same = learn & (ex.band == band)
        quiet, on = storm_levels(ex.storm[same], ex.level[same]) if same.any() else storm_levels(ex.storm[learn], ex.level[learn])
        here = ex.band[test] == band
        shown[here] = np.where(ex.storm[test][here], on, quiet)
    return shown


def predict(ex, folds, cfg):
    """The level each method shows for every row, from a fold that never saw it."""
    out = {name: np.zeros(len(ex.level), int) for name in ("model", "commonest", "storm", *ex.moved)}
    for learn, test in folds:
        forest = fit(ex.x[learn], ex.level[learn], cfg, ex.names)
        for name, x in {"model": ex.x, **ex.moved}.items():
            out[name][test] = middle_level(forest.shares(x[test]), forest.classes)
        out["commonest"][test] = _commonest(ex.level[learn])
        out["storm"][test] = _storm_shown(ex, learn, test)
    return out


def predict_problems(ex, folds, cfg):
    """Whether the model calls each group of problems, for every row, from a fold that never saw it."""
    out = {g: np.zeros(len(ex.level), bool) for g in GROUPS}
    for learn, test in folds:
        for g, named in ex.problems.items():
            if named[learn].any():
                forest = fit(ex.x[learn], named[learn].astype(int), cfg, ex.names)
                out[g][test] = forest.shares(ex.x[test])[:, forest.classes.tolist().index(1)] >= 0.5
    return out
