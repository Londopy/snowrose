import numpy as np
import pytest

from socal_snow.avy import score


def test_the_middle_level_is_the_first_with_half_the_chance_at_or_below_it():
    shares = np.array([[0.5, 0.2, 0.3], [0.4, 0.2, 0.4], [0.1, 0.3, 0.6]])
    assert score.middle_level(shares, np.array([1, 2, 4])).tolist() == [1, 2, 4]


def test_a_split_vote_lands_between_not_on_the_commonest():
    # 1 is the single likeliest, but most of the chance is above it
    assert score.middle_level(np.array([[0.4, 0.3, 0.3]]), np.array([1, 2, 3])).tolist() == [2]


def test_half_that_rounding_leaves_just_short_still_counts():
    assert score.middle_level(np.array([[0.1 + 0.2 + 0.2 - 1e-15, 0.5]]), np.array([1, 2])).tolist() == [1]


def test_kappa_by_hand():
    # two rows miss by one, so 2/4; pairing every shown level with every given one misses by 14/16
    given, shown = np.array([1, 1, 2, 3]), np.array([1, 2, 2, 2])
    assert score.kappa(shown, given) == pytest.approx(1 - 0.5 / (14 / 16))


def test_kappa_ends_of_the_scale():
    given = np.array([1, 2, 3, 4])
    assert score.kappa(given, given) == 1.0
    assert score.kappa(np.full(4, 2), given) <= 0
    assert score.kappa(given[::-1], given) == pytest.approx(-1.0)


def test_always_saying_one_level_is_never_worth_anything():
    given = np.array([2, 2, 2, 3, 1])
    assert score.kappa(np.full(5, 2), given) == pytest.approx(0.0)


def test_kappa_with_nothing_to_tell_apart_is_unknown():
    assert score.kappa(np.array([2, 2]), np.array([2, 2])) is None


def test_summary_counts():
    given = np.array([1, 2, 3, 4, 3, 1])
    shown = np.array([1, 3, 3, 2, 2, 1])
    got = score.summary(shown, given)
    assert got["rows"] == 6
    assert got["exact"] == pytest.approx(3 / 6) and got["within_one"] == pytest.approx(5 / 6)
    # three days were Considerable or worse and one was caught; of two such calls one was wrong
    assert got["caught"] == pytest.approx(1 / 3) and got["false_calls"] == pytest.approx(1 / 2)
    assert got["table"][3][2] == 1
    assert got["table"][4] == {1: 0, 2: 1, 3: 0, 4: 0, 5: 0}


def test_summary_leaves_out_shares_of_nothing():
    got = score.summary(np.array([1, 2]), np.array([2, 2]))
    assert got["caught"] is None and got["false_calls"] is None
