from datetime import date, datetime, timedelta, timezone

import numpy as np
import pytest
from socal_snowpack.params import load_params
from socal_snowpack.step import ICE

from socal_snow import points
from socal_snow.hindcast.replay import Series, daily, replay
from tests.rows import row
from tests.test_run import CFG, GROUND, START, ZONES, go, hour_file, read

P = load_params()
HOUR = timedelta(hours=1)
UTC = timezone.utc
N, S = 0, 4


def rows_from(start, hours, **by_hour):
    """Plain cold weather for two peaks, with fields overridden per hour by functions of the valid time."""
    return [
        row(start + h * HOUR, n=2, t2m_c=-6.0, z0c_m=1500.0, **{k: f(start + h * HOUR) for k, f in by_hour.items()})
        for h in range(hours + 1)
    ]


def blank_series(first_valid, hours):
    shape = (hours, 2, 5, 8)
    z = np.zeros(shape, np.float32)
    return Series(
        valid=[first_valid + h * HOUR for h in range(hours)],
        storm=z,
        wind=z.copy(),
        wet=z.copy(),
        persistent=z.copy(),
        swe_mm=z.copy(),
        snow_mm=z.copy(),
        surface=np.zeros(shape, np.int8),
        snow_level_m=np.zeros((hours, 2), np.float32),
        precip_mm=np.zeros((hours, 2), np.float32),
        filled=np.zeros(hours, bool),
    )


# an hour that ends at 09:00Z started at 00:00 local (UTC-8)
LOCAL_MIDNIGHT_END = datetime(2026, 12, 1, 9, tzinfo=UTC)


def test_replay_matches_what_the_hourly_job_publishes(tmp_path):
    go(tmp_path, 30)
    rows = points.load_rows(tmp_path, "baldy", START, START + 30 * HOUR)
    series = replay(rows, ZONES, GROUND, CFG, P)
    assert series.valid == [START + h * HOUR for h in range(1, 31)]
    for h in (1, 12, 17, 30):
        rec = read(hour_file(tmp_path, h))
        for i, slug in enumerate(ZONES.slugs):
            peak = rec["peaks"][slug]
            assert peak["surface"] == series.surface[h - 1, i].ravel().tolist()
            for key in ("storm", "wind", "wet", "persistent"):
                np.testing.assert_allclose(np.array(peak[key]), getattr(series, key)[h - 1, i].ravel() * 100, atol=0.51)
            np.testing.assert_allclose(np.array(peak["swe_mm"]), series.swe_mm[h - 1, i].ravel(), atol=0.051)
            assert peak["weather"]["precip_mm"] == pytest.approx(float(series.precip_mm[h - 1, i]), abs=0.006)
            assert peak["weather"]["snow_level_m"] == pytest.approx(float(series.snow_level_m[h - 1, i]), abs=0.51)


def test_replay_refuses_rows_with_an_hour_missing():
    rows = rows_from(datetime(2026, 12, 1, tzinfo=UTC), 6)
    with pytest.raises(ValueError, match="2026-12-01T03:00Z"):
        replay(rows[:3] + rows[4:], ZONES, GROUND, CFG, P)


def test_filled_rows_are_marked():
    rows = rows_from(datetime(2026, 12, 1, tzinfo=UTC), 4)
    rows[2:3] = points.fill_gap(rows[1], rows[3])
    assert replay(rows, ZONES, GROUND, CFG, P).filled.tolist() == [False, True, False, False]


def test_a_storm_before_midnight_utc_belongs_to_the_local_day():
    # snow in the hours ending 03Z to 06Z on 2 December is 18:00 to 22:00 on 1 December locally
    storm = [datetime(2026, 12, 2, h, tzinfo=UTC) for h in (3, 4, 5, 6)]
    rows = rows_from(datetime(2026, 12, 1, tzinfo=UTC), 60, precip_mm=lambda v: 8.0 if v in storm else 0.0)
    days = daily(replay(rows, ZONES, GROUND, CFG, P), CFG)
    assert days.dates == [date(2026, 12, 1), date(2026, 12, 2)]
    assert days.snowfall_mm[0].min() == pytest.approx(32.0, abs=0.01)
    assert days.snowfall_mm[1].max() == 0
    assert days.index["storm"][0].max() > days.index["storm"][1].max() > 0


