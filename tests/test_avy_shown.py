import dataclasses
from datetime import date

import numpy as np
import pytest

from socal_snow import config
from socal_snow.avy import shown
from tests.avytables import table

CFG = config.load_config()
COLD = {"snow_mm": 8.0}  # enough on the ground by the time a day can be read
PAIRS = {"below": (2, 3), "near": (1, 4), "above": (2, 3)}


def tables(days, others=None, bands=("below",), members=20, start="2019-01-01"):
    """The first member's table, and the others' where they differ."""
    first = table(start, days, bands)
    return [first] + [table(start, others or days, bands)] * (members - 1)


class Fixed:
    """A model that reads the level straight off the day's snow."""

    names = ("snow_1d",)
    classes = np.array([1, 2, 3, 4])

    def shares(self, x):
        return (np.clip(x[:, :1] // 10, 1, 4) == self.classes).astype(float)


def by_day(ts, judge=None, cfg=CFG):
    got = shown.area(ts, judge or shown.storm(PAIRS), cfg)
    return {(c.day.day, c.band): c for c in got}


def test_the_storm_rule_shows_each_bands_own_pair_of_levels():
    days = [COLD] * 5 + [{"snow_mm": 40.0}] + [{}] * 4
    got = by_day(tables(days, bands=("below", "near")))
    assert [got[d, "below"].level for d in range(4, 11)] == [2, 2, 3, 3, 3, 3, 2]
    # a 1 on the near band is held at 2 by the week's snow on a windy day only, so here it stays
    assert [got[d, "near"].level for d in (10,)] == [1]
    assert got[6, "near"].level == 4


def test_the_first_three_days_have_no_level_to_show():
    assert min(d for d, _ in by_day(tables([COLD] * 6))) == 4


def test_doubt_raises_the_level_and_much_doubt_gives_none():
    days = [COLD] * 5
    calm, some = days + [{"snow_mm": 20.0}], days + [{"snow_mm": 30.0}]
    model = shown.model(Fixed())
    five = tables(calm)[:15] + tables(some)[:5]
    c = by_day(five, model)[6, "below"]
    assert (c.level, c.low, c.high, c.why) == (3, 2, 3, None)
    c = by_day(tables(calm)[:16] + tables(some)[:4], model)[6, "below"]
    assert (c.level, c.low, c.high) == (2, 2, 2)
    wild = tables(calm)[:14] + tables(days + [{"snow_mm": 40.0}])[:6]
    c = by_day(wild, model)[6, "below"]
    assert (c.level, c.low, c.high, c.why) == (0, 2, 4, "spread")


def test_bare_ground_has_no_level_whatever_the_rule_says():
    got = by_day(tables([{}] * 5 + [{"snow_mm": 40.0}]), shown.model(Fixed()))
    assert (got[5, "below"].level, got[5, "below"].why) == (0, "bare")
    assert got[6, "below"].level == 4


def one(*last, cfg=CFG):
    """The level on the last day when every member's model says 1, on ground that has snow."""
    days = [{"snow_mm": 12.0}] + [{}] * 9 + list(last)
    return by_day(tables(days), shown.model(Fixed()), cfg)[len(days), "below"].level


def test_the_weather_that_forbids_a_1():
    assert one({}) == 1
    # 15 mm in two days, but not 14
    assert one({"snow_mm": 9.0}, {"snow_mm": 6.0}) == 2
    assert one({"snow_mm": 9.0}, {"snow_mm": 5.0}) == 1
    assert one({"rain_mm": 0.2}) == 2 and one({"rain_mm": 0.05}) == 1
    # wind needs snow of the last week to move
    assert one({"wind_max_ms": 16.0}) == 1
    assert one({"snow_mm": 9.9}, {}, {"wind_max_ms": 16.0}) == 2
    assert one({"snow_mm": 9.9}, {}, {"wind_max_ms": 14.0}) == 1


def test_the_first_day_above_freezing_after_a_storm_is_not_a_1():
    storm = [{"snow_mm": 9.0}, {"snow_mm": 9.0}, {}, {}, {}]
    assert one(*storm) == 1
    warm = {"t_max_c": 2.0, "thaw_h": 3}
    assert one(*storm, warm) == 2
    assert one(*storm, warm, warm) == 1
    assert one({"snow_mm": 5.0}, {}, {}, warm) == 1


def test_the_floors_never_lower_or_fill_a_level():
    days = [COLD] * 5 + [{"snow_mm": 30.0, "rain_mm": 5.0}]
    assert by_day(tables(days), shown.model(Fixed()))[6, "below"].level == 3


def test_every_member_has_to_cover_the_same_days():
    ts = tables([COLD] * 6)
    ts[3] = table("2019-01-01", [COLD] * 5)
    with pytest.raises(ValueError, match="member 3"):
        shown.area(ts, shown.model(Fixed()), CFG)


def test_a_day_without_weather_is_left_out():
    got = by_day(tables([COLD] * 6 + [None] + [COLD] * 6))
    assert 7 not in {d for d, _ in got} and got[4, "below"].day == date(2019, 1, 4)


def test_a_band_with_no_pair_is_named():
    with pytest.raises(ValueError, match="above"):
        shown.area(tables([COLD] * 6, bands=("above",)), shown.storm({"below": (2, 3)}), CFG)


def test_the_members_wanted_are_the_ones_in_the_settings():
    cfg = dataclasses.replace(CFG, ensemble=dataclasses.replace(CFG.ensemble, members=5))
    assert shown.area(tables([COLD] * 6, members=5), shown.model(Fixed()), cfg)
    with pytest.raises(ValueError, match="5"):
        shown.area(tables([COLD] * 6), shown.model(Fixed()), cfg)
