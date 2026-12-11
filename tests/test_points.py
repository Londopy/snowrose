import json
import os
from datetime import datetime, timedelta, timezone

import numpy as np
import pytest

from socal_snow import config, hrrr, points
from tests.grib import BASE, N, FakeHttp, fake_config
from tests.rows import row as plain_row

VALID = datetime(2026, 12, 1, 5, tzinfo=timezone.utc)
CELLS = np.array([6, 0])
NORTH = np.zeros(2)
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


def fetch_row(valid, cells, grid_north, http, cfg, newest_cycle=None):
    rows = points.fetch_rows(valid, {"": cells}, {"": grid_north}, http, cfg, newest_cycle)
    return rows and rows[""]


def a_row(valid=VALID, **kw):
    http = FakeHttp()
    publish(http, valid, 1, **kw)
    return fetch_row(valid, CELLS, NORTH, http, fake_config())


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
    row = fetch_row(VALID, CELLS, NORTH, http, fake_config())
    assert row.lead_h == 2 and row.cycle == VALID - timedelta(hours=2)
    np.testing.assert_allclose(row.precip_mm, [3.0, 3.0], atol=0.01)


def test_nan_temperature_falls_back_too():
    http = FakeHttp()
    publish(http, VALID, 1, t2m=np.nan)
    publish(http, VALID, 2, t2m=275.15)
    row = fetch_row(VALID, CELLS, NORTH, http, fake_config())
    assert row.lead_h == 2
    np.testing.assert_allclose(row.t2m_c, [2.0, 2.0], atol=0.01)


def test_missing_freezing_level_is_kept_as_nan():
    row = a_row(z0c=np.nan)
    assert row.lead_h == 1 and np.isnan(row.z0c_m).all()


def test_nothing_published_gives_none():
    assert fetch_row(VALID, CELLS, NORTH, FakeHttp(), fake_config()) is None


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
    assert found["baldy"]["grid_north_deg"] == pytest.approx(0.0, abs=0.01)
    assert found["baldy"]["lat"] == pytest.approx(34.1) and found["baldy"]["lon"] == pytest.approx(-117.8)


def test_cells_file_round_trips(tmp_path):
    path = tmp_path / "hrrr_cells.json"
    points.save_cells(
        path,
        "baldy",
        {
            "baldy": {"cell": 6, "lat": 34.1, "lon": -117.8, "ground_m": 2100.0, "grid_north_deg": -12.5},
            "harwood": {"cell": 7, "lat": 34.1, "lon": -117.7, "ground_m": 2200.0, "grid_north_deg": -12.4},
        },
    )
    points.save_cells(path, "gorgonio", {"jepson": {"cell": 1, "lat": 34.0, "lon": -116.8, "ground_m": 2900.0, "grid_north_deg": -11.0}})
    cells, ground, north = points.load_cells(path, "baldy", SLUGS)
    assert list(cells) == [6, 7] and list(ground) == [2100.0, 2200.0] and list(north) == [-12.5, -12.4]
    with pytest.raises(ValueError, match="pine"):
        points.load_cells(path, "baldy", ["baldy", "pine"])


def test_append_returns_the_row_as_archived(tmp_path):
    fresh = a_row(t2m=273.15 + 1.23456)
    stored = points.append_row(tmp_path, "baldy", SLUGS, fresh)
    assert list(stored.t2m_c) == [1.23, 1.23]
    again = points.append_row(tmp_path, "baldy", SLUGS, a_row(t2m=280.0))
    assert list(again.t2m_c) == [1.23, 1.23]
    assert list(points.load_rows(tmp_path, "baldy", VALID, VALID)[0].t2m_c) == [1.23, 1.23]


def test_winds_are_turned_from_the_grid_to_true_north():
    http = FakeHttp()
    publish(http, VALID, 1)
    row = fetch_row(VALID, CELLS, np.full(2, -12.55), http, fake_config())
    np.testing.assert_allclose(row.u700_ms, [9.76, 9.76], atol=0.01)
    np.testing.assert_allclose(row.v700_ms, [2.17, 2.17], atol=0.01)


