import os
from datetime import datetime, timedelta, timezone

import numpy as np
import pytest

from socal_snow import hrrr, points
from tests.grib import BASE, N, FakeHttp, fake_config

VALID = datetime(2026, 12, 1, 5, tzinfo=timezone.utc)
CELLS = np.array([6, 0])
SLUGS = ["baldy", "harwood"]
LEVELS = {key: hrrr.FIELDS[key] for key in points.KEYS}


def fields(lead, t2m=273.15, precip=1.5, z0c=2600.0):
    """Every field the archive needs, constant over the grid, for a file at one lead time."""
    values = {
        "t2m": t2m,
        "z0c": z0c,
        "rh0c": 90.0,
        "t700": 270.15,
        "z700": 3100.0,
        "t500": 253.15,
        "z500": 5700.0,
        "u700": 10.0,
        "v700": 0.0,
        "precip": precip,
        "cloud": 80.0,
        "sw": 120.0,
    }
    out = []
    for key, (name, level) in LEVELS.items():
        period = f"{lead - 1}-{lead} hour acc fcst" if key == "precip" else f"{lead} hour fcst"
        out.append((name, level, period, np.full(N, values[key])))
    return out


def publish(http, valid, lead, **kw):
    http.add(hrrr.url(BASE, valid - timedelta(hours=lead), lead), fields(lead, **kw))


def a_row(valid=VALID, **kw):
    http = FakeHttp()
    publish(http, valid, 1, **kw)
    return points.fetch_row(valid, CELLS, http, fake_config())


def test_fetch_row_converts_units():
    row = a_row()
    assert row.valid == VALID and row.lead_h == 1 and row.cycle == VALID - timedelta(hours=1)
    np.testing.assert_allclose(row.t2m_c, [0.0, 0.0], atol=0.01)
    np.testing.assert_allclose(row.t500_c, [-20.0, -20.0], atol=0.01)
    np.testing.assert_allclose(row.precip_mm, [1.5, 1.5], atol=0.01)
    np.testing.assert_allclose(row.z0c_m, [2600.0, 2600.0], atol=0.5)


def test_missing_cycle_falls_back_to_a_longer_lead():
    http = FakeHttp()
    publish(http, VALID, 2, precip=3.0)
    row = points.fetch_row(VALID, CELLS, http, fake_config())
    assert row.lead_h == 2 and row.cycle == VALID - timedelta(hours=2)
    np.testing.assert_allclose(row.precip_mm, [3.0, 3.0], atol=0.01)


def test_nan_temperature_falls_back_too():
    http = FakeHttp()
    publish(http, VALID, 1, t2m=np.nan)
    publish(http, VALID, 2, t2m=275.15)
    row = points.fetch_row(VALID, CELLS, http, fake_config())
    assert row.lead_h == 2
    np.testing.assert_allclose(row.t2m_c, [2.0, 2.0], atol=0.01)


def test_missing_freezing_level_is_kept_as_nan():
    row = a_row(z0c=np.nan)
    assert row.lead_h == 1 and np.isnan(row.z0c_m).all()


def test_nothing_published_gives_none():
    assert points.fetch_row(VALID, CELLS, FakeHttp(), fake_config()) is None


def test_append_then_load_round_trips(tmp_path):
    first, second = a_row(z0c=np.nan), a_row(VALID + timedelta(hours=20), precip=0.0)
    for row in (second, first):
        points.append_row(tmp_path, "baldy", SLUGS, row)
    assert sorted(os.listdir(tmp_path / "points" / "baldy")) == ["2026-12-01.json", "2026-12-02.json"]
    back = points.load_rows(tmp_path, "baldy", VALID, VALID + timedelta(days=2))
    assert [r.valid for r in back] == [first.valid, second.valid]
    assert back[0].cycle == first.cycle and back[0].lead_h == 1
    assert np.isnan(back[0].z0c_m).all()
    np.testing.assert_allclose(back[0].t700_c, first.t700_c, atol=0.01)
    np.testing.assert_allclose(back[1].precip_mm, [0.0, 0.0])


