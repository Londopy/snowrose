import dataclasses
import json

import numpy as np
import pytest

from socal_snow import cli, config
from socal_snow.avy import nora, norway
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
