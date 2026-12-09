from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace

import numpy as np
import pytest

from socal_snow.hindcast import cover
from socal_snow.hindcast.snowcover import Observation, load_settings

SETTINGS = load_settings()
DAY = timedelta(days=1)
NOV1 = date(2022, 11, 1)
CELLS = np.array([[[100, 40]]])


def winter(*spells, days=181):
    """A zone's daily snow from 1 November: true from each first day, for each count of days."""
    snow = np.zeros(days, bool)
    for first, n in spells:
        at = (first - NOV1).days
        snow[at : at + n] = True
    return snow, [NOV1 + i * DAY for i in range(days)]


def scenes(text, first=NOV1, every=5):
    """Scene days and what they showed, from a string: s snow, b bare, . not judged."""
    state = np.array([{"s": cover.SNOW, "b": cover.BARE, ".": cover.UNSEEN}[c] for c in text], np.int8)
    return [first + i * every * DAY for i in range(len(text))], state


def seen(day, valid, snow, index=(0, 0), hour=18, ident="a"):
    when = datetime(day.year, day.month, day.day, hour, 40, tzinfo=timezone.utc)
    counts = [np.array([[list(v)]], np.int32) if v is not None else None for v in (valid, snow, index)]
    return Observation(f"{ident}-{day}", when, "11SMT", *counts)


def test_a_model_date_inside_the_bracket_scores_nothing():
    bracket = (date(2023, 4, 10), date(2023, 4, 20))
    assert cover.error_days(date(2023, 4, 15), bracket) == 0
    assert cover.error_days(date(2023, 4, 10), bracket) == 0
    assert cover.error_days(date(2023, 4, 20), bracket) == 0


def test_a_model_date_outside_the_bracket_scores_the_days_to_its_nearer_end():
    bracket = (date(2023, 4, 10), date(2023, 4, 20))
    assert cover.error_days(date(2023, 4, 7), bracket) == -3
    assert cover.error_days(date(2023, 4, 30), bracket) == 10


def test_cloud_widens_the_bracket_and_never_invents_a_date():
    dates, state = scenes("sssss....b")
    assert cover.melt_out_observed(dates, state, SETTINGS) == (date(2022, 11, 21), date(2022, 12, 16))


def test_the_bracket_is_the_last_snow_scene_and_the_first_bare_one_after_it():
    dates, state = scenes("bssssssbbb")
    assert cover.melt_out_observed(dates, state, SETTINGS) == (date(2022, 12, 1), date(2022, 12, 6))


def test_a_short_late_snowfall_does_not_move_the_models_melt_out():
    snow, dates = winter((date(2022, 12, 1), 100), (date(2023, 4, 10), 2))
    assert cover.melt_out_model(snow, dates, SETTINGS) == date(2023, 3, 11)


def test_a_six_day_late_snowfall_moves_the_models_melt_out():
    snow, dates = winter((date(2022, 12, 1), 100), (date(2023, 4, 10), 6))
    assert cover.melt_out_model(snow, dates, SETTINGS) == date(2023, 4, 16)


def test_a_snowfall_of_exactly_the_revisit_counts():
    snow, dates = winter((date(2022, 12, 1), 100), (date(2023, 4, 10), 5))
    assert cover.melt_out_model(snow, dates, SETTINGS) == date(2023, 4, 15)


def test_a_short_spell_that_reaches_the_last_day_is_not_known_to_be_short():
    snow, dates = winter((date(2022, 12, 1), 100), (date(2023, 4, 28), 3))
    assert cover.melt_out_model(snow, dates, SETTINGS) == "still"


def test_snow_from_the_first_day_is_kept_however_short():
    snow, dates = winter((NOV1, 3), (date(2022, 12, 1), 11))
    assert cover.melt_out_model(snow, dates, SETTINGS) == date(2022, 12, 12)
    assert cover.melt_out_model(*winter((NOV1, 3), (date(2022, 12, 1), 10)), SETTINGS) == "never"


def test_twelve_snow_days_is_no_melt_out_on_the_model_side():
    snow, dates = winter((date(2022, 12, 1), 12))
    assert cover.melt_out_model(snow, dates, SETTINGS) == "never"
    assert cover.melt_out_model(*winter((date(2022, 12, 1), 14)), SETTINGS) == date(2022, 12, 15)


def test_short_spells_do_not_add_up_to_a_winter():
    snow, dates = winter(*[(date(2022, 12, 1) + 10 * i * DAY, 4) for i in range(5)])
    assert cover.melt_out_model(snow, dates, SETTINGS) == "never"


def test_snow_on_the_last_archived_day_is_still_there():
    snow, dates = winter((date(2022, 12, 1), 200))
    assert cover.melt_out_model(snow, dates, SETTINGS) == "still"


