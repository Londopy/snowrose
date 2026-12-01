from datetime import datetime, timedelta, timezone

import numpy as np
import pytest
from socal_snowpack.grid import BANDS_M, NB
from socal_snowpack.params import load_params
from socal_snowpack.state import empty_state
from socal_snowpack.step import step

from socal_snow import config
from socal_snow.forcing import build_forcing, equation_of_time_min, pressure_hpa, wet_bulb_c
from tests.rows import row

CFG = config.load_config()
T0 = datetime(2026, 12, 1, 20, tzinfo=timezone.utc)
LON = -117.65

def forcing(ground=2000.0, n=1, prev=None, cur=None, **kw):
    prev = prev or row(T0, n, **kw)
    cur = cur or row(T0 + timedelta(hours=1), n, **kw)
    return build_forcing(prev, cur, np.full(n, ground), LON, CFG)


def band(m):
    return int(np.argmin(np.abs(BANDS_M - m)))


def test_pressure_at_700_mb_height():
    assert pressure_hpa(3012.0) == pytest.approx(700.0, abs=2.0)


def test_wet_bulb_saturated_is_the_air_temperature():
    assert wet_bulb_c(0.0, 100.0, 700.0, CFG) == pytest.approx(0.0, abs=0.01)


def test_wet_bulb_dry_air_is_colder():
    assert -4.0 < wet_bulb_c(0.0, 50.0, 700.0, CFG) < -3.2


def test_band_temperatures_follow_the_lapse():
    f = forcing(ground=2563.0)
    assert f.t_c.shape == (1, NB, 1)
    assert f.t_c[0, band(3050), 0] == pytest.approx(-3.17, abs=0.05)
    assert f.t_c[0, band(2150), 0] == pytest.approx(2.68, abs=0.05)


def test_lapse_is_clamped():
    f = forcing(ground=2150.0, t700_c=-10.0, t500_c=-10.0)
    assert f.t_c[0, band(3050), 0] == pytest.approx(-0.003 * 900, abs=0.01)
    steep = forcing(ground=2150.0, t700_c=0.0, t500_c=-40.0)
    assert steep.t_c[0, band(3050), 0] == pytest.approx(-0.0095 * 900, abs=0.01)


def test_saturated_storm_snow_level():
    assert forcing().snow_level_m[0, 0, 0] == pytest.approx(2350.0, abs=1.0)


def test_dry_air_lowers_the_snow_level():
    assert forcing(rh0c_pct=50.0).snow_level_m[0, 0, 0] < 1850.0


def test_freezing_level_below_ground_is_finite():
    f = forcing(ground=2563.0, t2m_c=-3.0, z0c_m=np.nan, rh0c_pct=np.nan, precip_mm=2.0)
    assert f.snow_level_m[0, 0, 0] < 2563.0
    for name in ("t_c", "precip_mm", "snow_level_m", "snow_level_sd_m", "wind_ms", "wind_from_deg", "cloud", "sw_down"):
        assert np.isfinite(getattr(f, name)).all(), name


def test_reported_freezing_level_under_the_ground_is_ignored():
    below = forcing(ground=2563.0, t2m_c=-3.0, z0c_m=2000.0)
    missing = forcing(ground=2563.0, t2m_c=-3.0, z0c_m=np.nan)
    assert below.snow_level_m[0, 0, 0] == pytest.approx(missing.snow_level_m[0, 0, 0])


def test_freezing_level_present_in_one_hour_only_is_used():
    prev = row(T0, z0c_m=np.nan, rh0c_pct=np.nan)
    assert forcing(prev=prev).snow_level_m[0, 0, 0] == pytest.approx(2350.0, abs=1.0)


def test_instant_fields_are_averaged_and_precip_is_not():
    prev = row(T0, t2m_c=0.0, precip_mm=0.0, sw_wm2=100.0, cloud_pct=0.0)
    cur = row(T0 + timedelta(hours=1), t2m_c=2.0, precip_mm=4.0, sw_wm2=300.0, cloud_pct=50.0)
    f = build_forcing(prev, cur, np.array([BANDS_M[1]]), LON, CFG)
    assert f.t_c[0, 1, 0] == pytest.approx(1.0)
    assert f.precip_mm[0, 0, 0] == 4.0
    assert f.sw_down[0, 0, 0] == 200.0
    assert f.cloud[0, 0, 0] == 0.25


def test_wind_from_the_west():
    f = forcing(u700_ms=10.0)
    assert f.wind_ms[0, 0, 0] == pytest.approx(10.0)
    assert f.wind_from_deg[0, 0, 0] == pytest.approx(270.0)


def test_wind_from_the_north():
    f = forcing(v700_ms=-8.0)
    assert f.wind_ms[0, 0, 0] == pytest.approx(8.0)
    assert f.wind_from_deg[0, 0, 0] % 360 == pytest.approx(0.0)


def test_solar_time_at_baldy():
    f = forcing()
    assert f.doy == 335
    # 20:00Z less 7.84 h of longitude is 12:09 mean solar time; the sun runs about 11 minutes fast on 1 December
    assert f.hour == pytest.approx(12.157 + 11.0 / 60, abs=0.03)


def test_solar_date_rolls_back():
    start = datetime(2027, 1, 1, 3, tzinfo=timezone.utc)
    f = build_forcing(row(start), row(start + timedelta(hours=1)), np.array([2000.0]), LON, CFG)
    assert f.doy == 365
    assert f.hour == pytest.approx(19.157 - 3.0 / 60, abs=0.03)


def test_snow_level_uncertainty_is_the_configured_500_ft():
    assert forcing().snow_level_sd_m == pytest.approx(150.0)


def test_forcing_steps_the_model():
    p = load_params()
    f = forcing(n=7, precip_mm=2.0, z0c_m=1500.0, t2m_c=-4.0, ground=2400.0)
    state, out = step(empty_state((7,), p), f, p)
    assert out.storm.shape == (7, NB, 8)
    assert (out.snow_mm > 1.9).all()
    assert np.isfinite(out.swe_mm).all()


def test_wet_bulb_is_closer_to_the_air_temperature_at_higher_pressure():
    assert wet_bulb_c(0.0, 50.0, 1000.0, CFG) > wet_bulb_c(0.0, 50.0, 700.0, CFG) + 0.3


def test_humidity_at_a_freezing_level_under_the_ground_is_ignored():
    dry = forcing(ground=2563.0, t2m_c=-3.0, z0c_m=2000.0, rh0c_pct=20.0)
    wet = forcing(ground=2563.0, t2m_c=-3.0, z0c_m=2000.0, rh0c_pct=100.0)
    assert dry.snow_level_m[0, 0, 0] == pytest.approx(wet.snow_level_m[0, 0, 0])


def test_equation_of_time_matches_the_almanac():
    assert equation_of_time_min(307) == pytest.approx(16.4, abs=1.0)  # 3 November, sun fast
    assert equation_of_time_min(42) == pytest.approx(-14.2, abs=1.0)  # 11 February, sun slow
    assert abs(equation_of_time_min(105)) < 1.5  # mid April, near zero


def test_each_peak_uses_its_own_ground_height():
    f = build_forcing(row(T0, 2), row(T0 + timedelta(hours=1), 2), np.array([2150.0, 3050.0]), LON, CFG)
    assert f.t_c[0, band(2150), 0] == pytest.approx(0.0, abs=0.01)
    assert f.t_c[1, band(3050), 0] == pytest.approx(0.0, abs=0.01)
