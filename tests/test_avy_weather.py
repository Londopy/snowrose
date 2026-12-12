from datetime import date, datetime, timedelta, timezone

import numpy as np
import pytest
from socal_snowpack.params import load_params

from socal_snow import config
from socal_snow.avy.weather import band_hour, zone_days
from tests.rows import row

CFG = config.load_config()
PARAMS = load_params()
HOUR = timedelta(hours=1)
# 08:00Z is local midnight at UTC-8
MIDNIGHT = datetime(2019, 2, 14, 8, tzinfo=timezone.utc)
GROUND = np.array([2000.0])
BANDS = np.array([1500.0, 2350.0, 3000.0])


def hour(**kw):
    return band_hour(row(MIDNIGHT, **kw), row(MIDNIGHT + HOUR, **kw), GROUND, BANDS, CFG, PARAMS)


def test_band_temperatures_follow_the_lapse_from_the_model_ground():
    h = hour(t2m_c=1.0)
    assert h.t_c.shape == (1, 3)
    assert h.t_c[0, 2] == pytest.approx(1.0 - 6.5, abs=0.05)
    assert h.t_c[0, 0] == pytest.approx(1.0 + 3.25, abs=0.05)


def test_precipitation_is_snow_above_the_snow_level_and_rain_below():
    # saturated air with the freezing level at 2600 m puts the snow level 250 m lower, on the middle band
    h = hour(precip_mm=10.0)
    assert h.snow_mm[0].tolist() == pytest.approx([0.0, 5.0, 10.0])
    assert h.rain_mm[0].tolist() == pytest.approx([10.0, 5.0, 0.0])


def test_a_dry_hour_has_neither():
    h = hour()
    assert not h.snow_mm.any() and not h.rain_mm.any()


def test_wind_is_the_700_mb_wind_and_where_it_blows_from():
    h = hour(u700_ms=10.0)
    assert h.wind_ms[0] == pytest.approx(10.0)
    assert h.wind_from_deg[0] == pytest.approx(270.0)


def rows(start, n, **kw):
    return [row(start + k * HOUR, **kw) for k in range(n + 1)]


def test_a_full_local_day_adds_up():
    days = zone_days(rows(MIDNIGHT, 24, precip_mm=1.0, t2m_c=1.0, u700_ms=5.0, cloud_pct=50.0, sw_wm2=200.0),
                     GROUND, BANDS, CFG, PARAMS)
    assert {d.day for d in days} == {date(2019, 2, 14)}
    top = next(d for d in days if d.band == 2)
    low = next(d for d in days if d.band == 0)
    assert top.hours == 24
    assert top.snow_mm == pytest.approx(24.0) and top.rain_mm == pytest.approx(0.0)
    assert low.rain_mm == pytest.approx(24.0)
    assert top.t_max_c == pytest.approx(-5.5, abs=0.05) and top.t_min_c == pytest.approx(-5.5, abs=0.05)
    assert top.thaw_h == 0 and low.thaw_h == 24
    assert top.wind_mean_ms == pytest.approx(5.0) and top.wind_max_ms == pytest.approx(5.0)
    assert (top.wind_u_ms, top.wind_v_ms) == pytest.approx((5.0, 0.0))
    assert top.filled_h == 0
    assert top.cloud == pytest.approx(0.5) and top.sw_wm2 == pytest.approx(200.0)


def test_hours_are_cut_at_local_midnight_and_a_short_day_says_so():
    days = zone_days(rows(MIDNIGHT - 3 * HOUR, 27, precip_mm=1.0), GROUND, BANDS, CFG, PARAMS)
    by_day = {d.day: d for d in days if d.band == 2}
    assert by_day[date(2019, 2, 13)].hours == 3
    assert by_day[date(2019, 2, 13)].snow_mm == pytest.approx(3.0)
    assert by_day[date(2019, 2, 14)].hours == 24


def test_extremes_come_from_the_warmest_and_coldest_hours():
    series = rows(MIDNIGHT, 24)
    series[12] = row(MIDNIGHT + 12 * HOUR, t2m_c=8.0)
    series[13] = row(MIDNIGHT + 13 * HOUR, t2m_c=8.0)
    top = next(d for d in zone_days(series, GROUND, BANDS, CFG, PARAMS) if d.band == 2)
    assert top.t_max_c == pytest.approx(8.0 - 6.5, abs=0.05)
    assert top.t_min_c == pytest.approx(-6.5, abs=0.05)
    assert top.thaw_h == 1


def test_daily_wind_is_the_mean_vector_so_a_reversing_wind_cancels():
    series = rows(MIDNIGHT, 24, u700_ms=10.0)
    for k in range(13, 25):
        series[k] = row(MIDNIGHT + k * HOUR, u700_ms=-10.0)
    top = next(d for d in zone_days(series, GROUND, BANDS, CFG, PARAMS) if d.band == 2)
    assert abs(top.wind_u_ms) < 1.0 and top.wind_v_ms == pytest.approx(0.0)
    assert top.wind_mean_ms > 9.0


