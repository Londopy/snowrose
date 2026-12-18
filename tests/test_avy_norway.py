import csv
import dataclasses
import json
import math
from datetime import datetime, timezone

import numpy as np
import pytest
from socal_snowpack.params import load_params

from socal_snow import cli, config
from socal_snow.avy import daytable, nora, norway
from tests.dapserver import Server

CFG = config.load_config()
SMALL = dataclasses.replace(CFG, norway=dataclasses.replace(
    CFG.norway, grid_rows=40, grid_columns=30, points=3, apart_km=10.0, pause_s=0.0))
LAT, LON = np.meshgrid(61 + 0.027 * np.arange(40), 8 + 0.055 * np.arange(30), indexing="ij")
# the south-west half of the grid, as a triangle
HALF = np.array([[60.9, 7.9], [62.2, 7.9], [60.9, 9.8]])


def test_inside_follows_the_outline():
    got = norway.inside(HALF, LAT, LON)
    np.testing.assert_array_equal(got, LAT < 60.9 + 1.3 * (9.8 - LON) / 1.9)
    assert got.any() and not got.all()


def test_an_outline_with_a_level_edge_and_a_notch():
    notched = np.array([[61.0, 8.0], [62.0, 8.0], [62.0, 9.0], [61.5, 8.5], [61.0, 9.0]])
    lat, lon = np.array([61.5, 61.5, 61.9, 61.1, 61.5]), np.array([8.2, 8.8, 8.8, 8.8, 7.9])
    assert norway.inside(notched, lat, lon).tolist() == [True, False, True, True, False]


def test_points_are_the_highest_inside_and_apart():
    height = np.zeros(LAT.shape)
    height[5, 5], height[5, 6], height[20, 3], height[2, 12], height[38, 28] = 2000, 1990, 1500, 1200, 2400
    got = norway.high_cells(HALF, LAT, LON, height, SMALL)
    # the highest of all is outside, and the second highest is 3 km from the highest
    assert got == [(5, 5), (20, 3), (2, 12)]


def world():
    """Both weather files for February 2019 over the small grid, and the terrain."""
    hours = nora.month_times(2019, 2)
    n, shape = len(hours), (len(hours), 1, 40, 30)
    place = np.arange(40 * 30).reshape(40, 30)
    flat = np.ones(shape)
    fill = {"_FillValue": 9.96921e36}
    air = {"time": ("Float64", hours, {}), "air_temperature_2m": ("Float32", 263.15 + np.arange(n)[:, None, None, None] / 100 + place / 1000, fill),
           "relative_humidity_2m": ("Float32", 0.9 * flat, fill), "precipitation_amount_hourly": ("Float32", 0.5 * flat, fill),
           "low_type_cloud_area_fraction": ("Float32", 0.5 * flat, fill), "medium_type_cloud_area_fraction": ("Float32", 0.5 * flat, fill),
           "high_type_cloud_area_fraction": ("Float32", 0 * flat, fill)}
    levels = np.array([10, 20, 50, 100, 250, 500, 750])
    wind = {"time": ("Float64", hours, {}), "height": ("Int16", levels, {}),
            "wind_speed": ("Int16", np.broadcast_to(levels[None, :, None, None], (n, 7, 40, 30)), {"scale_factor": 0.01, "_FillValue": -32767}),
            "wind_direction": ("Int16", np.full((n, 7, 40, 30), 3600), {"scale_factor": 0.1, "_FillValue": -32767})}
    terrain = {"latitude": ("Float64", LAT, {}), "longitude": ("Float64", LON, {}), "ZS": ("Int16", place[None, None] * 10, {"scale_factor": 0.1})}
    c = CFG.norway
    return {c.air_url.format(month="201902"): air, c.wind_url.format(month="201902"): wind, c.terrain_url: terrain}


def fetched(files, **kw):
    return nora.fetch_month(Server(files, **kw), 2019, 2, [(5, 5), (20, 3)], SMALL, sleep=lambda s: None)


