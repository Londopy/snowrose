import dataclasses
from datetime import date, datetime, timezone

import numpy as np
import pytest

from socal_snow import config
from socal_snow.avy import snowstore
from socal_snow.avy.daytable import series
from socal_snow.hindcast.snowcover import Observation, load_settings
from tests.avytables import table

CFG = config.load_config()
CFG = dataclasses.replace(CFG, avy=dataclasses.replace(CFG.avy, melt_mm_per_c_day=2.0, bare_mm=10.0))


def ground(start, days):
    return snowstore.on_ground(series(table(start, days))["below"], CFG)


def test_snow_piles_up_and_warm_days_take_it_away():
    got = ground("2019-01-10", [{"snow_mm": 30.0}, {"snow_mm": 5.0}, {"t_mean_c": 4.0}, {"t_mean_c": -4.0}, {"t_mean_c": 20.0}, {}])
    assert got.tolist() == [30, 35, 27, 27, 0, 0]


def test_a_warm_days_own_snow_melts_too_and_never_below_nothing():
    assert ground("2019-01-10", [{"snow_mm": 6.0, "t_mean_c": 2.0}, {"t_mean_c": 9.0}, {"snow_mm": 3.0}]).tolist() == [2, 0, 3]


def test_each_winter_starts_bare():
    assert ground("2018-10-30", [{"snow_mm": 30.0}, {}, {}, {"snow_mm": 4.0}]).tolist() == [30, 30, 0, 4]


def test_a_day_without_weather_keeps_what_was_there():
    assert ground("2019-01-10", [{"snow_mm": 30.0}, None, {"t_mean_c": 5.0}]).tolist() == [30, 30, 20]


def look(day, snow, valid=10, index=None, cells=(1, 2, 3)):
    """A scene over two peaks whose band 1 has its shaded aspects at cells."""
    v, s, i = np.zeros((3, 2, 5, 8), int)
    v[:, 1, 0], s[:, 1, 0], i[:, 1, 0] = valid, snow, snow if index is None else index
    # sunny slopes that say the opposite, and another band
    v[:, 1, 4], v[:, 3, 0], s[:, 3, 0] = 50, 50, 50
    return Observation("x", datetime(*day, 18, tzinfo=timezone.utc), "t", v, s, i)


CELLS = np.zeros((2, 5, 8), int)
CELLS[:, 1, 0], CELLS[:, 1, 4], CELLS[:, 3, 0] = 10, 50, 50


def test_a_look_judges_the_shaded_slopes_of_the_nearest_band():
    seen = [look((2019, 1, 12), 10), look((2019, 1, 13), 0), look((2019, 1, 14), 5, index=4), look((2019, 1, 15), 10, valid=4)]
    got = snowstore.looks(seen, CELLS, 2400.0, load_settings(), CFG)
    assert got["classification"] == [(date(2019, 1, 12), 1.0), (date(2019, 1, 13), 0.0), (date(2019, 1, 14), 0.5)]
    assert [share for _, share in got["index"]] == [1.0, 0.0, 0.4]


def test_a_scene_with_no_index_is_judged_by_its_classification_alone():
    o = dataclasses.replace(look((2019, 1, 12), 10), index=None)
    got = snowstore.looks([o], CELLS, 2400.0, load_settings(), CFG)
    assert len(got["classification"]) == 1 and got["index"] == []


def test_check_counts_snow_kept_and_bare_found():
    s = series(table("2019-01-10", [{"snow_mm": 30.0}, {"t_mean_c": 5.0}, {"t_mean_c": 8.0}, {}]))["below"]
    seen = [(date(2019, 1, 10), 1.0), (date(2019, 1, 11), 0.6), (date(2019, 1, 12), 0.5), (date(2019, 1, 13), 0.0), (date(2019, 1, 12), 0.2)]
    got = snowstore.check([(s, {"classification": seen, "index": []})], 2.0, load_settings(), CFG)
    # 30, 20, then 4 mm, which is under the 10 that counts as snow
    assert got["classification"] == {"snow": 3, "kept": pytest.approx(2 / 3), "bare": 1, "found": 1.0}
    assert got["index"] == {"snow": 0, "kept": None, "bare": 0, "found": None}


def test_a_look_on_a_day_without_weather_is_not_counted():
    s = series(table("2019-04-28", [{"snow_mm": 30.0}, None, None, {}]))["below"]
    seen = [(date(2019, 4, 28), 1.0), (date(2019, 4, 29), 0.0), (date(2019, 4, 30), 1.0)]
    got = snowstore.check([(s, {"classification": seen, "index": []})], 2.0, load_settings(), CFG)
    assert (got["classification"]["snow"], got["classification"]["bare"]) == (1, 0)


def test_the_melt_setting_is_the_fastest_that_keeps_the_snow():
    checks = {m: {"classification": {"kept": k}, "index": {"kept": i}} for m, k, i in
              ((0.9, 0.99, 0.99), (1.0, 0.97, 0.98), (1.1, 0.951, 0.96), (1.2, 0.949, 0.97), (1.3, 0.9, 0.96))}
    assert snowstore.fastest(checks, 0.95) == 1.1
    with pytest.raises(ValueError, match="0.9"):
        snowstore.fastest({0.9: {"classification": {"kept": 0.5}, "index": {"kept": 1.0}}}, 0.95)
