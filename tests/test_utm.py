import numpy as np
import pytest

from socal_snow.hindcast.utm import to_utm

# the corners of MGRS tile 11SMT as ESA gives them, from Sentinel-2 item S2B_11SMT_20230428_0_L2A:
# its footprint in degrees, and its grid origin (399960, 3800040) with 5490 pixels of 20 m each way.
# The published footprint sits 1 m inside the grid on every side.
INSET = 1.0
CENTRE = (454860.0, 3745140.0)
CORNERS = [
    (34.336824305003596, -118.08757229764063, 399960.0, 3800040.0),
    (34.34160846958666, -116.89389685724393, 509760.0, 3800040.0),
    (33.35132610635399, -116.89511399068151, 509760.0, 3690240.0),
    (33.346716410358276, -118.07509942396509, 399960.0, 3690240.0),
]


@pytest.mark.parametrize("lat, lon, easting, northing", CORNERS)
def test_tile_corners_match_esa(lat, lon, easting, northing):
    e, n = to_utm(lat, lon, 11)
    assert e == pytest.approx(easting + np.sign(CENTRE[0] - easting) * INSET, abs=0.01)
    assert n == pytest.approx(northing + np.sign(CENTRE[1] - northing) * INSET, abs=0.01)


def test_central_meridian_is_500_km_east():
    e, _ = to_utm(34.0, -117.0, 11)
    assert e == pytest.approx(500000.0, abs=1e-3)


def test_east_and_west_mirror():
    (e1, n1), (e2, n2) = to_utm(34.2, -117.6, 11), to_utm(34.2, -116.4, 11)
    assert 500000.0 - e1 == pytest.approx(e2 - 500000.0, abs=1e-6) and n1 == pytest.approx(n2, abs=1e-6)


def test_arrays_go_through():
    lat, lon = np.array([c[0] for c in CORNERS]), np.array([c[1] for c in CORNERS])
    e, n = to_utm(lat, lon, 11)
    assert e.shape == n.shape == (4,) and np.allclose(e, [c[2] for c in CORNERS], atol=1.5)
