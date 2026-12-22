import dataclasses
from datetime import date, timedelta

import numpy as np
import pytest
from sklearn.ensemble import RandomForestClassifier

from socal_snow import config
from socal_snow.avy import features, train
from socal_snow.avy.score import kappa
from tests.avytables import table

CFG = config.load_config()
QUICK = dataclasses.replace(CFG, avy=dataclasses.replace(CFG.avy, trees=40, min_leaf_rows=5))
ZONES = ("north", "middle", "south")
WINTERS = (2016, 2017, 2018, 2019)
DAYS = 70


def weather(seed):
    """Four winters of one zone: storms every week or so, the rest dry."""
    rng = np.random.default_rng(seed)
    text = ""
    for w in WINTERS:
        days = []
        for _ in range(DAYS):
            storm = rng.random() < 0.2
            days.append({"snow_mm": round(float(rng.gamma(3, 10)), 2) if storm else 0.0,
                         "t_mean_c": round(float(rng.normal(-4, 3)), 2), "wind_mean_ms": round(float(rng.uniform(2, 25)), 2)})
        part = table(f"{w}-11-01", days)
        text += part if not text else part.split("\n", 1)[1]
    return text


TABLES = {z: weather(k) for k, z in enumerate(ZONES)}


def ratings(rule):
    """One rating per usable zone-day: rule gets the day's features by name and gives (level, problems)."""
    out = []
    for zone, text in TABLES.items():
        keys, x = features.build(text, QUICK)
        for (day, band), line in zip(keys, x.tolist()):
            level, problems = rule(dict(zip(features.NAMES, line)))
            out.append({"zone": zone, "date": day.isoformat(), "band": band, "level": str(level), "problems": problems})
    return out


def by_snow(f):
    level = 1 + (f["snow_3d"] > 5) + (f["snow_3d"] > 30) + (f["snow_1d"] > 40)
    return level, ";".join(["storm_slab"] * (f["snow_3d"] > 30) + ["wind_slab"] * (f["wind_mean"] > 20) + ["cornice"] * (level > 3))


EXAMPLES = train.examples(ratings(by_snow), TABLES, QUICK)


def test_examples_line_features_up_with_the_rating_of_the_same_zone_day_and_band():
    ex = EXAMPLES
    assert len(ex.level) == len(ZONES) * len(WINTERS) * (DAYS - 3)
    k = next(k for k in range(len(ex.level)) if ex.zone[k] == "south" and ex.day[k] == date(2018, 12, 1))
    keys, x = features.build(TABLES["south"], QUICK)
    np.testing.assert_array_equal(ex.x[k], x[keys.index((date(2018, 12, 1), "below"))])
    assert ex.winter[k] == 2018


def test_a_rating_too_early_in_the_winter_for_features_is_counted_not_used():
    early = {"zone": "north", "date": "2016-11-02", "band": "below", "level": "2", "problems": ""}
    ex = train.examples([*ratings(by_snow), early], TABLES, QUICK)
    assert len(ex.level) == len(EXAMPLES.level) and ex.too_early == 1


def test_a_winter_runs_over_new_year():
    assert [train.winter_of(d, CFG) for d in (date(2018, 11, 1), date(2019, 1, 5), date(2019, 4, 30))] == [2018] * 3
    assert train.winter_of(date(2018, 10, 31), CFG) == 2017


def test_yesterdays_rating_is_the_same_zone_and_band_the_day_before():
    ex = EXAMPLES
    for k in (0, 1, 70, 400):
        before = [j for j in range(len(ex.level)) if (ex.zone[j], ex.band[j]) == (ex.zone[k], ex.band[k])
                  and ex.day[j] == ex.day[k] - timedelta(days=1)]
        assert ex.yesterday[k] == (ex.level[before[0]] if before else 0)


def test_new_winter_folds_share_no_winter_and_cover_every_row_once():
    folds = train.new_winter_folds(EXAMPLES)
    assert len(folds) == len(WINTERS)
    for learn, test in folds:
        assert not set(EXAMPLES.winter[learn]) & set(EXAMPLES.winter[test])
    assert (sum(test.astype(int) for _, test in folds) == 1).all()


def test_new_range_folds_share_neither_the_zone_nor_the_winter():
    folds = train.new_range_folds(EXAMPLES)
    assert len(folds) == len(WINTERS) * len(ZONES)
    for learn, test in folds:
        assert learn.any()
        assert not set(EXAMPLES.winter[learn]) & set(EXAMPLES.winter[test])
        assert not set(EXAMPLES.zone[learn]) & set(EXAMPLES.zone[test])
    assert (sum(test.astype(int) for _, test in folds) == 1).all()


