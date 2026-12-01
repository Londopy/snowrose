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


def a_run(flag):
    return Run(area="baldy", slugs=SLUGS, dates=days().dates, peak_flagged=flag.any(axis=(2, 3)))


def test_skill_counts():
    # three events on three peaks; two are flagged on their day; 11 flagged peak-days fall on quiet days
    events = [event(5, "baldy"), event(15, "harwood"), event(25, "dawson")]
    cells = [(5, 0, 2, N), (15, 1, 2, N)] + [(d, 0, 2, N) for d in range(27, 36)] + [(8, 2, 2, N), (9, 2, 2, N)]
    flag = flag_at(*cells)
    outcomes = [run_match(e, flag) for e in events]
    s = skill(outcomes, [a_run(flag)], CFG)
    assert (s.events, s.hits) == (3, 2)
    assert s.quiet_days == 36 * 3 - 9 and s.flagged_quiet_days == 11
    assert s.pod == pytest.approx(2 / 3) and s.pofd == pytest.approx(11 / 99)
    assert s.tss == pytest.approx(2 / 3 - 11 / 99)


def test_untested_events_do_not_count():
    flag = flag_at((5, 0, 2, N))
    outcomes = [run_match(event(5), flag), run_match(event(15, tested=False), flag)]
    s = skill(outcomes, [a_run(flag)], CFG)
    assert (s.events, s.hits) == (1, 1) and s.quiet_days == 36 * 3 - 3


def test_no_events_gives_no_score():
    s = skill([], [a_run(flag_at((3, 0, 2, N)))], CFG)
    assert s.events == 0 and s.pod is None and s.tss is None
    assert s.pofd == pytest.approx(1 / 108)


def test_never_flagged_scores_zero_not_an_error():
    flag = flag_at()
    s = skill([run_match(event(5), flag)], [a_run(flag)], CFG)
    assert (s.pod, s.pofd, s.tss) == (0.0, 0.0, 0.0)


def test_no_runs_at_all_gives_no_rates():
    s = skill([], [], CFG)
    assert (s.pod, s.pofd, s.tss, s.quiet_days) == (None, None, None, 0)
