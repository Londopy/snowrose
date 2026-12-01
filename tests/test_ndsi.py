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
        ({"s2:processing_baseline": "05.09", "earthsearch:boa_offset_applied": False}, -1000),
        ({"s2:processing_baseline": "04.00", "earthsearch:boa_offset_applied": False}, -1000),
        ({"s2:processing_baseline": "03.01", "earthsearch:boa_offset_applied": False}, 0),
        ({"s2:processing_baseline": "02.14"}, 0),
        ({"s2:processing_baseline": "05.10"}, -1000),
    ],
)
def test_the_offset_is_taken_off_only_where_it_is_still_on(props, offset):
    assert ndsi.offset_for(props) == offset
