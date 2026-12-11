import dataclasses
import os
from types import SimpleNamespace

import numpy as np

from socal_snow import config, dangerindex

CFG = config.load_config()
IDX = CFG.index
M = CFG.ensemble.members
ZONE = (1, 5, 8)


def recent(**changes):
    return dataclasses.replace(dangerindex.start(1, CFG), **changes)


def snow(total_mm):
    a = np.zeros((IDX.snow_floor_h, 1, 5))
    a[[0, -1], 0, 2] = total_mm / 2
    return a


def blown(hours):
    a = np.zeros((IDX.snow_floor_h, *ZONE), bool)
    a[:hours, 0, 2, 3] = True
    return a


def test_new_snow_floors_its_band_for_two_days():
    assert dangerindex.floors(recent(snow_mm=snow(IDX.snow_floor_mm)), CFG)[0, 2].all()
    assert not dangerindex.floors(recent(snow_mm=snow(IDX.snow_floor_mm)), CFG)[0, 1].any()
    assert not dangerindex.floors(recent(snow_mm=snow(IDX.snow_floor_mm - 0.1)), CFG).any()


def test_hours_of_strong_wind_on_dry_snow_floor_the_zone():
    floored = dangerindex.floors(recent(blown=blown(IDX.wind_floor_hours)), CFG)
    assert floored[0, 2, 3] and floored.sum() == 1
    assert not dangerindex.floors(recent(blown=blown(IDX.wind_floor_hours - 1)), CFG).any()


def test_rain_on_snow_floors_the_zone():
    wet = np.zeros(ZONE, bool)
    wet[0, 1, 4] = True
    floored = dangerindex.floors(recent(rain_on_snow=wet), CFG)
    assert floored[0, 1, 4] and floored.sum() == 1


def test_the_first_warm_day_after_a_storm_floors_its_band():
    warm = np.full((1, 5), np.inf)
    warm[0, 3] = IDX.warm_floor_h - 1
    assert dangerindex.floors(recent(warm_h=warm), CFG)[0, 3].all()
    assert dangerindex.floors(recent(warm_h=warm), CFG).sum() == 8
    warm[0, 3] = IDX.warm_floor_h
    assert not dangerindex.floors(recent(warm_h=warm), CFG).any()


def hour(t_c=-5.0, precip=0.0, snow_mm=0.0, wind=0.0, dry=0.0, swe=0.0):
    forcing = SimpleNamespace(t_c=np.full((1, 5, 1), t_c), precip_mm=np.full((1, 1, 1), precip), wind_ms=np.full((1, 1, 1), wind))
    out = SimpleNamespace(snow_mm=np.full(ZONE, snow_mm), swe_mm=np.full(ZONE, swe))
    return forcing, out, SimpleNamespace(dry_mm=np.full(ZONE, dry))


def run(*hours):
    r = dangerindex.start(1, CFG)
    for h in hours:
        r = dangerindex.update(r, *h, CFG)
    return r


def test_snowfall_leaves_the_window_after_two_days():
    storm = [hour(precip=5.0, snow_mm=5.0, swe=5.0)] * 3
    quiet = [hour(swe=15.0)]
    assert dangerindex.floors(run(*storm, *quiet * (IDX.snow_floor_h - 3)), CFG).all()
    assert not dangerindex.floors(run(*storm, *quiet * (IDX.snow_floor_h - 2)), CFG).any()


def test_wind_counts_only_with_dry_snow_to_move():
    assert dangerindex.floors(run(*[hour(wind=IDX.wind_floor_ms, dry=3.0, swe=3.0)] * IDX.wind_floor_hours), CFG).all()
    assert not dangerindex.floors(run(*[hour(wind=IDX.wind_floor_ms, swe=3.0)] * IDX.wind_floor_hours), CFG).any()
    assert not dangerindex.floors(run(*[hour(wind=IDX.wind_floor_ms - 0.1, dry=3.0, swe=3.0)] * IDX.wind_floor_hours), CFG).any()