def test_a_broken_file_falls_back_to_the_next_cycle():
    http = FakeHttp()
    http.add(hrrr.url(BASE, VALID - timedelta(hours=1), 1), [f for f in fields(1) if f[0] != "APCP"])
    publish(http, VALID, 2, precip=3.0)
    row = fetch_row(VALID, CELLS, NORTH, http, fake_config())
    assert row.lead_h == 2
    np.testing.assert_allclose(row.precip_mm, [3.0, 3.0], atol=0.01)


def test_each_hrrr_record_lands_in_its_own_column():
    # names and levels as they appear in a real wrfsfcf01.idx
    records = {
        ("TMP", "2 m above ground"): (280.15, "t2m_c", 7.0),
        ("HGT", "0C isotherm"): (3100.0, "z0c_m", 3100.0),
        ("RH", "0C isotherm"): (55.0, "rh0c_pct", 55.0),
        ("TMP", "700 mb"): (270.15, "t700_c", -3.0),
        ("HGT", "700 mb"): (3050.0, "z700_m", 3050.0),
        ("UGRD", "700 mb"): (4.0, "u700_ms", 4.0),
        ("VGRD", "700 mb"): (-6.0, "v700_ms", -6.0),
        ("TMP", "500 mb"): (250.15, "t500_c", -23.0),
        ("HGT", "500 mb"): (5650.0, "z500_m", 5650.0),
        ("APCP", "surface"): (1.25, "precip_mm", 1.25),
        ("TCDC", "entire atmosphere"): (35.0, "cloud_pct", 35.0),
        ("DSWRF", "surface"): (420.0, "sw_wm2", 420.0),
    }
    http = FakeHttp()
    http.add(hrrr.url(BASE, VALID - timedelta(hours=1), 1), [
        (name, level, "0-1 hour acc fcst" if name == "APCP" else "1 hour fcst", np.full(N, raw))
        for (name, level), (raw, _, _) in records.items()
    ])
    row = fetch_row(VALID, CELLS, NORTH, http, fake_config())
    for raw, column, want in records.values():
        np.testing.assert_allclose(getattr(row, column), [want, want], atol=0.01, err_msg=column)


def test_an_old_hour_can_come_from_a_long_six_hourly_forecast():
    http = FakeHttp()
    valid = datetime(2026, 12, 2, 6, tzinfo=timezone.utc)
    publish(http, valid, 30)  # the 00Z cycle of the day before runs to 48 h
    row = fetch_row(valid, CELLS, NORTH, http, fake_config())
    assert row.lead_h == 30 and row.cycle.hour == 0


def test_hourly_cycles_are_not_asked_past_their_18_hours():
    http = FakeHttp()
    valid = datetime(2026, 12, 2, 6, tzinfo=timezone.utc)
    publish(http, valid, 29)  # a 01Z cycle has no hour 29
    assert fetch_row(valid, CELLS, NORTH, http, fake_config()) is None
    assert not any("t01z.wrfsfcf29" in u for u, _, _ in http.requests)


def test_day_file_carries_the_notice(tmp_path):
    points.append_row(tmp_path, "baldy", SLUGS, a_row())
    text = (tmp_path / "points" / "baldy" / "2026-12-01.json").read_text(encoding="utf-8")
    assert json.loads(text)["notice"] == config.NOTICE


def ramp_fields(lead):
    """Like fields(), but 2 m temperature rises one degree per grid cell, so cells can be told apart."""
    return [(n, lv, p, v + np.arange(N) if (n, lv) == hrrr.FIELDS["t2m"] else v) for n, lv, p, v in fields(lead)]


def test_two_areas_share_one_download():
    http = FakeHttp()
    http.add(hrrr.url(BASE, VALID - timedelta(hours=1), 1), ramp_fields(1))
    cells = {"baldy": np.array([6, 0]), "jacinto": np.array([3])}
    north = {"baldy": np.zeros(2), "jacinto": np.zeros(1)}
    rows = points.fetch_rows(VALID, cells, north, http, fake_config())
    np.testing.assert_allclose(rows["baldy"].t2m_c, [6.0, 0.0], atol=0.01)
    np.testing.assert_allclose(rows["jacinto"].t2m_c, [3.0], atol=0.01)
    assert rows["jacinto"].precip_mm.shape == (1,) and rows["baldy"].lead_h == 1
    assert [u for u, _, _ in http.requests].count(hrrr.url(BASE, VALID - timedelta(hours=1), 1) + ".idx") == 1


