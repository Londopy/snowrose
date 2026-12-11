import dataclasses
import json
import os
import shutil
from datetime import timedelta
from types import SimpleNamespace

import numpy as np
import pytest
from socal_snowpack.params import load_params
from socal_snowpack.state import empty_state

from socal_snow import config, ensemble, run
from socal_snow.forcing import build_forcing
from tests.test_run import CFG, GROUND, STAMP, START, ZONES, Feed, go, read, tree, weather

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


LINES = [20, 40, 70]


def hourly(**fields):
    blank = {key: np.zeros((3, 1, 5, 8)) for key in ("storm", "wind", "wet", "persistent", "surface")}
    return SimpleNamespace(**{**blank, **fields})


def test_agreement_is_the_share_of_members_on_the_published_level():
    storm = np.zeros((3, 1, 5, 8))
    storm[:, 0, 0, 0] = [0.5, 0.45, 0.1]
    storm[:, 0, 0, 1] = [0.2, 0.196, 0.9]
    storm[:, 0, 0, 2] = [0.1, 0.5, 0.9]
    surface = np.zeros((3, 1, 5, 8), int)
    surface[:, 0, 4, 7] = [3, 3, 4]
    got = ensemble.agreement(hourly(storm=storm, surface=surface), LINES, 100)
    assert sorted(got) == ["persistent", "storm", "surface", "wet", "wind"]
    assert got["storm"].shape == (1, 5, 8)
    # 0.196 is written as 20, which the page reads as the level 0.2 is on
    assert got["storm"][0, 0, :3].tolist() == [67, 67, 33]
    assert got["surface"][0, 4, 7] == 67
    assert got["wind"].min() == 100


def ens(data_dir, cache, forecast=None, stamp=STAMP):
    return ensemble.run_area("baldy", data_dir, cache, CFG, ZONES, GROUND, stamp, fetch_forecast=forecast)


def two_runs(folder, between=lambda cache: None, stamp=STAMP):
    """Hours 30 then 33 with the ensemble after each; returns what the second one published."""
    data, cache = folder / "data", folder / "cache"
    go(data, 30, forecast=Feed())
    ens(data, cache, Feed())
    go(data, 33, forecast=Feed())
    between(cache)
    ens(data, cache, Feed(), stamp)
    return tree(data, "ensemble", "index")


def spoil(cache, **changes):
    """Put an empty state in the cache, so that using it would show."""
    kept = ensemble.load_cache(cache, "baldy")
    blank = empty_state((M, 2), PARAMS)
    ensemble.save_cache(cache, "baldy", dataclasses.replace(kept, state=blank, **changes))


def test_the_first_run_publishes_only_the_newest_hour(tmp_path):
    go(tmp_path / "data", 30)
    ens(tmp_path / "data", tmp_path / "cache")
    found = tree(tmp_path / "data", "ensemble")
    hour = os.path.join("ensemble", "baldy", "2026-11-02", "06.json")
    assert sorted(found) == sorted([hour, os.path.join("ensemble", "baldy", "latest.json")])
    doc = json.loads(found[hour])
    assert doc == json.loads(found[os.path.join("ensemble", "baldy", "latest.json")])
    assert (doc["schema"], doc["notice"], doc["area"], doc["valid"]) == (1, config.NOTICE, "baldy", "2026-11-02T06:00Z")
    assert doc["model"] == STAMP and doc["members"] == M and doc["confidence"] == {"high": 80, "medium": 60}
    assert list(doc["peaks"]) == ["baldy", "thunder"]
    for peak in doc["peaks"].values():
        assert sorted(peak) == ["persistent", "storm", "surface", "wet", "wind"]
        assert all(len(v) == 40 and all(isinstance(n, int) and 0 <= n <= 100 for n in v) for v in peak.values())
    # twelve hours of snow on a 150 m spread of snow level: the members cannot all agree everywhere
    assert min(min(v) for peak in doc["peaks"].values() for v in peak.values()) < 100


def test_the_index_is_logged_beside_each_hour_under_its_label(tmp_path):
    found = two_runs(tmp_path)
    logged = sorted(name for name in found if name.startswith("index") and "2026-11-02" in name)
    assert [os.path.basename(h) for h in logged] == ["06.json", "07.json", "08.json", "09.json"]
    doc = json.loads(found[os.path.join("index", "baldy", "latest.json")])
    assert doc["label"] == "MODEL INDEX - simulated, not a forecast" and doc["notice"] == config.NOTICE
    assert (doc["schema"], doc["area"], doc["valid"], doc["model"], doc["members"]) == (1, "baldy", "2026-11-02T09:00Z", STAMP, M)
    assert list(doc["peaks"]) == ["baldy", "thunder"]
    assert all(len(v) == 40 and set(v) <= {0, 1, 2, 3, 4, 5} for v in doc["peaks"].values())
    # 24 mm of snow fell at every band less than two days before: nothing may read 1
    assert 1 not in doc["peaks"]["baldy"]