def test_rain_counts_only_on_snow_and_only_while_it_falls():
    rain = hour(t_c=2.0, precip=1.0, swe=20.0)
    assert dangerindex.floors(run(rain), CFG).all()
    assert not dangerindex.floors(run(hour(t_c=2.0, precip=1.0)), CFG).any()
    assert not dangerindex.floors(run(rain, hour(t_c=-2.0, swe=20.0)), CFG).any()


def test_the_warm_floor_starts_at_the_first_thaw_after_a_storm_and_lasts_a_day():
    storm = [hour(precip=5.0, snow_mm=5.0, swe=5.0)] * 3
    cold = [hour(swe=15.0)] * 60
    warm = hour(t_c=1.0, swe=15.0)
    assert not dangerindex.floors(run(*storm, *cold), CFG).any()
    assert dangerindex.floors(run(*storm, *cold, warm), CFG).all()
    assert dangerindex.floors(run(*storm, *cold, *[warm] * IDX.warm_floor_h), CFG).all()
    assert not dangerindex.floors(run(*storm, *cold, *[warm] * (IDX.warm_floor_h + 1)), CFG).any()
    # a warm spell with no storm before it is not a warm-up after one
    assert not dangerindex.floors(run(warm), CFG).any()
    # and the second thaw after the same storm is not the first
    again = [*storm, *cold, *[warm] * (IDX.warm_floor_h + 1), *cold, warm]
    assert not dangerindex.floors(run(*again), CFG).any()


def test_no_page_reads_or_names_the_index():
    src = os.path.join(os.path.dirname(__file__), "..", "site", "src")
    for name in os.listdir(src):
        with open(os.path.join(src, name), encoding="utf-8") as f:
            text = f.read()
        assert "index/" not in text and "MODEL INDEX" not in text, name


def levels_of(*values):
    a = np.ones((M, *ZONE), int)
    a[:, 0, 0, 0] = values
    return a


def out_with(top):
    quiet = np.zeros((M, *ZONE))
    high = quiet.copy()
    high[:, 0, 0, 0] = top
    return SimpleNamespace(storm=quiet, wind=high, wet=quiet, persistent=quiet)


def test_a_members_level_is_from_its_highest_problem():
    tops = [0.0, 0.19, 0.2, 0.44, 0.45, 0.74, 0.75, 0.99, 1.0, 1.0] * 2
    got = dangerindex.members_level(out_with(tops), CFG)
    assert got.shape == (M, *ZONE)
    assert got[:10, 0, 0, 0].tolist() == [1, 1, 2, 2, 3, 3, 4, 4, 5, 5]
    assert (got[:, 0, 1] == 1).all()


def test_the_16th_of_20_members_sets_the_level():
    none = np.zeros(ZONE, bool)
    assert dangerindex.index(levels_of(*[2] * 15, *[3] * 5), none, False, CFG)[0, 0, 0] == 3
    assert dangerindex.index(levels_of(*[2] * 16, *[3] * 4), none, False, CFG)[0, 0, 0] == 2
    # whichever members they are
    assert dangerindex.index(levels_of(*[3] * 5, *[2] * 15), none, False, CFG)[0, 0, 0] == 3


def test_a_floor_lifts_one_to_two_and_nothing_else():
    floored = np.zeros(ZONE, bool)
    floored[0, 0, :2] = True
    levels = levels_of(*[3] * 20)
    levels[:, 0, 0, 1] = 1
    got = dangerindex.index(levels, floored, False, CFG)
    assert got[0, 0, :3].tolist() == [3, 2, 1]


def test_wide_disagreement_gives_no_index():
    none = np.zeros(ZONE, bool)
    # the 4th member is at 1 and the 16th at 3: two apart
    assert dangerindex.index(levels_of(*[1] * 4, *[2] * 11, *[3] * 5), none, False, CFG)[0, 0, 0] == 0
    assert dangerindex.index(levels_of(*[1] * 3, *[2] * 12, *[3] * 5), none, False, CFG)[0, 0, 0] == 3
    assert dangerindex.index(levels_of(*[1] * 4, *[2] * 11, *[3] * 5), none, False, CFG)[0, 0, 1] == 1


def test_stale_weather_gives_no_index():
    assert (dangerindex.index(levels_of(*[3] * 20), np.zeros(ZONE, bool), True, CFG) == 0).all()