def test_a_month_comes_back_in_our_units_one_column_per_point():
    w = fetched(world())
    assert w.t2m_c.shape == (28 * 24, 2) and w.time[0] == 1548979200
    # cell (20, 3) is place 603 of the grid, hour 100
    assert w.t2m_c[100, 1] == pytest.approx(-10 + 1.0 + 0.603, abs=1e-3)
    assert w.rh_pct[0, 0] == pytest.approx(90) and w.precip_mm[0, 0] == 0.5
    assert w.cloud[0, 0] == pytest.approx(0.75)
    # the wind of the 500 m level, and due north is 0 and not 360
    assert (w.wind_ms == 5.0).all() and (w.wind_from_deg == 0).all()


def test_a_file_with_other_hours_or_other_levels_is_refused():
    files = world()
    air = files[CFG.norway.air_url.format(month="201902")]
    air["time"] = ("Float64", air["time"][1] + 3600, {})
    with pytest.raises(OSError, match="hours"):
        fetched(files)
    files = world()
    files[CFG.norway.wind_url.format(month="201902")]["height"] = ("Int16", np.array([10, 20, 50, 100, 250, 400, 750]), {})
    with pytest.raises(OSError, match="400 m"):
        fetched(files)


def test_a_leap_february_has_its_day_and_months_run_over_new_year():
    assert len(nora.month_times(2020, 2)) == 29 * 24
    assert nora.winter_months(2019)[0] == (2019, 11) and nora.winter_months(2019)[-1] == (2020, 4)


def test_a_saved_month_comes_back_and_only_for_the_same_points(tmp_path):
    w, path = fetched(world()), tmp_path / "lyngen" / "201902.npz"
    nora.save(path, w, [(5, 5), (20, 3)])
    np.testing.assert_array_equal(nora.load(path, [(5, 5), (20, 3)]).t2m_c, w.t2m_c)
    with pytest.raises(ValueError, match="other points"):
        nora.load(path, [(5, 5), (20, 4)])


def test_the_archive_command_skips_what_is_there_and_goes_month_by_month(tmp_path, monkeypatch, capsys):
    w, done = fetched(world()), []
    monkeypatch.setattr(cli, "_norway_cells", lambda asked: {"lyngen": [(5, 5), (20, 3)], "salten": [(1, 1), (2, 2)]})
    monkeypatch.setattr(cli.nora, "fetch_month", lambda http, y, m, cells, cfg: done.append((y, m, cells[0])) or w)
    argv = ["avy-norway-archive", "--data", str(tmp_path), "--first-winter", "2018", "--last-winter", "2018"]
    nora.save(nora.month_path(tmp_path, "lyngen", 2018, 12), w, [(5, 5), (20, 3)])
    assert cli.main(argv) == 0
    assert done[:4] == [(2018, 11, (5, 5)), (2018, 11, (1, 1)), (2018, 12, (1, 1)), (2019, 1, (5, 5))] and len(done) == 11
    done.clear()
    assert cli.main(argv) == 0 and done == []


def test_the_archive_carries_on_past_a_month_it_could_not_get_and_says_which(tmp_path, monkeypatch, capsys):
    w, regions, down = fetched(world()), {"lyngen": [(5, 5), (20, 3)], "salten": [(1, 1), (2, 2)]}, [True]

    def fetch(http, year, month, cells, cfg):
        if down and (year, month, cells[0]) == (2018, 12, (1, 1)):
            raise OSError("HTTP 404, after 5 tries")
        return w

    monkeypatch.setattr(cli, "_norway_cells", lambda asked: regions)
    monkeypatch.setattr(cli.nora, "fetch_month", fetch)
    argv = ["avy-norway-archive", "--data", str(tmp_path), "--first-winter", "2018", "--last-winter", "2018"]
    assert cli.main(argv) == 1
    said = capsys.readouterr().err
    assert "2018-12 salten: HTTP 404, after 5 tries" in said and "1 not fetched: 2018-12 salten" in said
    assert sorted(p.name for p in (tmp_path / "salten").iterdir()) == ["201811.npz", "201901.npz", "201902.npz", "201903.npz", "201904.npz"]
    down.clear()
    assert cli.main(argv) == 0
    for slug, cells in regions.items():
        assert len(list((tmp_path / slug).iterdir())) == 6
        nora.load(nora.month_path(tmp_path, slug, 2018, 12), cells)


