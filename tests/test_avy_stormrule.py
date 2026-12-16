from datetime import date

import numpy as np

from socal_snow import config
from socal_snow.avy import daytable, stormrule
from tests.avytables import snow, table

CFG = config.load_config()


def flagged(days, start="2019-01-01"):
    s = daytable.series(table(start, days))["below"]
    return [k for k, on in enumerate(stormrule.flags(s, CFG)) if on]


def test_series_puts_days_on_an_unbroken_run_and_blanks_short_ones():
    text = table("2019-01-01", [{"snow_mm": 1.0}, None, {"snow_mm": 3.0, "hours": 23}, {"snow_mm": 4.0}], bands=("below", "near"))
    got = daytable.series(text)
    assert list(got) == ["below", "near"]
    s = got["near"]
    assert s.start == date(2019, 1, 1)
    np.testing.assert_array_equal(s.values["snow_mm"], [1.0, np.nan, np.nan, 4.0])


def test_thirty_mm_in_two_days_flags_that_day_and_two_more():
    assert flagged(snow(0, 14, 16, 0, 0, 0, 0)) == [2, 3, 4]


def test_the_same_snow_spread_over_three_days_does_not():
    assert flagged(snow(0, 14, 2, 14, 0, 0)) == []


def test_one_big_day_counts_the_day_after_it_too():
    # the two-day total is still over the line a day later, so the flags run a day longer
    assert flagged(snow(0, 30, 0, 0, 0, 0)) == [1, 2, 3, 4]


def test_just_under_the_line_is_no_storm():
    assert flagged(snow(0, 14, 15.9, 0)) == []


def test_a_flag_is_not_put_on_a_day_with_no_weather_or_carried_past_it_for_longer():
    days = snow(0, 15, 15, 0, 0, 0)
    days[3] = None
    assert flagged(days) == [2, 4]


def test_a_day_with_no_weather_inside_the_storm_window_counts_as_no_snow():
    days = snow(0, 0, 30, 0, 0, 0)
    days[1] = None
    assert flagged(days) == [2, 3, 4, 5]