def test_too_little_snow_in_the_scenes_is_no_melt_out():
    # snow seen on three scenes spanning 11 days
    assert cover.melt_out_observed(*scenes("bsssbbbb"), SETTINGS) == "never"
    # and on four, spanning 16
    assert cover.melt_out_observed(*scenes("bssssbbb"), SETTINGS) == (date(2022, 11, 21), date(2022, 11, 26))


def test_a_winter_never_judged_has_no_melt_out():
    assert cover.melt_out_observed(*scenes("....."), SETTINGS) == "never"
    assert cover.melt_out_observed([], np.zeros(0, np.int8), SETTINGS) == "never"


def test_snow_seen_once_between_bare_scenes_is_set_aside_like_the_models_short_spells():
    dates, state = scenes("sssssbbbsbb")
    assert cover.melt_out_observed(dates, state, SETTINGS) == (date(2022, 11, 21), date(2022, 11, 26))


def test_snow_seen_twice_five_days_apart_after_a_bare_scene_counts():
    dates, state = scenes("sssssbbbssb")
    assert cover.melt_out_observed(dates, state, SETTINGS) == (date(2022, 12, 16), date(2022, 12, 21))


def test_cloud_inside_a_snow_spell_does_not_break_it():
    dates, state = scenes("bs..sb")
    assert cover.melt_out_observed(dates, state, SETTINGS) == (date(2022, 11, 21), date(2022, 11, 26))


def test_snow_at_the_last_judged_scene_has_no_first_bare_date():
    dates, state = scenes("bbsssss..")
    assert cover.melt_out_observed(dates, state, SETTINGS) == (date(2022, 12, 1), None)


def test_a_pair_with_no_melt_out_on_either_side_is_left_out():
    bracket = (date(2023, 4, 10), date(2023, 4, 20))
    last = date(2023, 4, 30)
    assert cover.compare("never", bracket, last, SETTINGS) == ("left out", None)
    assert cover.compare(date(2023, 4, 1), "never", last, SETTINGS) == ("left out", None)


def test_a_pair_with_both_dates_is_scored():
    bracket = (date(2023, 4, 10), date(2023, 4, 20))
    assert cover.compare(date(2023, 3, 20), bracket, date(2023, 4, 30), SETTINGS) == ("scored", -21)
    assert cover.compare(date(2023, 4, 12), bracket, date(2023, 4, 30), SETTINGS) == ("scored", 0)


def test_model_snow_past_its_last_day_against_a_june_bracket_is_censored():
    bracket = (date(2023, 6, 2), date(2023, 6, 7))
    assert cover.compare("still", bracket, date(2023, 4, 30), SETTINGS) == ("censored", None)


def test_model_snow_past_its_last_day_is_late_by_at_least_the_days_since_the_scenes_went_bare():
    last = date(2023, 4, 30)
    assert cover.compare("still", (date(2023, 3, 1), date(2023, 3, 11)), last, SETTINGS) == ("bound", 51)
    # bare first seen a week before the model's record ends: it may yet be within a week
    assert cover.compare("still", (date(2023, 4, 14), date(2023, 4, 24)), last, SETTINGS) == ("censored", None)
    assert cover.compare("still", (date(2023, 4, 14), date(2023, 4, 23)), last, SETTINGS) == ("bound", 8)


def test_scenes_still_snowy_in_june_against_a_march_model_date_are_early_by_at_least_the_days_between():
    still = (date(2023, 6, 28), None)
    assert cover.compare(date(2023, 3, 20), still, date(2023, 4, 30), SETTINGS) == ("bound", -100)
    assert cover.compare(date(2023, 6, 22), still, date(2023, 6, 30), SETTINGS) == ("censored", None)
    assert cover.compare("still", still, date(2023, 4, 30), SETTINGS) == ("censored", None)


def test_a_zone_is_snow_at_half_its_judged_cells():
    day = date(2023, 1, 5)
    dates, state = cover.observed_states([seen(day, (80, 40), (40, 19))], CELLS, SETTINGS, "classification")
    assert dates == [day]
    assert state.tolist() == [[[[cover.SNOW, cover.BARE]]]]


def test_a_zone_under_half_valid_is_not_judged_that_day():
    obs = [seen(date(2023, 1, 5), (49, 20), (49, 0))]
    _, state = cover.observed_states(obs, CELLS, SETTINGS, "classification")
    assert state.tolist() == [[[[cover.UNSEEN, cover.BARE]]]]


def test_a_zone_with_no_steep_cells_is_never_judged():
    obs = [seen(date(2023, 1, 5), (0, 40), (0, 40))]
    _, state = cover.observed_states(obs, np.array([[[0, 40]]]), SETTINGS, "classification")
    assert state.tolist() == [[[[cover.UNSEEN, cover.SNOW]]]]


def test_of_two_scenes_on_a_day_each_zone_takes_the_one_with_more_valid_cells():
    day = date(2023, 1, 5)
    obs = [seen(day, (60, 40), (60, 0), ident="a"), seen(day, (90, 30), (0, 30), ident="b")]
    dates, state = cover.observed_states(obs, CELLS, SETTINGS, "classification")
    assert dates == [day]
    assert state.tolist() == [[[[cover.BARE, cover.BARE]]]]


