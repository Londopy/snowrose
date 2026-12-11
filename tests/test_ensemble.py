import dataclasses
from datetime import timedelta

import numpy as np
from socal_snowpack.params import load_params
from socal_snowpack.state import empty_state

from socal_snow import ensemble, run
from socal_snow.forcing import build_forcing
from tests.test_run import CFG, GROUND, START, ZONES, weather

PARAMS = load_params()
HOUR = timedelta(hours=1)
M = CFG.ensemble.members
STORM = START + 10 * HOUR


def forcing_at(valid):
    return build_forcing(weather(valid - HOUR), weather(valid), GROUND, float(np.mean(ZONES.lon)), CFG)


def sample(hour, days=2000):
    return np.stack([ensemble.noise(START + timedelta(days=d, hours=hour), CFG) for d in range(days)])


def test_member_zero_is_the_published_run():
    single = empty_state((2,), PARAMS)
    many = empty_state((M, 2), PARAMS)
    prev = weather(START)
    for h in range(1, 61):
        row = weather(START + h * HOUR)
        single, _, out = run.advance(single, prev, row, ZONES, GROUND, CFG, PARAMS)
        many, _, outs = ensemble.advance(many, prev, row, ZONES, GROUND, CFG, PARAMS)
        prev = row
    for field in dataclasses.fields(single):
        one, all_ = getattr(single, field.name), getattr(many, field.name)
        if isinstance(one, np.ndarray):
            member0 = all_[:, 0] if one.ndim == 4 else all_[0]
            np.testing.assert_array_equal(member0, one, err_msg=field.name)
    np.testing.assert_array_equal(outs.surface[0], out.surface)
    np.testing.assert_array_equal(outs.storm[0], out.storm)
    assert not np.array_equal(many.swe_mm[:, 1], many.swe_mm[:, 2])


def test_the_same_hour_gives_the_same_noise():
    valid = START + timedelta(days=12, hours=7)
    np.testing.assert_array_equal(ensemble.noise(valid, CFG), ensemble.noise(valid, CFG))
    assert ensemble.noise(valid, CFG).shape == (3, M)
    assert not np.array_equal(ensemble.noise(valid, CFG), ensemble.noise(valid + HOUR, CFG))
    assert (ensemble.noise(valid, CFG)[:, 0] == 0).all()


def test_noise_keeps_its_spread_between_days():
    for hour in (0, 6, 12):
        assert abs(sample(hour)[:, :, 1:].std() - 1) < 0.03


def test_noise_changes_slowly():
    a, b = ensemble.noise(STORM, CFG), ensemble.noise(STORM + HOUR, CFG)
    assert np.abs(a - b).max() < 0.3


def test_precipitation_is_not_biased():
    z1 = sample(6)[:, 1, 1:]
    wet = forcing_at(STORM)
    factors = []
    for d in range(0, 2000, 40):
        f = ensemble.perturb(wet, START + timedelta(days=d, hours=6), CFG)
        factors.append(f.precip_mm[1:, 0, 0, 0] / wet.precip_mm[0, 0, 0])
    sd = CFG.ensemble.precip_sd
    assert abs(np.exp(sd * z1 - sd**2 / 2).mean() - 1) < 0.02
    assert abs(np.mean(factors) - 1) < 0.1


def test_a_higher_snow_level_member_is_warmer():
    base = forcing_at(STORM)
    f = ensemble.perturb(base, STORM, CFG)
    z0 = ensemble.noise(STORM, CFG)[0]
    up, down = int(np.argmax(z0)), int(np.argmin(z0))
    assert f.snow_level_m[up, 0, 0, 0] > base.snow_level_m[0, 0, 0] > f.snow_level_m[down, 0, 0, 0]
    assert (f.t_c[up] > base.t_c).all() and (f.t_c[down] < base.t_c).all()
    lift_m = f.snow_level_m[up, 0, 0, 0] - base.snow_level_m[0, 0, 0]
    np.testing.assert_allclose(lift_m, CFG.forcing.snow_level_sd_m * z0[up])
    np.testing.assert_allclose(f.t_c[up] - base.t_c, lift_m / 1000 * CFG.ensemble.temp_c_per_km)
    np.testing.assert_array_equal(f.t_c[0], base.t_c)
    assert f.snow_level_sd_m[0].item() == CFG.forcing.snow_level_sd_m
    assert (f.snow_level_sd_m[1:] == 0).all()


def test_spread_doubles_by_48_hours_ahead():
    base = forcing_at(STORM)
    now = ensemble.perturb(base, STORM, CFG)
    later = ensemble.perturb(base, STORM, CFG, lead_h=CFG.ensemble.lead_doubles_h)
    lift = lambda f: f.snow_level_m[:, 0, 0, 0] - base.snow_level_m[0, 0, 0]  # noqa: E731
    np.testing.assert_allclose(lift(later), 2 * lift(now))
    np.testing.assert_allclose(np.log(later.wind_ms[1:] / base.wind_ms), 2 * np.log(now.wind_ms[1:] / base.wind_ms))


def test_every_peak_gets_the_same_shift():
    base = forcing_at(STORM)
    f = ensemble.perturb(base, STORM, CFG)
    for name in ("precip_mm", "wind_ms"):
        ratio = getattr(f, name) / getattr(base, name)
        np.testing.assert_allclose(ratio[:, 0], ratio[:, 1])
    shift = f.snow_level_m - base.snow_level_m
    np.testing.assert_allclose(shift[:, 0], shift[:, 1])
