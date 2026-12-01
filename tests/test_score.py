from datetime import date, timedelta

import numpy as np
import pytest
from socal_snowpack.params import load_params

from socal_snow import config
from socal_snow.hindcast.events import Event
from socal_snow.hindcast.replay import Days
from socal_snow.hindcast.score import Run, baseline_flags, match, model_flags, skill
from socal_snow.zones import Zones

CFG = config.load_config()
P = load_params()
FIRST = date(2023, 1, 1)
SLUGS = ["baldy", "harwood", "dawson"]
N, SE, S = 0, 3, 4


def zones(n=3):
    cells = np.ones((n, 5, 8), np.int32)
    return Zones(
        slugs=SLUGS[:n],
        lat=np.zeros(n),
        lon=np.zeros(n),
        summit_m=np.zeros(n),
        cells=cells,
        horizon=np.zeros((n, 5, 8, 36), np.float32),
    )


def days(n_days=36, n_peaks=3):
    shape = (n_days, n_peaks, 5, 8)
    return Days(
        dates=[FIRST + timedelta(days=d) for d in range(n_days)],
        index={k: np.zeros(shape, np.float32) for k in ("storm", "wind", "wet", "persistent", "any")},
        ice=np.zeros(shape, bool),
        snowfall_mm=np.zeros(shape[:3], np.float32),
        swe_mm=np.zeros(shape, np.float32),
        filled_hours=np.zeros(n_days, int),
    )


def event(day, peak="baldy", aspects=(), elev_m=None, slack=0, tested=True, kind="avalanche", area="baldy"):
    return Event(
        id=f"e{day}-{peak}",
        kind=kind,
        date=FIRST + timedelta(days=day),
        date_slack_days=slack,
        area=area,
        peak=peak,
        aspects=tuple(aspects),
        elev_m=elev_m,
        problem=None,
        tested=tested,
        why_not=None if tested else "not run",
        summary="x",
        sources=("https://example.test",),
    )


def flag_at(*cells, n_days=36):
    f = np.zeros((n_days, 3, 5, 8), bool)
    for d, p, b, a in cells:
        f[d, p, b, a] = True
    return f


def test_flag_at_the_elevated_line():
    d = days()
    d.index["storm"][3, 0, 2, N] = 0.44
    d.index["storm"][4, 0, 2, N] = 0.45
    d.index["any"][:] = d.index["storm"]
    d.ice[7, 1, 3, S] = True
    flags = model_flags(d, P)
    assert set(flags) == {"storm", "wind", "wet", "persistent", "any", "ice"}
    assert not flags["storm"][3].any() and flags["storm"][4, 0, 2, N] and flags["storm"].sum() == 1
    assert flags["any"].sum() == 1 and flags["ice"].sum() == 1 and flags["ice"][7, 1, 3, S]


def test_baseline_flags_a_big_storm_and_two_days_after():
    d = days()
    d.snowfall_mm[10, 0, 3] = 20.0
    d.snowfall_mm[11, 0, 3] = 15.0
    b = baseline_flags(d, CFG)
    assert b.shape == (36, 3, 5, 8)
    assert [bool(b[day, 0, 3].all()) for day in range(9, 15)] == [False, False, True, True, True, False]
    assert b.sum() == 3 * 8


def test_baseline_ignores_a_small_storm():
    d = days()
    d.snowfall_mm[10, 0, 3] = 25.0
    d.snowfall_mm[13, 0, 3] = 25.0
    assert not baseline_flags(d, CFG).any()


def run_match(e, flag, d=None):
    d = d or days()
    return match(e, d, flag, flag.astype(np.float32), zones(), CFG)


def test_hit_within_a_day_of_the_date():
    for offset in (-1, 0, 1):
        out = run_match(event(10), flag_at((10 + offset, 0, 2, N)))
        assert out.status == "hit" and out.peak_hit and out.level == "peak" and out.zone_hit is None


def test_miss_two_days_out_or_on_another_peak():
    assert run_match(event(10), flag_at((12, 0, 2, N))).status == "miss"
    assert run_match(event(10), flag_at((10, 1, 2, N))).status == "miss"


def test_date_slack_widens_the_window():
    assert run_match(event(10, slack=2), flag_at((13, 0, 2, N))).status == "hit"
    assert run_match(event(10, slack=2), flag_at((14, 0, 2, N))).status == "miss"


def test_zone_hit_needs_the_right_aspect():
    e = event(10, aspects=("SE", "S"), elev_m=(2600.0, 3000.0))
    north = run_match(e, flag_at((10, 0, 2, N)))
    assert north.level == "zone" and north.status == "hit" and north.peak_hit and north.zone_hit is False
    assert run_match(e, flag_at((10, 0, 2, S))).zone_hit is True


def test_area_level_event_is_hit_by_any_peak():
    out = run_match(event(10, peak=None), flag_at((10, 2, 1, N)))
    assert out.level == "area" and out.status == "hit"


def test_values_are_the_five_days_around_the_date():
    values = np.zeros((36, 3, 5, 8), np.float32)
    values[9, 0, 2, S] = 0.3
    values[10, 0, 2, S] = 0.9
    values[10, 1, 2, S] = 5.0  # another peak: not this event's
    out = match(event(10), days(), values >= 0.45, values, zones(), CFG)
    assert out.values == pytest.approx([0.0, 0.3, 0.9, 0.0, 0.0])
    edge = match(event(1), days(), values >= 0.45, values, zones(), CFG)
    assert len(edge.values) == 5 and edge.values[0] is None


