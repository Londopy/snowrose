from datetime import date

import pytest

from socal_snow import config
from socal_snow.avy import features
from tests.avytables import snow, table

CFG = config.load_config()


def rows(text):
    keys, x = features.build(text, CFG)
    assert x.shape == (len(keys), len(features.NAMES))
    return {key: dict(zip(features.NAMES, line)) for key, line in zip(keys, x.tolist())}


def test_running_totals_include_the_day_itself():
    got = rows(table("2018-11-01", snow(1, 2, 4, 8, 16, 32, 64, 128, 256)))
    last = got[date(2018, 11, 9), "below"]
    assert (last["snow_1d"], last["snow_2d"], last["snow_3d"]) == (256, 384, 448)
    assert last["snow_7d"] == 4 + 8 + 16 + 32 + 64 + 128 + 256
    assert last["season_snow"] == 511


def test_a_row_needs_three_whole_days_before_it():
    days = snow(*[1] * 12)
    days[5] = {"snow_mm": 1.0, "hours": 20}
    got = rows(table("2018-11-01", days))
    # the 4th has the 1st to the 3rd behind it; the short 6th spoils itself and the three after
    assert [d.day for d, _ in got] == [4, 5, 10, 11, 12]


def test_long_totals_take_what_there_is_since_the_winter_began():
    got = rows(table("2018-10-30", snow(50, 50, 1, 1, 1, 1)))
    first = got[date(2018, 11, 4), "below"]
    assert first["snow_7d"] == 4 and first["season_snow"] == 4


def test_a_new_winter_starts_from_nothing():
    text = table("2018-11-01", snow(*[10] * 5)) + table("2019-11-01", snow(*[1] * 5)).split("\n", 1)[1]
    got = rows(text)
    later = got[date(2019, 11, 5), "below"]
    assert later["season_snow"] == 5 and later["snow_7d"] == 5


def test_rain_on_new_snow_is_only_rain_that_found_some():
    wet = {"rain_mm": 12.0}
    got = rows(table("2018-11-01", [*snow(0, 0, 0), wet, *snow(0, 4, 6), wet, *snow(0, 0), wet, wet]))
    assert got[date(2018, 11, 4), "below"]["rain_1d"] == 12 and got[date(2018, 11, 4), "below"]["rain_on_new"] == 0
    assert got[date(2018, 11, 8), "below"]["rain_on_new"] == 12
    # by the 11th the 4 mm and 6 mm of the 6th and 7th are more than three days back
    assert got[date(2018, 11, 11), "below"]["rain_on_new"] == 0
    assert got[date(2018, 11, 12), "below"]["rain_3d"] == 24


def test_snow_falling_with_the_rain_does_not_count_as_already_there():
    got = rows(table("2018-11-01", [*snow(0, 0, 0), {"rain_mm": 12.0, "snow_mm": 40.0}]))
    assert got[date(2018, 11, 4), "below"]["rain_on_new"] == 0


def test_temperature_and_thaw():
    days = [{"t_mean_c": -3.0, "thaw_h": 1}, {"t_mean_c": -3.0, "thaw_h": 2}, {"t_mean_c": -4.0, "thaw_h": 3},
            {"t_min_c": -2.0, "t_max_c": 6.0, "t_mean_c": 1.5, "thaw_h": 10}]
    r = rows(table("2018-11-01", days))[date(2018, 11, 4), "below"]
    assert (r["t_min"], r["t_max"], r["t_mean"], r["t_swing"], r["t_change"]) == (-2.0, 6.0, 1.5, 8.0, 5.5)
    assert (r["thaw_1d"], r["thaw_3d"]) == (10, 15)


def test_drift_is_snow_times_the_wind_it_fell_in():
    days = [{}, {"snow_mm": 5.0, "wind_mean_ms": 10.0}, {"snow_mm": 2.0, "wind_mean_ms": 20.0}, {"wind_mean_ms": 30.0}]
    r = rows(table("2018-11-01", days))[date(2018, 11, 4), "below"]
    assert r["drift_3d"] == pytest.approx(90.0)
    assert (r["wind_mean"], r["wind_max"], r["wind_u"], r["wind_v"], r["cloud"], r["sun"]) == (30.0, 12.0, 6.0, 2.0, 0.5, 100.0)


def test_dry_days_count_from_the_last_day_with_real_snow():
    got = rows(table("2018-11-01", snow(0, 0, 0, 0, 10, 9.9, 0)))
    assert [got[date(2018, 11, d), "below"]["dry_days"] for d in (4, 5, 6, 7)] == [30, 0, 1, 2]


def test_dry_days_stop_at_the_most():
    got = rows(table("2018-11-01", snow(10, *[0] * 40)))
    assert got[date(2018, 12, 11), "below"]["dry_days"] == 30


def test_each_band_is_its_own_row_and_says_which_it_is():
    got = rows(table("2018-11-01", snow(1, 1, 1, 1), bands=("below", "near", "above")))
    assert [got[date(2018, 11, 4), b]["band"] for b in ("below", "near", "above")] == [0, 1, 2]


def test_a_later_day_never_changes_an_earlier_row():
    days = [{"snow_mm": float(k % 7) * 3, "rain_mm": float(k % 3), "t_mean_c": float(k % 5) - 3} for k in range(40)]
    whole, cut = rows(table("2018-11-01", days)), rows(table("2018-11-01", days[:25]))
    assert len(cut) == 22
    assert all(whole[key] == cut[key] for key in cut)


def test_snow_from_three_days_back_is_new_snow_for_the_rain_and_from_four_is_not():
    got = rows(table("2018-11-01", [*snow(0, 12, 0, 0), {"rain_mm": 5.0}]))
    assert got[date(2018, 11, 5), "below"]["rain_on_new"] == 5.0
    got = rows(table("2018-11-01", [*snow(12, 0, 0, 0), {"rain_mm": 5.0}]))
    assert got[date(2018, 11, 5), "below"]["rain_on_new"] == 0.0


def test_rain_3d_reaches_two_days_back_and_no_further():
    got = rows(table("2018-11-01", [*snow(0, 0), {"rain_mm": 7.0}, *snow(0, 0, 0)]))
    assert got[date(2018, 11, 5), "below"]["rain_3d"] == 7.0
    assert got[date(2018, 11, 6), "below"]["rain_3d"] == 0.0


def test_a_day_missing_any_one_value_makes_no_row():
    days = snow(*[1] * 8)
    days[5] = {"snow_mm": 1.0, "cloud": "nan"}
    got = rows(table("2018-11-01", days))
    assert (date(2018, 11, 6), "below") not in got and (date(2018, 11, 7), "below") in got


def test_a_source_without_sunlight_can_leave_it_out():
    days = [{"snow_mm": 1.0, "sw_wm2": "nan"}] * 6
    names = tuple(n for n in features.NAMES if n != "sun")
    keys, x = features.build(table("2018-11-01", days), CFG, names)
    assert len(keys) == 3 and x.shape == (3, len(features.NAMES) - 1)
    assert features.build(table("2018-11-01", days), CFG)[0] == []
