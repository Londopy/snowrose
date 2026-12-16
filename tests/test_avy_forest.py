import numpy as np
import pytest

from socal_snow.avy.forest import Forest


def stump(feature, threshold, left, right):
    """A tree of one split as (left, right, feature, threshold, share) node arrays."""
    return (np.array([1, -1, -1]), np.array([2, -1, -1]), np.array([feature, -2, -2]),
            np.array([threshold, -2.0, -2.0]), np.array([[0.5, 0.5], left, right]))


TWO = Forest.of([stump(0, 1.5, [1.0, 0.0], [0.0, 1.0]), stump(1, 0.0, [0.8, 0.2], [0.4, 0.6])], classes=[1, 3], names=("a", "b"))


def test_shares_are_the_mean_of_the_leaves_each_tree_ends_in():
    got = TWO.shares(np.array([[1.0, -1.0], [2.0, -1.0], [2.0, 5.0]]))
    np.testing.assert_allclose(got, [[0.9, 0.1], [0.4, 0.6], [0.2, 0.8]])


def test_a_value_on_the_line_goes_left():
    np.testing.assert_allclose(TWO.shares(np.array([[1.5, 0.0]])), [[0.9, 0.1]])


def test_a_deeper_tree_is_walked_to_its_leaf():
    tree = (np.array([1, -1, 3, -1, -1]), np.array([2, -1, 4, -1, -1]), np.array([0, -2, 0, -2, -2]),
            np.array([1.0, -2, 2.0, -2, -2]), np.array([[1 / 3] * 3, [1, 0, 0], [0, 0.5, 0.5], [0, 1, 0], [0, 0, 1]]))
    got = Forest.of([tree], classes=[1, 2, 3], names=("a",)).shares(np.array([[0.5], [1.5], [2.5]]))
    np.testing.assert_allclose(got, np.eye(3))


def test_it_comes_back_the_same_from_a_file(tmp_path):
    path = tmp_path / "model.npz"
    TWO.save(path)
    back = Forest.load(path)
    x = np.random.default_rng(1).normal(size=(50, 2))
    np.testing.assert_array_equal(back.shares(x), TWO.shares(x))
    assert back.classes.tolist() == [1, 3] and back.names == ("a", "b")


def test_the_wrong_number_of_columns_is_refused():
    with pytest.raises(ValueError, match="2 features"):
        TWO.shares(np.zeros((3, 5)))


def test_a_gap_in_the_weather_is_refused_not_guessed_at():
    with pytest.raises(ValueError, match="b"):
        TWO.shares(np.array([[1.0, np.nan]]))


def test_a_model_file_holding_a_pickled_array_is_refused(tmp_path):
    TWO.save(tmp_path / "good.npz")
    with np.load(tmp_path / "good.npz") as data:
        arrays = {k: data[k] for k in data.files}
    arrays["names"] = np.array([object()], dtype=object)
    np.savez(tmp_path / "bad.npz", **arrays)
    with pytest.raises(ValueError):
        Forest.load(tmp_path / "bad.npz")


def test_a_save_that_fails_leaves_the_old_file(tmp_path, monkeypatch):
    TWO.save(tmp_path / "m.npz")
    before = (tmp_path / "m.npz").read_bytes()

    def half(f, **arrays):
        f.write(b"half")
        raise OSError("disk full")

    monkeypatch.setattr(np, "savez_compressed", half)
    with pytest.raises(OSError):
        TWO.save(tmp_path / "m.npz")
    assert (tmp_path / "m.npz").read_bytes() == before
    assert [p.name for p in tmp_path.iterdir()] == ["m.npz"]