def test_event_outside_the_days_is_untested():
    out = run_match(event(60), flag_at())
    assert out.status == "untested" and "outside" in out.why


def test_event_marked_untested_keeps_its_reason():
    out = run_match(event(10, tested=False), flag_at((10, 0, 2, N)))
    assert out.status == "untested" and out.why == "not run"


def test_empty_mask_is_untested():
    out = run_match(event(10, elev_m=(1700.0, 1950.0)), flag_at((10, 0, 0, N)))
    assert out.status == "untested" and "terrain" in out.why


def test_values_cover_the_whole_window_when_the_date_is_loose():
    flag = flag_at((8, 0, 2, N))
    out = run_match(event(5, slack=2), flag)
    assert out.status == "hit" and out.values == [0, 0, 0, 0, 0, 0, 1]


def test_zone_hit_only_counts_inside_the_window():
    flag = flag_at((10, 0, 2, N), (16, 0, 2, S))
    out = run_match(event(10, aspects=["S"]), flag)
    assert out.status == "hit" and out.zone_hit is False


def test_baseline_at_the_edges_of_the_winter():
    d = days(10, 1)
    d.snowfall_mm[0, 0, 2] = 30.0  # exactly the threshold, on the first day
    d.snowfall_mm[0, 0, 3] = 10.0
    d.snowfall_mm[9, 0, 3] = 25.0  # the last day must not wrap round into the first
    b = baseline_flags(d, CFG)
    assert b[:4, 0, 2].all() and not b[4:, 0, 2].any()
    assert not b[:, 0, 3].any()


def a_run(flag, snow=None, area="baldy"):
    flagged = flag.any(axis=(2, 3))
    return Run(area, SLUGS, days().dates, flagged, np.ones(flagged.shape, bool) if snow is None else snow)


def test_skill_is_hits_above_what_random_dates_would_score():
    # one flag on the day; of the 34 three-day windows that fit in 36 days, 3 hold it
    flag = flag_at((5, 0, 2, N))
    s = skill([run_match(event(5), flag)], [a_run(flag)], CFG)
    assert (s.events, s.hits) == (1, 1)
    assert s.expected == pytest.approx(3 / 34) and s.skill == pytest.approx(1 - 3 / 34)


def test_flagging_every_third_day_earns_nothing():
    flag = np.zeros((36, 3, 5, 8), bool)
    flag[::3, 0, 2, N] = True
    s = skill([run_match(event(6), flag), run_match(event(20), flag)], [a_run(flag)], CFG)
    assert s.hits == 2 and s.expected == pytest.approx(2.0) and s.skill == pytest.approx(0.0)


def test_chance_uses_each_incidents_own_peaks_and_window():
    flag = flag_at((5, 1, 2, N))  # harwood only
    events = (event(5), event(5, peak=None), event(5, peak="harwood", slack=1))
    s = skill([run_match(e, flag) for e in events], [a_run(flag)], CFG)
    # baldy: never; any peak: 3 of 34 windows; harwood with a day of slack: 5 of the 32 five-day windows
    assert s.hits == 2 and s.expected == pytest.approx(3 / 34 + 5 / 32)


def test_dates_without_snow_are_left_out_of_the_main_figure():
    flag = flag_at((5, 0, 2, N))
    snow = np.zeros((36, 3), bool)
    snow[:12, 0] = True
    snow[:, 1] = True  # snow on another peak says nothing about this one
    s = skill([run_match(event(5), flag)], [a_run(flag, snow)], CFG)
    # snow on baldy on days 0 to 11, so only the windows centred on days 1 to 11
    assert s.expected == pytest.approx(3 / 11) and s.expected_any_date == pytest.approx(3 / 34)
    assert s.skill == pytest.approx(1 - 3 / 11) and s.skill_any_date == pytest.approx(1 - 3 / 34)


def test_peaks_with_no_snow_all_winter_expect_nothing():
    flag = flag_at((5, 0, 2, N))
    s = skill([run_match(event(5), flag)], [a_run(flag, np.zeros((36, 3), bool))], CFG)
    assert s.expected == 0.0 and s.expected_any_date == pytest.approx(3 / 34)


def test_another_areas_runs_do_not_enter_the_chance():
    flag = flag_at((5, 0, 2, N))
    elsewhere = a_run(np.ones((36, 3, 5, 8), bool), area="cucamonga")
    s = skill([run_match(event(5), flag)], [a_run(flag), elsewhere], CFG)
    assert s.expected == pytest.approx(3 / 34)


def test_untested_events_do_not_count():
    flag = flag_at((5, 0, 2, N))
    outcomes = [run_match(event(5), flag), run_match(event(9, tested=False), flag)]
    s = skill(outcomes, [a_run(flag)], CFG)
    assert (s.events, s.hits) == (1, 1) and s.expected == pytest.approx(3 / 34)


def test_no_events_gives_no_score():
    s = skill([], [a_run(flag_at((3, 0, 2, N)))], CFG)
    assert (s.events, s.hits, s.expected, s.skill, s.skill_any_date) == (0, 0, None, None, None)


def test_never_flagged_scores_zero_not_an_error():
    flag = flag_at()
    s = skill([run_match(event(5), flag)], [a_run(flag)], CFG)
    assert (s.hits, s.expected, s.skill) == (0, 0.0, 0.0)
