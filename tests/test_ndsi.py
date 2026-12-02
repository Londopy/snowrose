import numpy as np
import pytest

from socal_snow.hindcast import ndsi


def test_bright_in_green_and_dark_in_infrared_is_snow():
    green, swir = np.array([8000, 8000, 300, 900]), np.array([900, 7000, 200, 100])
    # snow; cloud, bright in both; shadow, dark in both; too dim in green to call
    assert ndsi.snow_by_ndsi(green, swir, 0).tolist() == [True, False, False, False]


def test_the_thresholds_are_at_or_above():
    # green reflectance exactly 0.1 and an index of exactly 0.4 both count
    assert ndsi.snow_by_ndsi(np.array([1000, 7000]), np.array([100, 3000]), 0).tolist() == [True, True]
    assert ndsi.snow_by_ndsi(np.array([999, 7000]), np.array([100, 3001]), 0).tolist() == [False, False]


def test_the_offset_moves_both_bands():
    # 2000 and 1100 with 1000 still to take off are reflectances 0.1 and 0.01
    assert ndsi.snow_by_ndsi(np.array([2000]), np.array([1100]), -1000).tolist() == [True]
    assert ndsi.snow_by_ndsi(np.array([2000]), np.array([1100]), 0).tolist() == [False]


@pytest.mark.parametrize(
    "props, offset",
    [
        ({"s2:processing_baseline": "05.09", "earthsearch:boa_offset_applied": True}, 0),
        ({"s2:processing_baseline": "03.01", "earthsearch:boa_offset_applied": False}, 0),
        ({"s2:processing_baseline": "02.14"}, 0),
        ({"s2:processing_baseline": "04.00", "earthsearch:boa_offset_applied": False}, None),
        ({"s2:processing_baseline": "05.11", "earthsearch:boa_offset_applied": False}, None),
        ({"s2:processing_baseline": "05.10"}, None),
    ],
)
def test_the_catalogue_is_believed_only_where_it_says_there_is_no_offset(props, offset):
    assert ndsi.catalogue_offset(props) == offset


def view(shadow, cloud=0, n=40000):
    """A window of bright ground, a tenth of it in shadow, with cloud over some of the rest."""
    green, swir, classes = np.full(n, 2600), np.full(n, 3100), np.full(n, 5)
    green[: n // 10], swir[: n // 10] = shadow + 150, shadow
    classes[n - cloud :] = 9
    return green, swir, classes


def told(*views):
    return ndsi.offset_from([ndsi.dark_floor(*v) for v in views])


# the darkest hundredth of two real windows: 231 on S2B_11SMT_20220314_0_L2A, whose values are
# plain reflectance, and 1121 on S2A_11SMT_20220207_0_L2A, which still carries the added 1000.
# The catalogue describes the two alike.
@pytest.mark.parametrize("shadow, offset", [(231, 0), (1121, -1000), (849, 0), (850, None), (949, None), (950, -1000)])
def test_the_darkest_ground_shows_whether_the_offset_is_on(shadow, offset):
    assert told(view(shadow)) == offset


def test_cloud_is_left_out_of_the_darkest_ground():
    green, swir, classes = view(1121)
    swir[-10000:], classes[-10000:] = 40, 9
    assert told((green, swir, classes)) == -1000


def test_a_little_ground_seen_through_cloud_cannot_show_the_offset():
    # S2B_11SNT_20250305_0_L2A has no offset, but the 2,016 pixels in 160,000 that are not called
    # cloud are no darker than 1537
    assert told(view(1121, cloud=33000)) is None
    # dark ground through the same gap still shows there is none
    assert told(view(231, cloud=33000)) == 0


def test_too_few_pixels_say_nothing():
    assert told(view(231, n=900)) is None and told() is None


def test_missing_band_values_are_not_dark_ground():
    green, swir, classes = view(1121)
    swir[-3000:] = 0
    assert told((green, swir, classes)) == -1000


def test_dark_ground_around_one_area_settles_it_for_the_scene():
    # S2B_11SNT_20220321_2_L2A has no offset. Around San Jacinto it was half cloud over fresh snow
    # with a floor of 1028; around San Gorgonio it was clear with a floor of 539.
    jacinto, gorgonio = view(1028, cloud=21000), view(539)
    assert told(jacinto, gorgonio) == 0 and told(gorgonio, jacinto) == 0


def test_the_offset_needs_its_floor_around_every_area():
    assert told(view(1121), view(1090)) == -1000
    assert told(view(1121), view(900)) is None


def test_clear_ground_is_counted_over_all_the_areas():
    overcast = view(1121, cloud=40000)
    assert told(view(1121), overcast) == -1000  # half of it clear
    assert told(view(1121), overcast, overcast) is None


def test_rounding_goes_to_the_nearest_whole_value():
    # the mean of four fine green pixels, three at 1000 and one at 999
    assert ndsi.snow_by_ndsi(np.array([999.75]), np.array([100]), 0).tolist() == [True]