def test_partial_days_are_dropped():
    series = blank_series(LOCAL_MIDNIGHT_END - 5 * HOUR, 5 + 24 + 7)
    assert daily(series, CFG).dates == [date(2026, 12, 1)]
    assert daily(blank_series(LOCAL_MIDNIGHT_END, 23), CFG).dates == []


def test_daily_snowfall_adds_up():
    series = blank_series(LOCAL_MIDNIGHT_END, 48)
    series.snow_mm[:] = np.arange(48, dtype=np.float32)[:, None, None, None]
    days = daily(series, CFG)
    assert days.snowfall_mm.shape == (2, 2, 5)
    assert days.snowfall_mm[0, 0, 0] == sum(range(24)) and days.snowfall_mm[1, 1, 4] == sum(range(24, 48))


def test_index_is_the_days_highest_hour_and_swe_its_last():
    series = blank_series(LOCAL_MIDNIGHT_END, 48)
    series.wet[10, 0, 2, S] = 0.8
    series.wet[30, 0, 2, S] = 0.3
    series.swe_mm[:, 1, 3, N] = np.arange(48)
    days = daily(series, CFG)
    assert days.index["wet"][:, 0, 2, S].tolist() == pytest.approx([0.8, 0.3])
    assert days.index["wet"][0, 0, 2, N] == 0
    assert days.swe_mm[:, 1, 3, N].tolist() == [23, 47]


def test_any_is_the_highest_of_the_four():
    series = blank_series(LOCAL_MIDNIGHT_END, 24)
    series.storm[3, 0, 1, N] = 0.2
    series.persistent[9, 0, 1, N] = 0.6
    series.wind[5, 1, 4, S] = 0.9
    days = daily(series, CFG)
    assert days.index["any"][0, 0, 1, N] == pytest.approx(0.6)
    assert days.index["any"][0, 1, 4, S] == pytest.approx(0.9)
    assert set(days.index) == {"storm", "wind", "wet", "persistent", "any"}


def test_any_includes_wet():
    series = blank_series(LOCAL_MIDNIGHT_END, 24)
    series.wet[4, 1, 2, N] = 0.7
    assert daily(series, CFG).index["any"][0, 1, 2, N] == pytest.approx(0.7)


def test_a_slope_the_sun_softens_by_eight_still_has_an_ice_morning():
    series = blank_series(LOCAL_MIDNIGHT_END, 24)
    series.surface[0:8, 0, 2, S] = ICE  # frozen all night, soft from 08:00
    assert daily(series, CFG).ice[0, 0, 2, S]


def test_the_ice_morning_runs_from_three_up_to_nine():
    series = blank_series(LOCAL_MIDNIGHT_END, 24)
    series.surface[0:5, 0, 2, N] = ICE  # only 03:00 and 04:00 fall inside it
    series.surface[7:14, 0, 2, S] = ICE  # only 07:00 and 08:00 do
    assert not daily(series, CFG).ice.any()


def test_ice_needs_three_morning_hours():
    series = blank_series(LOCAL_MIDNIGHT_END, 24)
    series.surface[6:8, 0, 2, N] = ICE  # 06:00 and 07:00 only
    series.surface[6:9, 0, 2, S] = ICE  # 06:00 to 08:00
    series.surface[13:20, 1, 2, N] = ICE  # seven hours, but in the afternoon
    days = daily(series, CFG)
    assert not days.ice[0, 0, 2, N] and days.ice[0, 0, 2, S] and not days.ice[0, 1, 2, N]
    assert days.ice.sum() == 1


def test_filled_hours_are_counted_per_day():
    series = blank_series(LOCAL_MIDNIGHT_END, 48)
    series.filled[[2, 3, 30]] = True
    assert daily(series, CFG).filled_hours.tolist() == [2, 1]
