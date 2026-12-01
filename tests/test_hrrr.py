import io
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

import numpy as np
import pytest

from socal_snow import config, hrrr
from tests.grib import BASE, N, FakeHttp, message, fake_config

IDX = """71:47679489:d=2026010112:TMP:2 m above ground:6 hour fcst:
84:56000000:d=2026010112:APCP:surface:0-6 hour acc fcst:
85:57000000:d=2026010112:APCP:surface:5-6 hour acc fcst:
"""
CYCLE = datetime(2026, 12, 1, 4, tzinfo=timezone.utc)
URL = BASE + "/hrrr.20261201/conus/hrrr.t04z.wrfsfcf01.grib2"


def test_parse_idx():
    recs = hrrr.parse_idx(IDX)
    assert [(r.start, r.end) for r in recs] == [(47679489, 55999999), (56000000, 56999999), (57000000, None)]
    assert (recs[0].name, recs[0].level, recs[0].period) == ("TMP", "2 m above ground", "6 hour fcst")


def test_find_picks_the_hourly_precip():
    assert hrrr.find(hrrr.parse_idx(IDX), "precip", 6).start == 57000000


def test_find_names_a_missing_field():
    with pytest.raises(LookupError, match="sw"):
        hrrr.find(hrrr.parse_idx(IDX), "sw", 6)


def test_url():
    assert hrrr.url(BASE, CYCLE, 1) == URL


def test_decode_marks_missing_as_nan():
    values = np.arange(N, dtype=float) + 270
    values[5] = np.nan
    out, shape = hrrr.decode(message(values))
    assert shape == (3, 4)
    assert np.isnan(out[5])
    np.testing.assert_allclose(np.delete(out, 5), np.delete(values, 5), atol=0.01)


def test_nearest_cells():
    cells = hrrr.nearest_cells(message(np.zeros(N)), [(34.11, -117.79), (34.0, -118.0)])
    assert list(cells) == [1 * 4 + 2, 0]


def test_read_points_asks_for_byte_ranges():
    t2m = np.arange(N, dtype=float) + 270
    sw = np.arange(N, dtype=float) * 10
    http = FakeHttp()
    http.add(URL, [("TMP", "2 m above ground", "1 hour fcst", t2m), ("DSWRF", "surface", "1 hour fcst", sw)])
    out = hrrr.read_points(CYCLE, 1, ["t2m", "sw"], np.array([6, 0]), http, fake_config())
    np.testing.assert_allclose(out["t2m"], [276, 270], atol=0.01)
    np.testing.assert_allclose(out["sw"], [60, 0], atol=0.01)
    first = len(message(t2m))
    assert (URL, 0, first - 1) in http.requests
    assert (URL, first, None) in http.requests


def test_other_grid_shape_is_refused():
    http = FakeHttp()
    http.add(URL, [("TMP", "2 m above ground", "1 hour fcst", np.zeros(N))])
    with pytest.raises(hrrr.GridChanged, match="3, 4"):
        hrrr.read_points(CYCLE, 1, ["t2m"], np.array([0]), http, fake_config(grid=(1059, 1799)))


class Response(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def real_http():
    return hrrr.Http(timeout_s=5, retries=3, sleep=lambda s: None)


def test_range_request_returns_the_bytes(monkeypatch):
    seen = []

    def urlopen(req, timeout):
        seen.append((req.get_header("Range"), timeout))
        return Response(b"abcd")

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    assert real_http().get(URL, 10, 13) == b"abcd"
    assert seen == [("bytes=10-13", 5)]


def test_short_read_is_retried_then_fails_with_the_url(monkeypatch):
    calls = []

    def urlopen(req, timeout):
        calls.append(1)
        return Response(b"ab")

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    with pytest.raises(OSError, match="wrfsfcf01"):
        real_http().get(URL, 10, 13)
    assert len(calls) == 3


def test_server_error_is_retried_then_succeeds(monkeypatch):
    answers = [urllib.error.HTTPError(URL, 503, "slow down", None, None), Response(b"abcd")]

    def urlopen(req, timeout):
        a = answers.pop(0)
        if isinstance(a, Exception):
            raise a
        return a

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    assert real_http().get(URL, 10, 13) == b"abcd"


def test_404_is_not_published(monkeypatch):
    def urlopen(req, timeout):
        raise urllib.error.HTTPError(URL, 404, "Not Found", None, None)

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    with pytest.raises(hrrr.NotPublished):
        real_http().get(URL + ".idx")


@pytest.mark.live
def test_live_baldy_temperature():
    cfg = config.load_config()
    http = hrrr.Http(cfg.hrrr.timeout_s, cfg.hrrr.retries)
    cycle = (datetime.now(timezone.utc) - timedelta(days=1)).replace(hour=12, minute=0, second=0, microsecond=0)
    base = hrrr.url(cfg.hrrr.base_url, cycle, 1)
    rec = hrrr.find(hrrr.parse_idx(http.get(base + ".idx").decode()), "t2m", 1)
    cells = hrrr.nearest_cells(http.get(base, rec.start, rec.end), [(34.2889, -117.6464)])
    out = hrrr.read_points(cycle, 1, ["t2m", "precip", "z0c"], cells, http, cfg)
    assert 230 < out["t2m"][0] < 320
    assert out["precip"][0] >= 0