def test_the_exported_forest_gives_scikit_learns_own_numbers():
    ex = EXAMPLES
    ours = train.fit(ex.x, ex.level, QUICK)
    theirs = RandomForestClassifier(n_estimators=40, min_samples_leaf=5, max_leaf_nodes=QUICK.avy.max_leaves,
                                    random_state=QUICK.avy.seed).fit(ex.x, ex.level)
    np.testing.assert_allclose(ours.shares(ex.x), theirs.predict_proba(ex.x), atol=1e-9)
    assert ours.classes.tolist() == theirs.classes_.tolist() and ours.names == features.NAMES


def test_a_rule_hidden_in_the_weather_is_found_in_winters_and_ranges_never_seen():
    for folds in (train.new_winter_folds(EXAMPLES), train.new_range_folds(EXAMPLES)):
        got = train.predict(EXAMPLES, folds, QUICK)
        assert kappa(got["model"], EXAMPLES.level) > 0.9
        assert (got["commonest"] == 1).all()
        assert kappa(got["model"], EXAMPLES.level) > kappa(got["storm"], EXAMPLES.level) > 0.2


def test_ratings_with_nothing_to_do_with_the_weather_score_nothing():
    rng = np.random.default_rng(5)
    shuffled = dataclasses.replace(EXAMPLES, level=rng.permutation(EXAMPLES.level))
    for folds in (train.new_winter_folds(shuffled), train.new_range_folds(shuffled)):
        assert abs(kappa(train.predict(shuffled, folds, QUICK)["model"], shuffled.level)) < 0.1


def test_the_storm_rule_gets_its_best_pair_of_levels():
    flagged = np.array([True] * 4 + [False] * 6)
    level = np.array([4, 4, 3, 4, 2, 2, 1, 2, 2, 2])
    assert train.storm_levels(flagged, level) == (2, 4)


def test_a_storm_rule_that_never_fires_says_the_commonest_level():
    assert train.storm_levels(np.zeros(5, bool), np.array([2, 2, 1, 2, 3])) == (2, 2)


def test_problems_are_learned_by_group_and_the_unseen_ones_only_counted():
    ex = EXAMPLES
    assert set(ex.problems) == {"storm", "wind", "wet"}
    assert ex.problems["wind"].sum() > 0 and not ex.problems["wet"].any()
    assert ex.unseen.sum() == (ex.level > 3).sum()
    got = train.predict_problems(ex, train.new_range_folds(ex), QUICK)
    assert (got["wind"] == ex.problems["wind"]).mean() > 0.95
    assert not got["wet"].any()


def test_moved_bands_are_scored_with_the_weather_at_the_moved_height():
    # the moved table has no snow at all, so a model that learned snow has to fall back to 1
    dry = {z: "\n".join([t.split("\n")[0], *(",".join([*(c := ln.split(","))[:5], "0.0", *c[6:]]) for ln in t.split("\n")[1:] if ln)]) + "\n"
           for z, t in TABLES.items()}
    ex = train.examples(ratings(by_snow), TABLES, QUICK, moved={"up": dry})
    got = train.predict(ex, train.new_range_folds(ex), QUICK)
    assert (got["up"] == 1).mean() > 0.99 and (got["model"] > 1).any()


def test_one_zone_has_no_new_range_to_try():
    one = train.examples([r for r in ratings(by_snow) if r["zone"] == "north"], TABLES, QUICK)
    with pytest.raises(ValueError, match="north"):
        train.new_range_folds(one)


def hand_made(level, storm, winter):
    n = len(level)
    return dataclasses.replace(
        EXAMPLES,
        zone=np.array(["z"] * n), day=np.array([None] * n, dtype=object), winter=np.array(winter), band=np.array(["below"] * n),
        x=np.random.default_rng(0).normal(size=(n, EXAMPLES.x.shape[1])), level=np.array(level), storm=np.array(storm),
        yesterday=np.zeros(n, int), problems={k: np.zeros(n, bool) for k in EXAMPLES.problems}, unseen=np.zeros(n, bool), moved={},
    )


def test_the_commonest_level_is_the_commonest_of_what_was_learned_from():
    # winter 1 is mostly level 1, winter 2 mostly level 4: tried on winter 2, the answer is 1 whatever winter 2 holds
    level = [1] * 30 + [4] * 40 + [1] * 5
    ex = hand_made(level, [False] * 75, [1] * 30 + [2] * 40 + [1] * 5)
    folds = train.new_winter_folds(ex)
    got = train.predict(ex, folds, QUICK)["commonest"]
    assert (got[ex.winter == 2] == 1).all()
    assert (got[ex.winter == 1] == 4).all()


