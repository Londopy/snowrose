import numpy as np
import pytest

from socal_snow.hindcast import ndsi, snowcover
from socal_snow.hindcast.zonecells import ZoneCells
from tests.tiffs import Served, make_tiff

SETTINGS = snowcover.load_settings()
ORIGIN = (400000.0, 3800000.0)
BASE = "https://example.test/scene/"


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


def item(shape=(40, 40)):
    def asset(name, pixel, scale):
        return {"href": BASE + name, "proj:transform": [pixel, 0, ORIGIN[0], 0, -pixel, ORIGIN[1]],
                "proj:shape": [shape[0] * scale, shape[1] * scale]}  # fmt: skip

    return {
        "id": "S2A_11SMT_20230222_0_L2A",
        "properties": {"datetime": "2023-02-22T18:44:56Z", "proj:epsg": 32611, "grid:code": "MGRS-11SMT",
                       "s2:processing_baseline": "05.09", "earthsearch:boa_offset_applied": True},
        "assets": {"scl": asset("SCL.tif", 20, 1), "swir16": asset("B11.tif", 20, 1), "green": asset("B03.tif", 10, 2)},
    }  # fmt: skip


def cells_at(pixels):
    rows, cols = np.array(pixels).T
    n = len(pixels)
    return ZoneCells(np.zeros(n, int), np.full(n, 2), np.full(n, 4),
                     ORIGIN[0] + (cols + 0.5) * 20.0, ORIGIN[1] - (rows + 0.5) * 20.0)  # fmt: skip


def test_compare_counts_cells_four_ways():
    scl = np.full((40, 40), 5, np.uint8)
    swir = np.full((40, 40), 3000, np.uint16)
    green20 = np.full((40, 40), 1500, np.uint16)
    scl[10, 10], green20[10, 10], swir[10, 10] = 11, 8000, 800  # snow to both
    scl[10, 11] = 11  # snow to the classification only
    green20[10, 12], swir[10, 12] = 8000, 800  # snow to the index only
    scl[10, 14] = 9  # cloud: left out
    green10 = np.repeat(np.repeat(green20, 2, axis=0), 2, axis=1)
    green10[20, 20] += 40  # the four 10 m pixels of one 20 m pixel are averaged
    green10[21, 21] -= 40
    http = Served({BASE + "SCL.tif": make_tiff(scl, 16), BASE + "B11.tif": make_tiff(swir, 16),
                   BASE + "B03.tif": make_tiff(green10, 16)})  # fmt: skip
    cells = cells_at([(10, 10), (10, 11), (10, 12), (10, 13), (10, 14)])
    assert ndsi.compare(item(), cells, http, SETTINGS) == {
        "both": 1,
        "classification_only": 1,
        "index_only": 1,
        "neither": 1,
    }
