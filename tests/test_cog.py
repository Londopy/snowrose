import numpy as np
import pytest

from socal_snow.hindcast import cog
from tests.tiffs import Served, make_tiff

URL = "https://example.test/scene/SCL.tif"


def source(dtype, shape=(300, 260), top=None):
    rng = np.random.default_rng(3)
    return rng.integers(0, top or np.iinfo(dtype).max, shape, dtype=dtype)


def window(a, rows, cols, tile=64, **kw):
    http = Served({URL: make_tiff(a, tile, **kw)})
    layout = cog.read_layout(http, URL)
    return cog.read_window(http, URL, layout, rows, cols), http


def test_window_across_tiles_equals_the_source():
    a = source(np.uint8, top=12)
    got, _ = window(a, (50, 200), (30, 250))
    assert got.dtype == np.uint8 and np.array_equal(got, a[50:200, 30:250])


def test_sixteen_bit_with_predictor():
    a = source(np.uint16)
    assert a.max() > 255
    got, _ = window(a, (0, 130), (60, 200))
    assert got.dtype == np.uint16 and np.array_equal(got, a[0:130, 60:200])


def test_without_a_predictor():
    a = source(np.uint16)
    got, _ = window(a, (10, 90), (10, 90), predictor=1)
    assert np.array_equal(got, a[10:90, 10:90])


def test_window_at_the_ragged_edge():
    a = source(np.uint8, top=12)
    got, _ = window(a, (250, 300), (200, 260))
    assert np.array_equal(got, a[250:300, 200:260])


def test_a_single_tile_file():
    a = source(np.uint8, shape=(40, 50), top=12)
    got, _ = window(a, (0, 40), (0, 50))
    assert np.array_equal(got, a)


def test_only_the_needed_tiles_are_fetched():
    a = source(np.uint8, top=12)
    _, http = window(a, (70, 80), (70, 80))
    assert len(http.requests) == 2  # the header, then one tile


def test_layout_says_what_the_file_is():
    http = Served({URL: make_tiff(source(np.uint16), 64)})
    layout = cog.read_layout(http, URL)
    assert (layout.width, layout.height, layout.tile_w, layout.tile_h) == (260, 300, 64, 64)
    assert len(layout.offsets) == len(layout.counts) == 25


@pytest.mark.parametrize(
    "kw, word",
    [({"compression": 5}, "compression 5"), ({"magic": 43}, "BigTIFF"), ({"samples": 2}, "2 samples")],
)
def test_other_layouts_are_refused(kw, word):
    http = Served({URL: make_tiff(source(np.uint8, top=12), 64, **kw)})
    with pytest.raises(ValueError, match=word):
        cog.read_layout(http, URL)


def test_a_file_that_is_not_a_tiff_is_refused():
    with pytest.raises(ValueError, match="not a little-endian TIFF"):
        cog.read_layout(Served({URL: b"<html>no such key</html>" + bytes(100)}), URL)


@pytest.mark.parametrize(
    "rows, cols", [((0, 301), (0, 10)), ((-1, 5), (0, 10)), ((5, 5), (0, 10)), ((0, 10), (250, 261))]
)
def test_window_outside_the_image_is_refused(rows, cols):
    http = Served({URL: make_tiff(source(np.uint8, top=12), 64)})
    layout = cog.read_layout(http, URL)
    with pytest.raises(ValueError, match="window"):
        cog.read_window(http, URL, layout, rows, cols)