def test_load_rows_respects_the_window(tmp_path):
    for h in range(4):
        points.append_row(tmp_path, "baldy", SLUGS, a_row(VALID + timedelta(hours=h)))
    back = points.load_rows(tmp_path, "baldy", VALID + timedelta(hours=1), VALID + timedelta(hours=2))
    assert [r.valid.hour for r in back] == [6, 7]


def test_appending_the_same_hour_twice_keeps_one(tmp_path):
    points.append_row(tmp_path, "baldy", SLUGS, a_row())
    path = tmp_path / "points" / "baldy" / "2026-12-01.json"
    before = path.read_bytes()
    points.append_row(tmp_path, "baldy", SLUGS, a_row(precip=9.0))
    assert path.read_bytes() == before
    assert len(points.load_rows(tmp_path, "baldy", VALID, VALID)) == 1


def test_a_changed_peak_list_is_refused(tmp_path):
    points.append_row(tmp_path, "baldy", SLUGS, a_row())
    with pytest.raises(ValueError, match="peaks"):
        points.append_row(tmp_path, "baldy", ["baldy", "pine"], a_row(VALID + timedelta(hours=1)))


def test_failed_write_keeps_the_old_file(tmp_path, monkeypatch):
    points.append_row(tmp_path, "baldy", SLUGS, a_row())
    path = tmp_path / "points" / "baldy" / "2026-12-01.json"
    before = path.read_bytes()

    def broken(src, dst):
        raise OSError("disk full")

    monkeypatch.setattr(os, "replace", broken)
    with pytest.raises(OSError):
        points.append_row(tmp_path, "baldy", SLUGS, a_row(VALID + timedelta(hours=1)))
    assert path.read_bytes() == before
    assert os.listdir(path.parent) == ["2026-12-01.json"]


def test_locate_cells_finds_each_peak_and_its_ground():
    http = FakeHttp()
    ground = np.arange(N, dtype=float) * 100 + 1500
    cycle = VALID - timedelta(hours=1)
    http.add(hrrr.url(BASE, cycle, 1), [("HGT", "surface", "1 hour fcst", ground)])
    peaks = [("baldy", "Mt. Baldy", "Baldy area", 34.11, -117.79, 10064)]
    found = points.locate_cells(peaks, cycle, http, fake_config())
    assert found["baldy"]["cell"] == 6
    assert found["baldy"]["ground_m"] == pytest.approx(2100.0, abs=0.5)
    assert found["baldy"]["lat"] == pytest.approx(34.1) and found["baldy"]["lon"] == pytest.approx(-117.8)


def test_cells_file_round_trips(tmp_path):
    path = tmp_path / "hrrr_cells.json"
    points.save_cells(
        path,
        "baldy",
        {
            "baldy": {"cell": 6, "lat": 34.1, "lon": -117.8, "ground_m": 2100.0},
            "harwood": {"cell": 7, "lat": 34.1, "lon": -117.7, "ground_m": 2200.0},
        },
    )
    points.save_cells(path, "gorgonio", {"jepson": {"cell": 1, "lat": 34.0, "lon": -116.8, "ground_m": 2900.0}})
    cells, ground = points.load_cells(path, "baldy", SLUGS)
    assert list(cells) == [6, 7] and list(ground) == [2100.0, 2200.0]
    with pytest.raises(ValueError, match="pine"):
        points.load_cells(path, "baldy", ["baldy", "pine"])


def test_append_returns_the_row_as_archived(tmp_path):
    fresh = a_row(t2m=273.15 + 1.23456)
    stored = points.append_row(tmp_path, "baldy", SLUGS, fresh)
    assert list(stored.t2m_c) == [1.23, 1.23]
    again = points.append_row(tmp_path, "baldy", SLUGS, a_row(t2m=280.0))
    assert list(again.t2m_c) == [1.23, 1.23]
    assert list(points.load_rows(tmp_path, "baldy", VALID, VALID)[0].t2m_c) == [1.23, 1.23]
