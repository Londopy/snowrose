import pytest

from socal_snow.avy import trainzones


def write(tmp_path, text):
    path = tmp_path / "zones.toml"
    path.write_text(text, encoding="utf-8")
    return path


ONE = '[north]\ncenter = "TEST"\nname = "North Range"\npoints = [["a", "Peak A", 40.0, -120.0], ["b", "Peak B", 40.1, -120.1]]\n'


def test_reads_zones_and_points(tmp_path):
    zones = trainzones.load_zones(write(tmp_path, ONE))
    assert list(zones) == ["north"]
    zone = zones["north"]
    assert (zone.center, zone.name) == ("TEST", "North Range")
    assert [(p.slug, p.lat, p.lon) for p in zone.points] == [("a", 40.0, -120.0), ("b", 40.1, -120.1)]


def test_peak_tuples_have_the_shape_the_cell_finder_reads():
    zone = trainzones.Zone("north", "TEST", "North Range", (trainzones.Point("a", "Peak A", 40.0, -120.0),))
    assert trainzones.peak_tuples(zone) == [("a", "Peak A", "north", 40.0, -120.0, None)]


def test_the_packaged_zones_load_and_stay_clear_of_the_socal_areas():
    from socal_snow import config

    zones = trainzones.load_zones()
    assert {"sac-central", "esac", "shasta"} <= set(zones)
    assert not set(zones) & set(config.area_names(config.load_config()))
    assert all(len(z.points) >= 3 for z in zones.values())


@pytest.mark.parametrize(
    "text, needle",
    [
        ('[north]\nname = "N"\npoints = [["a", "A", 40.0, -120.0]]\n', "center"),
        ('[north]\ncenter = "T"\nname = "N"\npoints = []\n', "no points"),
        ('[north]\ncenter = "T"\nname = "N"\npoints = [["a", "A", 40.0]]\n', "a"),
        ('[north]\ncenter = "T"\nname = "N"\npoints = [["a", "A", -120.0, 40.0]]\n', "latitude"),
        ('[north]\ncenter = "T"\nname = "N"\npoints = [["a", "A", 40.0, 120.0]]\n', "longitude"),
        ('[north]\ncenter = "T"\nname = "N"\npoints = [["a", "A", 40.0, -120.0], ["a", "B", 41.0, -120.0]]\n', "twice"),
    ],
)
def test_a_bad_zone_says_what_is_wrong(tmp_path, text, needle):
    with pytest.raises(ValueError) as err:
        trainzones.load_zones(write(tmp_path, text))
    assert "north" in str(err.value)
    assert needle in str(err.value)


def test_a_slug_used_in_two_zones_is_refused(tmp_path):
    text = ONE + '[south]\ncenter = "TEST"\nname = "S"\npoints = [["a", "Peak A again", 39.0, -120.0]]\n'
    with pytest.raises(ValueError) as err:
        trainzones.load_zones(write(tmp_path, text))
    assert "twice" in str(err.value)