def test_a_southerly_is_from_180_at_its_own_speed():
    h = hour(v700_ms=10.0)
    assert h.wind_ms[0] == pytest.approx(10.0)
    assert h.wind_from_deg[0] == pytest.approx(180.0)


def test_precipitation_belongs_to_the_hour_ending_at_the_later_row():
    h = band_hour(row(MIDNIGHT, precip_mm=7.0), row(MIDNIGHT + HOUR, precip_mm=2.0), GROUND, BANDS, CFG, PARAMS)
    assert (h.snow_mm + h.rain_mm)[0].tolist() == pytest.approx([2.0, 2.0, 2.0])


def test_the_lapse_rate_comes_from_the_rows():
    # 700 to 500 mb 26 C apart over 2600 m is 10 C/km, clipped to the config's 9.5
    h = hour(t2m_c=0.0, t500_c=-28.0)
    assert h.t_c[0, 2] == pytest.approx(-9.5, abs=0.05)


def test_each_point_uses_its_own_ground_and_temperature():
    prev, cur = row(MIDNIGHT, n=2), row(MIDNIGHT + HOUR, n=2)
    for r in (prev, cur):
        r.t2m_c[:] = [0.0, 4.0]
    h = band_hour(prev, cur, np.array([2000.0, 3000.0]), BANDS, CFG, PARAMS)
    assert h.t_c[:, 2].tolist() == pytest.approx([-6.5, 4.0], abs=0.05)
    series = [prev, cur]
    top = next(d for d in zone_days(series, np.array([2000.0, 3000.0]), BANDS, CFG, PARAMS) if d.band == 2)
    assert top.t_mean_c == pytest.approx(-1.25, abs=0.05)


def test_thaw_counts_only_hours_above_freezing():
    series = rows(MIDNIGHT, 24, t2m_c=6.5)
    top = next(d for d in zone_days(series, GROUND, BANDS, CFG, PARAMS) if d.band == 2)
    assert top.t_mean_c == pytest.approx(0.0, abs=0.05)
    assert top.thaw_h in (0, 24)
    warm = next(d for d in zone_days(rows(MIDNIGHT, 24, t2m_c=7.5), GROUND, BANDS, CFG, PARAMS) if d.band == 2)
    assert warm.thaw_h == 24 and warm.t_mean_c == pytest.approx(1.0, abs=0.05)


def test_hours_made_up_to_fill_a_hole_are_counted():
    from dataclasses import replace

    series = rows(MIDNIGHT, 24, precip_mm=1.0)
    for k in (10, 11, 12):
        series[k] = replace(series[k], lead_h=0, precip_mm=np.zeros(1))
    top = next(d for d in zone_days(series, GROUND, BANDS, CFG, PARAMS) if d.band == 2)
    assert top.hours == 24
    assert top.filled_h == 3
    assert top.snow_mm == pytest.approx(21.0)


def test_rows_out_of_order_are_put_in_order():
    series = rows(MIDNIGHT, 24)
    top = next(d for d in zone_days(series[::-1], GROUND, BANDS, CFG, PARAMS) if d.band == 2)
    assert top.hours == 24


def test_points_are_averaged_and_the_strongest_wind_is_kept():
    def two(valid, wind):
        r = row(valid, n=2)
        r.u700_ms[:] = [wind, 3 * wind]
        return r

    series = [two(MIDNIGHT + k * HOUR, 4.0) for k in range(25)]
    top = next(d for d in zone_days(series, np.array([2000.0, 2000.0]), BANDS, CFG, PARAMS) if d.band == 2)
    assert top.wind_mean_ms == pytest.approx(8.0)
    assert top.wind_max_ms == pytest.approx(12.0)


def test_a_gap_in_the_rows_is_not_bridged():
    series = rows(MIDNIGHT, 5) + rows(MIDNIGHT + 10 * HOUR, 5)
    top = next(d for d in zone_days(series, GROUND, BANDS, CFG, PARAMS) if d.band == 2)
    assert top.hours == 10


def test_a_day_can_start_at_the_hour_the_rating_is_issued():
    # 27 hours from local midnight: 7 belong to the day before, 20 to the 14th
    days = zone_days(rows(MIDNIGHT, 27, precip_mm=1.0), GROUND, BANDS, CFG, PARAMS, day_start_h=7)
    top = [d for d in days if d.band == 2]
    assert [(d.day, d.hours) for d in top] == [(date(2019, 2, 13), 7), (date(2019, 2, 14), 20)]
    assert top[1].snow_mm == pytest.approx(20.0)