def test_each_area_gets_its_own_wind_rotation():
    http = FakeHttp()
    publish(http, VALID, 1)
    cells = {"a": np.array([0]), "b": np.array([1])}
    rows = points.fetch_rows(VALID, cells, {"a": np.zeros(1), "b": np.full(1, 90.0)}, http, fake_config())
    np.testing.assert_allclose([rows["a"].u700_ms[0], rows["a"].v700_ms[0]], [10.0, 0.0], atol=0.01)
    np.testing.assert_allclose([rows["b"].u700_ms[0], rows["b"].v700_ms[0]], [0.0, -10.0], atol=0.01)


def test_fetch_row_matches_fetch_rows():
    http = FakeHttp()
    http.add(hrrr.url(BASE, VALID - timedelta(hours=1), 1), ramp_fields(1))
    one = fetch_row(VALID, CELLS, NORTH, http, fake_config())
    many = points.fetch_rows(VALID, {"x": CELLS}, {"x": NORTH}, http, fake_config())["x"]
    for name in points.SOURCES:
        np.testing.assert_array_equal(getattr(one, name), getattr(many, name))


def test_no_area_gets_a_row_when_one_is_incomplete():
    http = FakeHttp()
    bad = [(n, lv, p, np.where(np.arange(N) == 3, np.nan, v) if (n, lv) == hrrr.FIELDS["t2m"] else v)
           for n, lv, p, v in fields(1)]
    http.add(hrrr.url(BASE, VALID - timedelta(hours=1), 1), bad)
    publish(http, VALID, 2)
    rows = points.fetch_rows(VALID, {"ok": np.array([0]), "hole": np.array([3])}, {"ok": np.zeros(1), "hole": np.zeros(1)},
                             http, fake_config())
    assert rows["ok"].lead_h == 2 and rows["hole"].lead_h == 2


def test_gap_is_filled_by_interpolation():
    before = a_row(datetime(2026, 12, 1, 3, tzinfo=timezone.utc), t2m=273.15, precip=2.0)
    after = a_row(datetime(2026, 12, 1, 7, tzinfo=timezone.utc), t2m=277.15, precip=2.0)
    filled = points.fill_gap(before, after)
    assert [r.valid.hour for r in filled] == [4, 5, 6]
    for r, want in zip(filled, (1.0, 2.0, 3.0)):
        np.testing.assert_allclose(r.t2m_c, [want, want], atol=0.01)
        assert (r.precip_mm == 0).all() and r.lead_h == 0 and r.cycle == r.valid


def test_a_gap_next_to_a_missing_freezing_level_stays_missing():
    before = a_row(datetime(2026, 12, 1, 3, tzinfo=timezone.utc), z0c=np.nan)
    after = a_row(datetime(2026, 12, 1, 5, tzinfo=timezone.utc))
    (only,) = points.fill_gap(before, after)
    assert np.isnan(only.z0c_m).all() and np.isfinite(only.t2m_c).all()


def test_adjacent_hours_have_no_gap():
    assert points.fill_gap(a_row(VALID), a_row(VALID + timedelta(hours=1))) == []


def test_filled_rows_round_trip(tmp_path):
    before, after = a_row(VALID), a_row(VALID + timedelta(hours=3), t2m=276.15)
    for r in [before, *points.fill_gap(before, after), after]:
        points.append_row(tmp_path, "baldy", SLUGS, r)
    back = points.load_rows(tmp_path, "baldy", VALID, VALID + timedelta(hours=3))
    assert [r.lead_h for r in back] == [1, 0, 0, 1]
    np.testing.assert_allclose(back[1].t2m_c, [1.0, 1.0], atol=0.01)
    assert back[1].cycle == back[1].valid