def test_norways_servers_are_asked_again_after_a_404():
    assert cli._norway_http(CFG).retry_missing


def test_every_region_in_the_settings_has_its_points_on_file():
    with open(cli.AVY_NORWAY, encoding="utf-8") as f:
        doc = json.load(f)
    assert {slug: r["region"] for slug, r in doc.items()} == dataclasses.asdict(CFG.norway_regions)
    for slug, r in doc.items():
        assert len(r["points"]) == CFG.norway.points, slug
        assert all(p["ground_m"] > 300 for p in r["points"]), slug


def test_an_unknown_region_is_named():
    with pytest.raises(ValueError, match="narnia"):
        cli._norway_cells(["narnia"])


def test_find_points_puts_the_regions_outline_grid_and_heights_together():
    files = world()
    outline = " ".join(f"{a},{b}" for a, b in HALF)

    class Both(Server):
        def get(self, url):
            return json.dumps([{"Id": 7, "Polygon": [outline]}]).encode() if url.endswith("/Region/") else super().get(url)

    got = norway.find_points(Both(files), SMALL, {"here": 7})["here"]
    assert got["region"] == 7 and len(got["points"]) == 3
    top = got["points"][0]
    assert norway.inside(HALF, np.array([top["lat"]]), np.array([top["lon"]]))[0]
    assert top["ground_m"] == top["row"] * 30 + top["column"]
    with pytest.raises(ValueError, match="no region 8"):
        norway.find_points(Both(files), SMALL, {"there": 8})


GROUND, BANDS = np.array([1500.0, 1200.0]), np.array([500.0, 1500.0])


def steady(hours=72, start="2019-02-01T00:00", **kw):
    """The same weather every hour at two points."""
    t0 = datetime.fromisoformat(start).replace(tzinfo=timezone.utc).timestamp()
    values = {"t2m_c": -2.0, "rh_pct": 100.0, "precip_mm": 1.0, "cloud": 0.5, "wind_ms": 10.0, "wind_from_deg": 270.0, **kw}
    return nora.Weather(time=t0 + 3600.0 * np.arange(hours), **{k: np.full((hours, 2), v) for k, v in values.items()})


def by_day(w, band):
    return {d.day.isoformat(): d for d in nora.region_days(w, GROUND, BANDS, CFG, load_params()) if d.band == band}


def test_a_norwegian_day_runs_from_midnight_at_utc_plus_one():
    got = by_day(steady(), 1)
    assert {day: d.hours for day, d in got.items()} == {"2019-02-01": 23, "2019-02-02": 24, "2019-02-03": 24}


def test_temperature_falls_with_height_from_each_points_own_ground():
    high, low = by_day(steady(), 1)["2019-02-02"], by_day(steady(), 0)["2019-02-02"]
    # -2 C at 1500 m and at 1200 m, 6.5 C per km: -2 and -3.95 at 1500 m
    assert high.t_mean_c == pytest.approx((-2 - 3.95) / 2)
    assert low.t_mean_c == pytest.approx(high.t_mean_c + 6.5)


def test_it_snows_high_and_rains_low_and_dry_air_brings_the_snow_lower():
    # 2 C at the ground of 1500 and 1200 m puts freezing near 1800 and 1500 m
    wet, dry = steady(t2m_c=2.0, rh_pct=100.0), steady(t2m_c=2.0, rh_pct=40.0)
    assert by_day(wet, 0)["2019-02-02"].rain_mm == pytest.approx(24, abs=0.1)
    assert by_day(wet, 1)["2019-02-02"].snow_mm < by_day(dry, 1)["2019-02-02"].snow_mm
    assert by_day(steady(t2m_c=-8.0), 1)["2019-02-02"].snow_mm == pytest.approx(24, abs=0.1)