def test_days_come_out_in_order_whatever_order_the_scenes_are_in():
    obs = [seen(date(2023, 1, 9), (80, 40), (0, 0)), seen(date(2023, 1, 5), (80, 40), (80, 40))]
    dates, state = cover.observed_states(obs, CELLS, SETTINGS, "classification")
    assert dates == [date(2023, 1, 5), date(2023, 1, 9)]
    assert state[:, 0, 0, 0].tolist() == [cover.SNOW, cover.BARE]


def test_the_index_test_reads_the_index_counts():
    obs = [seen(date(2023, 1, 5), (80, 40), (80, 40), index=(10, 30))]
    _, state = cover.observed_states(obs, CELLS, SETTINGS, "index")
    assert state.tolist() == [[[[cover.BARE, cover.SNOW]]]]


def test_a_scene_without_an_index_is_not_judged_by_the_index_test():
    obs = [seen(date(2023, 1, 5), (80, 40), (80, 40), index=None), seen(date(2023, 1, 9), (80, 40), (80, 40), (80, 40))]
    dates, _ = cover.observed_states(obs, CELLS, SETTINGS, "index")
    assert dates == [date(2023, 1, 9)]
    assert cover.observed_states(obs, CELLS, SETTINGS, "classification")[0] == [date(2023, 1, 5), date(2023, 1, 9)]


def test_an_unknown_test_is_refused():
    with pytest.raises(ValueError, match="ndvi"):
        cover.observed_states([], CELLS, SETTINGS, "ndvi")


def test_the_model_has_snow_at_ten_millimetres_of_water():
    days = SimpleNamespace(swe_mm=np.array([9.99, 10.0, 250.0], np.float32).reshape(3, 1, 1, 1))
    assert cover.model_snow(days, SETTINGS).ravel().tolist() == [False, True, True]


def daily(text, first=NOV1):
    return scenes(text, first, every=1)


def test_the_day_after_the_last_snowy_scene_is_inside_the_bracket():
    assert cover.error_days(date(2023, 4, 11), (date(2023, 4, 10), date(2023, 4, 20))) == 0


def test_snow_seen_over_exactly_fourteen_days_has_a_melt_out():
    assert cover.melt_out_observed(*daily("b" + "s" * 14 + "b"), SETTINGS) == (date(2022, 11, 15), date(2022, 11, 16))
    assert cover.melt_out_observed(*daily("b" + "s" * 13 + "b"), SETTINGS) == "never"


def test_snow_seen_over_exactly_the_revisit_after_a_bare_scene_counts():
    long = "s" * 20 + "b"
    assert cover.melt_out_observed(*daily(long + "sssssb"), SETTINGS) == (date(2022, 11, 26), date(2022, 11, 27))
    assert cover.melt_out_observed(*daily(long + "ssssb"), SETTINGS) == (date(2022, 11, 20), date(2022, 11, 21))


def test_snow_at_the_last_scene_is_kept_however_briefly_it_was_seen():
    assert cover.melt_out_observed(*daily("s" * 20 + "bbs"), SETTINGS) == (date(2022, 11, 23), None)


def test_snow_at_the_first_scene_counts_toward_the_winter_however_brief():
    assert cover.melt_out_observed(*daily("sb" + "s" * 13 + "b"), SETTINGS) == (date(2022, 11, 15), date(2022, 11, 16))


def test_scenes_still_snowy_a_week_after_the_models_date_cannot_be_told_from_a_hit():
    still = (date(2023, 4, 20), None)
    assert cover.compare(date(2023, 4, 13), still, date(2023, 4, 30), SETTINGS) == ("censored", None)
    assert cover.compare(date(2023, 4, 12), still, date(2023, 4, 30), SETTINGS) == ("bound", -8)


def test_snow_that_began_after_a_day_on_bare_ground_is_told_apart():
    late = daily("s" * 20 + "b" * 5 + "s" * 6 + "b")
    assert cover.melt_out_observed(*late, SETTINGS) == (date(2022, 12, 1), date(2022, 12, 2))
    assert cover.new_snow_after(*late, date(2022, 11, 25), SETTINGS)
    assert not cover.new_snow_after(*late, date(2022, 11, 26), SETTINGS)


def test_snow_that_never_left_is_not_new_snow():
    assert not cover.new_snow_after(*daily("s" * 40 + "b"), date(2022, 11, 10), SETTINGS)
    assert not cover.new_snow_after(*daily("s" * 40 + "b"), date(2022, 10, 31), SETTINGS)
    # nor is a late spell too short to set the bracket
    assert not cover.new_snow_after(*daily("s" * 20 + "bb" + "sss" + "b"), date(2022, 11, 21), SETTINGS)
    assert not cover.new_snow_after(*daily("bbbb"), date(2022, 11, 2), SETTINGS)