def test_later_runs_publish_each_new_hour(tmp_path):
    found = two_runs(tmp_path)
    hours = sorted(name for name in found if name.startswith("ensemble") and "2026-11-02" in name)
    assert {json.loads(found[h])["since"] for h in hours} == {"2026-11-02T06:00Z"}
    assert [os.path.basename(h) for h in hours] == ["06.json", "07.json", "08.json", "09.json"]
    assert json.loads(found[os.path.join("ensemble", "baldy", "latest.json")])["valid"] == "2026-11-02T09:00Z"


def test_no_cache_gives_the_same_files_as_one(tmp_path):
    def lose(cache):
        shutil.rmtree(cache)

    assert two_runs(tmp_path / "kept") == two_runs(tmp_path / "lost", lose)


def _cut_short(cache):
    path = cache / "baldy.npz"
    path.write_bytes(path.read_bytes()[:2000])


def _empty(cache):
    (cache / "baldy.npz").write_bytes(b"")


def _not_a_cache(cache):
    (cache / "baldy.npz").write_bytes(b"not a cache at all")


def _without(name):
    def drop(cache):
        path = cache / "baldy.npz"
        with np.load(path) as z:
            kept = {k: z[k] for k in z.files if k != name}
        np.savez_compressed(path, **kept)

    return drop


@pytest.mark.parametrize("damage", [_cut_short, _empty, _not_a_cache, _without("recent_snow_mm"), _without("swe_mm")])
def test_a_cache_that_cannot_be_read_is_thrown_away(tmp_path, damage):
    def lose(cache):
        shutil.rmtree(cache)

    assert two_runs(tmp_path / "a", damage) == two_runs(tmp_path / "b", lose)


def test_the_cache_is_what_a_run_starts_from(tmp_path):
    # the check on the three tests below: a spoiled cache that is used does change the files
    assert two_runs(tmp_path / "kept") != two_runs(tmp_path / "spoiled", spoil)


def test_a_cache_from_another_model_is_thrown_away(tmp_path):
    other = {**STAMP, "params": "cccc"}

    def lose(cache):
        shutil.rmtree(cache)

    assert two_runs(tmp_path / "spoiled", spoil, other) == two_runs(tmp_path / "lost", lose, other)


def test_a_cache_ahead_of_the_archive_is_thrown_away(tmp_path):
    def ahead(cache):
        spoil(cache, valid=START + timedelta(hours=40))

    def lose(cache):
        shutil.rmtree(cache)

    assert two_runs(tmp_path / "ahead", ahead) == two_runs(tmp_path / "lost", lose)


def test_an_hour_file_is_never_rewritten(tmp_path):
    data, cache = tmp_path / "data", tmp_path / "cache"
    go(data, 30)
    ens(data, cache)
    path = data / "ensemble" / "baldy" / "2026-11-02" / "06.json"
    path.write_text("kept\n", encoding="utf-8")
    shutil.rmtree(cache)
    go(data, 31)
    ens(data, cache)
    assert path.read_text(encoding="utf-8") == "kept\n"
    assert (data / "ensemble" / "baldy" / "2026-11-02" / "07.json").exists()


def test_the_outlook_says_how_far_the_runs_agree_on_each_day(tmp_path):
    data = tmp_path / "data"
    go(data, 33, forecast=Feed())
    ens(data, tmp_path / "cache", Feed())
    single = read(data / "outlook" / "baldy" / "latest.json")
    doc = read(data / "ensemble" / "baldy" / "outlook.json")
    assert (doc["issued"], doc["model"], doc["hours"]) == (single["issued"], STAMP, single["hours"])
    assert doc["confidence"] == {"high": 80, "medium": 60} and doc["members"] == M
    assert [d["day"] for d in doc["days"]] == [d["day"] for d in single["days"]]
    leads = [d["lead_h"] for d in doc["days"]]
    assert leads == sorted(leads) and leads[-1] == single["hours"]
    # the issue hour, 1 am local, is the first of its day, which has 23 forecast hours left
    assert leads[0] == 23
    for day in doc["days"]:
        assert list(day["peaks"]) == ["baldy", "thunder"]
        for peak in day["peaks"].values():
            assert sorted(peak) == ["persistent", "storm", "wet", "wind"]
            assert all(len(v) == 40 and all(0 <= n <= 100 for n in v) for v in peak.values())


def test_no_outlook_without_the_published_one(tmp_path):
    data = tmp_path / "data"
    go(data, 33)
    ens(data, tmp_path / "cache", Feed())
    assert not (data / "ensemble" / "baldy" / "outlook.json").exists()


def test_nothing_is_published_before_the_first_hour(tmp_path):
    ens(tmp_path / "data", tmp_path / "cache")
    assert tree(tmp_path / "data", "ensemble") == {}