def test_wind_is_averaged_as_a_vector_and_blows_away_from_where_it_is_from():
    d = by_day(steady(), 1)["2019-02-02"]
    assert (d.wind_mean_ms, d.wind_u_ms, d.wind_v_ms) == pytest.approx((10, 10, 0))
    w = steady(wind_from_deg=0.0)
    w.wind_from_deg[::2] = 359.0
    north = by_day(w, 1)["2019-02-02"]
    assert north.wind_v_ms == pytest.approx(-10, abs=0.01) and north.wind_mean_ms == pytest.approx(10, abs=0.01)


def test_an_hour_with_a_gap_shortens_its_day_only():
    w = steady()
    w.precip_mm[30, 1] = np.nan
    assert {day: d.hours for day, d in by_day(w, 1).items()} == {"2019-02-01": 23, "2019-02-02": 22, "2019-02-03": 24}


def test_months_apart_are_not_joined_by_an_hour(tmp_path):
    nora.save(nora.month_path(tmp_path, "lyngen", 2019, 2), steady(48), [(1, 1), (2, 2)])
    nora.save(nora.month_path(tmp_path, "lyngen", 2019, 11), steady(48, "2019-11-01T00:00"), [(1, 1), (2, 2)])
    got = by_day(nora.load_all(tmp_path, "lyngen", [(1, 1), (2, 2)]), 1)
    assert [d.hours for d in got.values()] == [23, 24, 23, 24]


def test_norways_days_command_writes_a_table_the_features_can_read(tmp_path, monkeypatch, capsys):
    cells = cli._norway_cells(["jotunheimen"])["jotunheimen"]
    w = steady(24 * 8)
    w = nora.Weather(time=w.time, **{k: np.repeat(getattr(w, k)[:, :1], len(cells), axis=1) for k in
                                      ("t2m_c", "rh_pct", "precip_mm", "cloud", "wind_ms", "wind_from_deg")})
    nora.save(nora.month_path(tmp_path / "in", "jotunheimen", 2019, 2), w, cells)
    argv = ["avy-norway-days", "--data", str(tmp_path / "in"), "--out", str(tmp_path / "out"), "--region", "jotunheimen"]
    assert cli.main(argv) == 0
    s = daytable.series((tmp_path / "out" / "jotunheimen.csv").read_text(encoding="utf-8"))
    assert list(s) == ["below", "near", "above"]
    assert np.isnan(s["above"].values["sw_wm2"]).all() and s["above"].values["cloud"][3] == 0.5


FEB2 = datetime(2019, 2, 2, tzinfo=timezone.utc).timestamp()


def test_rain_stamped_23_utc_falls_on_that_norwegian_day():
    # the hour ending 23:00 UTC is 23:00 to midnight at UTC+1
    w = steady(t2m_c=5.0, precip_mm=0.0)
    w.precip_mm[23] = 6.0
    got = by_day(w, 0)
    assert got["2019-02-01"].rain_mm + got["2019-02-01"].snow_mm == pytest.approx(6.0)
    assert got["2019-02-02"].rain_mm + got["2019-02-02"].snow_mm == pytest.approx(0.0)


def test_an_hour_is_the_mean_of_the_two_instants_around_it():
    w = steady()
    late = w.time >= FEB2
    w.t2m_c[late], w.cloud[late], w.wind_ms[late] = 2.0, 1.0, 20.0
    got = by_day(w, 1)["2019-02-02"]
    # the first hour of 2 February has one instant of each; at 1500 m the two points read t2m and t2m - 1.95
    assert got.t_min_c == pytest.approx(0.0 - 1.95 / 2)
    assert got.cloud == pytest.approx((0.75 + 23 * 1.0) / 24)
    assert got.wind_mean_ms == pytest.approx((15 + 23 * 20) / 24)