def test_every_field_is_split_to_its_own_area():
    http = FakeHttp()
    ramp = [(n, lv, p, v + np.arange(N)) for n, lv, p, v in fields(1)]
    http.add(hrrr.url(BASE, VALID - timedelta(hours=1), 1), ramp)
    cells = {"baldy": np.array([6, 0]), "jacinto": np.array([3])}
    north = {"baldy": np.zeros(2), "jacinto": np.zeros(1)}
    both = points.fetch_rows(VALID, cells, north, http, fake_config())
    for area in cells:
        alone = points.fetch_rows(VALID, {area: cells[area]}, {area: north[area]}, http, fake_config())[area]
        for name in points.SOURCES:
            np.testing.assert_array_equal(getattr(both[area], name), getattr(alone, name), err_msg=f"{area} {name}")


def test_a_missing_surface_file_is_read_from_the_pressure_file():
    http = FakeHttp()
    http.add(hrrr.url(BASE, VALID - timedelta(hours=1), 1, "wrfprs"), fields(1, t2m=275.15))
    http.add(hrrr.url(BASE, VALID - timedelta(hours=2), 2), fields(2, t2m=280.15))
    rows = points.fetch_rows(VALID, {"x": np.array([0])}, {"x": np.zeros(1)}, http, fake_config())
    assert rows["x"].lead_h == 1
    np.testing.assert_allclose(rows["x"].t2m_c, [2.0], atol=0.01)


def test_the_surface_file_is_preferred_when_both_exist():
    http = FakeHttp()
    publish(http, VALID, 1, t2m=273.15)
    http.add(hrrr.url(BASE, VALID - timedelta(hours=1), 1, "wrfprs"), fields(1, t2m=290.15))
    row = fetch_row(VALID, CELLS, NORTH, http, fake_config())
    np.testing.assert_allclose(row.t2m_c, [0.0, 0.0], atol=0.01)
    assert not any("wrfprs" in u for u, _, _ in http.requests)


def at(text):
    return datetime.strptime(text, "%Y-%m-%dT%H:%MZ").replace(tzinfo=timezone.utc)


def test_a_future_hour_comes_from_cycles_already_out():
    newest = at("2026-12-09T03:00Z")
    first = next(points._sources(at("2026-12-09T06:00Z"), fake_config(), newest))
    assert first == (newest, 3, "wrfsfc")


def test_past_18_hours_only_the_long_cycles_reach():
    newest = at("2026-12-09T03:00Z")
    first = next(points._sources(at("2026-12-10T05:00Z"), fake_config(), newest))
    assert first == (at("2026-12-09T00:00Z"), 29, "wrfsfc")


def test_no_cycle_reaches_past_48_hours():
    newest = at("2026-12-09T03:00Z")
    assert list(points._sources(at("2026-12-11T01:00Z"), fake_config(), newest)) == []


def test_without_a_newest_cycle_nothing_changes():
    valid = at("2026-12-09T06:00Z")
    assert next(points._sources(valid, fake_config())) == (at("2026-12-09T05:00Z"), 1, "wrfsfc")


def test_a_forecast_fetch_asks_for_no_cycle_after_the_newest():
    http = FakeHttp()
    valid, newest = at("2026-12-09T06:00Z"), at("2026-12-09T03:00Z")
    publish(http, valid, 1)
    publish(http, valid, 4)
    row = fetch_row(valid, CELLS, NORTH, http, fake_config(), newest_cycle=newest)
    assert row.lead_h == 4 and row.cycle == at("2026-12-09T02:00Z")
    assert not any(f"t{h:02d}z" in u for u, _, _ in http.requests for h in (4, 5))
    assert any("t03z.wrfsfcf03" in u for u, _, _ in http.requests)


def test_a_rounded_row_is_what_the_archive_hands_back(tmp_path):
    raw = plain_row(VALID, n=2, t2m_c=1.23456, precip_mm=0.126)
    np.testing.assert_array_equal(points.rounded(raw).t2m_c, [1.23, 1.23])
    kept = points.append_row(tmp_path, "baldy", SLUGS, raw)
    for name in points.SOURCES:
        np.testing.assert_array_equal(getattr(points.rounded(raw), name), getattr(kept, name))
    assert (points.rounded(raw).valid, points.rounded(raw).cycle, points.rounded(raw).lead_h) == (kept.valid, kept.cycle, 1)