def test_the_storm_rules_levels_are_picked_on_what_was_learned_from_only():
    # learning part (winter 1): flagged days 4, quiet days 1. Test part (winter 2): flagged days 2, quiet days 2.
    flag = [True] * 20 + [False] * 20 + [True] * 20 + [False] * 20
    level = [4] * 20 + [1] * 20 + [2] * 20 + [2] * 20
    winter = [1] * 40 + [2] * 40
    ex = hand_made(level, flag, winter)
    got = train.predict(ex, train.new_winter_folds(ex), QUICK)["storm"]
    # tried on winter 2 the rule says 4 when flagged and 1 when quiet, the pair it took from winter 1
    assert got[ex.winter == 2].tolist() == [4] * 20 + [1] * 20
    # and tried on winter 1 it uses winter 2's pair: flat, so the commonest level of winter 2
    assert (got[ex.winter == 1] == 2).all()


def test_the_storm_rule_gets_a_pair_for_each_band():
    flag = [True, False] * 20
    ex = hand_made([4, 2] * 10 + [2, 1] * 10 + [4, 2] * 10 + [2, 1] * 10, flag * 2, [1] * 40 + [2] * 40)
    ex = dataclasses.replace(ex, band=np.array((["above"] * 20 + ["below"] * 20) * 2))
    assert (train.predict(ex, train.new_winter_folds(ex), QUICK)["storm"] == ex.level).all()


def test_a_band_with_nothing_to_learn_from_gets_the_pair_of_all_bands():
    ex = hand_made([3, 1] * 20 + [4, 4] * 20, [True, False] * 40, [1] * 40 + [2] * 40)
    ex = dataclasses.replace(ex, band=np.array(["below"] * 40 + ["near"] * 40))
    assert train.predict(ex, train.new_winter_folds(ex), QUICK)["storm"][40:].tolist() == [3, 1] * 20


def test_a_flat_pair_that_scores_only_by_rounding_is_the_commonest_level():
    rng = np.random.default_rng(0)
    for _ in range(300):
        flagged, level = rng.random(37) < 0.3, rng.integers(1, 6, 37)
        quiet, on = train.storm_levels(flagged, level)
        assert quiet < on or quiet == np.bincount(level).argmax()


def test_moved_tables_that_lack_a_rated_day_say_which():
    short = {z: t for z, t in TABLES.items() if z != "south"}
    with pytest.raises(ValueError, match="higher.*south"):
        train.examples(ratings(by_snow), TABLES, QUICK, moved={"higher": short})


def index(ex, r):
    return next(k for k in range(len(ex.level)) if (ex.zone[k], ex.day[k].isoformat(), ex.band[k]) == (r["zone"], r["date"], r["band"]))


def test_dry_loose_goes_with_new_snow_and_wet_loose_with_wet_and_glide_is_unseen():
    rated = ratings(by_snow)
    for r, named in zip(rated[:4], ("dry_loose", "wet_loose", "wet_slab", "glide")):
        r["problems"] = named
    ex = train.examples(rated, TABLES, QUICK)
    at = [index(ex, r) for r in rated[:4]]
    assert [bool(ex.problems["storm"][k]) for k in at] == [True, False, False, False]
    assert [bool(ex.problems["wet"][k]) for k in at] == [False, True, True, False]
    assert [bool(ex.unseen[k]) for k in at] == [False, False, False, True]


def test_the_storm_rule_never_shows_less_on_a_flagged_day():
    quiet, on = train.storm_levels(np.array([True] * 5 + [False] * 5), np.array([1] * 5 + [4] * 5))
    assert on >= quiet


class Half:
    classes = np.array([0, 1])

    def shares(self, x):
        return np.full((len(x), 2), 0.5)


def test_a_problem_is_called_when_half_of_the_forest_says_so(monkeypatch):
    monkeypatch.setattr(train, "fit", lambda x, y, cfg, names: Half())
    got = train.predict_problems(EXAMPLES, train.new_range_folds(EXAMPLES), QUICK)
    assert got["wind"].all() and got["storm"].all() and not got["wet"].any()


def test_a_trusted_bands_storm_levels_stand_for_every_band():
    ex = dataclasses.replace(EXAMPLES, band=np.resize(["below", "above"], len(EXAMPLES.level)))
    storm = np.resize([True, True, False, False], len(EXAMPLES.level))
    level = np.where(ex.band == "above", np.where(storm, 3, 2), np.where(storm, 4, 1))
    ex = dataclasses.replace(ex, storm=storm, level=level)
    assert train.storm_pairs(ex) == {"above": (2, 3), "below": (1, 4)}
    assert train.storm_pairs(ex, "above") == {"above": (2, 3), "below": (2, 3)}
    with pytest.raises(ValueError, match="near"):
        train.storm_pairs(ex, "near")