def test_the_hours_humidity_is_the_mean_of_its_two_instants():
    stepped, even = steady(t2m_c=2.0, rh_pct=40.0, precip_mm=0.0), steady(t2m_c=2.0, rh_pct=70.0, precip_mm=0.0)
    stepped.rh_pct[stepped.time >= FEB2] = 100.0
    for w in (stepped, even):
        w.precip_mm[24] = 3.0
    snowed = by_day(even, 1)["2019-02-02"].snow_mm
    assert by_day(stepped, 1)["2019-02-02"].snow_mm == pytest.approx(snowed, abs=1e-9)
    damp = steady(t2m_c=2.0, precip_mm=0.0)
    damp.precip_mm[24] = 3.0
    assert by_day(damp, 1)["2019-02-02"].snow_mm != pytest.approx(snowed, abs=1e-3)


def test_a_tiny_negative_hourly_sum_reads_as_none():
    files = world()
    air = files[CFG.norway.air_url.format(month="201902")]
    kind, values, attrs = air["precipitation_amount_hourly"]
    air["precipitation_amount_hourly"] = (kind, values * 0 - 0.001, attrs)
    assert (fetched(files).precip_mm == 0).all()


def test_months_are_read_in_order_and_other_files_left_alone(tmp_path):
    cells = [(1, 1), (2, 2)]
    for year, month, days in ((2019, 1, 31), (2018, 12, 31), (2018, 11, 30)):
        nora.save(nora.month_path(tmp_path, "lyngen", year, month), steady(24 * days, f"{year}-{month:02d}-01T00:00"), cells)
    (tmp_path / "lyngen" / "notes.txt").write_text("x", encoding="utf-8")
    got = by_day(nora.load_all(tmp_path, "lyngen", cells), 1)
    assert got["2018-12-01"].hours == 24 and got["2019-01-01"].hours == 24


def test_points_are_kept_apart_by_ground_distance():
    east = 1 / (111.2 * math.cos(math.radians(61.0)))  # degrees of longitude in a kilometre
    lat, lon = np.full((1, 3), 61.0), 8.0 + east * np.array([[0.0, 8.0, 11.0]])
    box = np.array([[60.0, 7.0], [62.0, 7.0], [62.0, 9.0], [60.0, 9.0]])
    assert norway.high_cells(box, lat, lon, np.array([[3.0, 2.0, 1.0]]), SMALL) == [(0, 0), (0, 2)]


def test_norways_days_command_reads_each_regions_own_months_and_ground_and_moves_the_bands(tmp_path):
    regions, temps = ["jotunheimen", "lyngen"], {"jotunheimen": -2.0, "lyngen": -10.0}
    cells = cli._norway_cells(regions)
    with open(cli.AVY_NORWAY, encoding="utf-8") as f:
        places = json.load(f)
    with open(cli.AVY_NORWAY_TREELINE, encoding="utf-8") as f:
        heights = json.load(f)
    for slug in regions:
        w = steady(24 * 28, t2m_c=temps[slug])
        w = nora.Weather(time=w.time, **{k: np.repeat(getattr(w, k)[:, :1], len(cells[slug]), axis=1) for k in
                                          ("t2m_c", "rh_pct", "precip_mm", "cloud", "wind_ms", "wind_from_deg")})
        nora.save(nora.month_path(tmp_path / "in", slug, 2019, 2), w, cells[slug])
    argv = ["avy-norway-days", "--data", str(tmp_path / "in"), "--out", str(tmp_path / "out"), "--shift-m", "100",
            "--region", "jotunheimen", "--region", "lyngen"]
    assert cli.main(argv) == 0
    for slug in regions:
        ground = np.array([p["ground_m"] for p in places[slug]["points"]])
        with open(tmp_path / "out" / f"{slug}.csv", encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        for band, h in heights[slug]["bands_m"].items():
            day = [r for r in rows if r["band"] == band and r["date"] == "2019-02-10"]
            if h is None:
                assert day == []
                continue
            assert len(day) == 1 and float(day[0]["height_m"]) == round(h + 100)
            assert float(day[0]["t_mean_c"]) == pytest.approx((temps[slug] + 0.0065 * (ground - (h + 100))).mean(), abs=0.006)
