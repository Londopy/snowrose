import dataclasses
from datetime import datetime, timedelta, timezone

import numpy as np
import pytest
from socal_snowpack.params import load_params

from socal_snow import config, ensemble
from socal_snow.avy import daytable, members
from socal_snow.avy.weather import zone_days
from tests.rows import row

CFG = config.load_config()
PARAMS = load_params()
HOUR = timedelta(hours=1)
MIDNIGHT = datetime(2019, 2, 14, 8, tzinfo=timezone.utc)
GROUND = np.array([2000.0, 2300.0])
BANDS = np.array([1500.0, 2350.0, 3000.0])


def rows(n=48, **kw):
    return [row(MIDNIGHT + k * HOUR, n=2, **{"t2m_c": 1.0, "precip_mm": 1.0, "u700_ms": 10.0, **kw}) for k in range(n + 1)]


def run(rs, cfg=CFG, **kw):
    return members.member_days(rs, GROUND, BANDS, cfg, PARAMS, **kw)


def only(cfg=CFG, **spreads):
    """The settings with every spread off but those given."""
    e = dataclasses.replace(cfg.ensemble, **{"precip_sd": 0.0, "wind_sd": 0.0, "temp_c_per_km": 0.0, **spreads})
    level = 100.0 if "temp_c_per_km" in spreads else 1e-9
    return dataclasses.replace(cfg, ensemble=e, forcing=dataclasses.replace(cfg.forcing, snow_level_sd_m=level))


def test_the_first_member_is_the_plain_table_to_the_last_digit():
    rs = rows(z0c_m=2450.0)
    got = run(rs)
    assert len(got) == CFG.ensemble.members
    assert got[0] == zone_days(rs, GROUND, BANDS, CFG, PARAMS)
    assert all(m != got[0] for m in got[1:])


def test_the_days_can_start_when_the_ratings_do():
    rs = rows()
    assert run(rs, day_start_h=7)[0] == zone_days(rs, GROUND, BANDS, CFG, PARAMS, 7)


def test_the_members_wind_and_precipitation_are_each_a_factor_of_the_first():
    rs = rows(24, z0c_m=500.0)
    got = run(rs, only(wind_sd=0.2))
    z = np.array([ensemble.noise(r.valid, CFG) for r in rs[1:]])
    for m in (1, 7, 19):
        assert got[m][2].wind_mean_ms == pytest.approx(10 * np.exp(0.2 * z[:, 2, m]).mean())
        assert got[m][2].snow_mm == pytest.approx(24.0)
    got = run(rs, only(precip_sd=0.3))
    for m in (1, 7, 19):
        assert got[m][2].snow_mm == pytest.approx(np.exp(0.3 * z[:, 1, m] - 0.045).sum())
        assert got[m][2].wind_mean_ms == pytest.approx(10.0)


def test_a_member_with_a_higher_snow_level_is_warmer_by_as_much():
    rs = rows(24, precip_mm=0.0)
    got = run(rs, only(temp_c_per_km=6.5))
    z = np.array([ensemble.noise(r.valid, CFG)[0] for r in rs[1:]])
    for m in (1, 7, 19):
        warmer = got[m][0].t_mean_c - got[0][0].t_mean_c
        assert warmer == pytest.approx(6.5 * 0.1 * z[:, m].mean())
        assert got[m][2].t_mean_c - got[0][2].t_mean_c == pytest.approx(warmer)


def test_a_member_with_a_higher_snow_level_gets_more_rain():
    # the snow level sits on the middle band
    rs = rows(24, z0c_m=2600.0)
    got = run(rs, only(temp_c_per_km=6.5))
    lift = np.array([ensemble.noise(r.valid, CFG)[0] for r in rs[1:]]).mean(axis=0)
    high, low = int(np.argmax(lift)), int(np.argmin(lift))
    assert got[high][1].rain_mm > got[low][1].rain_mm + 5
    for m in range(CFG.ensemble.members):
        assert got[m][1].rain_mm + got[m][1].snow_mm == pytest.approx(24.0)


def test_the_spreads_grow_with_the_lead_and_the_first_member_does_not_move():
    rs = rows(24, precip_mm=0.0)
    near, far = run(rs, only(wind_sd=0.01)), run(rs, only(wind_sd=0.01), lead_h=[48] * 24)
    assert far[0] == near[0]
    for m in (1, 7):
        assert far[m][0].wind_mean_ms - 10 == pytest.approx(2 * (near[m][0].wind_mean_ms - 10), rel=0.05)


def test_a_hole_in_the_archive_makes_no_hour_in_any_member():
    rs = rows(24)
    del rs[10]
    assert {d.hours for m in run(rs) for d in m} == {22}


def test_a_members_table_reads_back_as_a_daily_table():
    reached = list(zip(("below", "near", "above"), BANDS))
    texts = [daytable.text(m, reached) for m in run(rows())]
    assert [list(daytable.series(t)) for t in texts] == [["below", "near", "above"]] * CFG.ensemble.members
