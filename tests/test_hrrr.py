import io
import ssl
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


def test_a_404_is_tried_again_where_the_file_is_known_to_be_there(monkeypatch):
    missing = urllib.error.HTTPError(URL, 404, "Not Found", None, None)
    answers = [missing, Response(b"abcd"), missing, missing, missing]

    def urlopen(req, timeout):
        a = answers.pop(0)
        if isinstance(a, Exception):
            raise a
        return a

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    http = hrrr.Http(timeout_s=5, retries=3, sleep=lambda s: None, retry_missing=True)
    assert http.get(URL) == b"abcd"
    with pytest.raises(OSError, match="HTTP 404, after 3 tries"):
        http.get(URL)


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


def test_read_points_reads_the_index_once():
    http = FakeHttp()
    http.add(URL, [("TMP", "2 m above ground", "1 hour fcst", np.zeros(N)), ("DSWRF", "surface", "1 hour fcst", np.zeros(N))])
    hrrr.read_points(CYCLE, 1, ["t2m", "sw"], np.array([0]), http, fake_config())
    assert [u for u, _, _ in http.requests].count(URL + ".idx") == 1


def test_grid_winds_turn_to_true_north():
    # grid north 12.55 degrees west of true north, as at the Baldy cell: a wind up the grid blows to the NNW
    u, v = hrrr.earth_winds(np.array([0.0]), np.array([10.0]), -12.55)
    np.testing.assert_allclose([u[0], v[0]], [-2.17, 9.76], atol=0.01)


def test_a_range_past_the_end_of_the_file_is_not_published(monkeypatch):
    def urlopen(req, timeout):
        raise urllib.error.HTTPError(URL, 416, "Requested Range Not Satisfiable", None, None)

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    with pytest.raises(hrrr.NotPublished):
        real_http().get(URL, 10, 13)


def test_forbidden_fails_at_once_with_the_url(monkeypatch):
    calls = []

    def urlopen(req, timeout):
        calls.append(1)
        raise urllib.error.HTTPError(URL, 403, "Forbidden", None, None)

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    with pytest.raises(OSError, match="wrfsfcf01.*403"):
        real_http().get(URL, 10, 13)
    assert len(calls) == 1


def test_retries_wait_longer_each_time(monkeypatch):
    waits = []
    monkeypatch.setattr(urllib.request, "urlopen", lambda req, timeout: Response(b"ab"))
    with pytest.raises(OSError):
        hrrr.Http(timeout_s=5, retries=3, sleep=waits.append).get(URL, 10, 13)
    assert waits == [1, 2]


def test_a_dropped_tls_connection_is_retried_and_named(monkeypatch):
    calls = []

    def urlopen(req, timeout):
        calls.append(1)
        raise ssl.SSLError("record layer failure")

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    with pytest.raises(OSError, match="wrfsfcf01"):
        real_http().get(URL, 10, 13)
    assert len(calls) == 3


def test_grid_north_is_zero_on_a_north_up_grid_and_turned_on_a_skewed_one():
    lats = np.array([34.0, 34.0, 34.1, 34.1])
    lons = np.array([-118.0, -117.9, -118.0, -117.9])
    np.testing.assert_allclose(hrrr.grid_north_deg(lats, lons, 2, np.array([0, 1])), [0.0, 0.0], atol=1e-9)
    skewed = lons + np.array([0.0, 0.0, -0.02, -0.02])
    assert hrrr.grid_north_deg(lats, skewed, 2, np.array([0]))[0] == pytest.approx(-9.4, abs=0.2)
