import dataclasses
import json
from datetime import date, datetime, timedelta, timezone

import numpy as np
import pytest
from socal_snowpack.params import load_params

from socal_snow import cli, config, points
from socal_snow.avy import live, shown
from socal_snow.avy.forest import Forest
from tests.rows import row

CFG = config.load_config()
FEW = dataclasses.replace(CFG, ensemble=dataclasses.replace(CFG.ensemble, members=5))
HOUR = timedelta(hours=1)
START = datetime(2026, 12, 1, 15, tzinfo=timezone.utc)  # 07:00 local
HEIGHTS = {"bands_m": {"below": 2400, "near": 2800, "above": None}}
GROUND = np.array([2300.0])


def wind_forest():
    """Names wind on days with a mean of 15 m/s or more."""
    tree = (np.array([1, -1, -1]), np.array([2, -1, -1]), np.array([0, -2, -2]), np.array([15.0, -2.0, -2.0]),
            np.array([[0.5, 0.5], [1.0, 0.0], [0.0, 1.0]]))
    return Forest.of([tree], [0, 1], ("wind_mean",))


def hours(n, start=START, storm=None, **kw):
    """n hours after start on cold ground, 2 mm of snow an hour while storm says so."""
    out = []
    for k in range(n + 1):
        at = start + k * HOUR
        wet = storm and storm[0] < at <= storm[1]
        out.append(row(at, **{"t2m_c": -5.0, "z0c_m": 500.0, "u700_ms": 5.0, "precip_mm": 2.0 if wet else 0.0, **kw}))
    return out


def made(now, analysed, ahead, storm=(START, START + 10 * HOUR), cfg=FEW, **kw):
    rows = hours(analysed + ahead, storm=storm, **kw)
    return live.document("baldy", rows[: analysed + 1], rows[analysed + 1 :], now, HEIGHTS, GROUND,
                         {"storm": shown.storm({"below": (2, 3), "near": (2, 3)})}, {"wind": wind_forest()}, {"a": "b"}, cfg, load_params())  # fmt: skip


def at(days, hours_in):
    return START + timedelta(days=days, hours=hours_in)


def by_day(doc):
    return {d["day"]: d for d in doc["days"]}


def test_a_day_runs_from_seven_to_seven():
    assert live.day_of(START, CFG) == date(2026, 12, 1)
    assert live.day_of(START - timedelta(minutes=1), CFG) == date(2026, 11, 30)
    assert live.ends(date(2026, 12, 1), CFG) == START + timedelta(days=1)


def test_today_and_tomorrow_stand_beside_the_days_before():
    # five hours into the sixth day, with a forecast to the end of the seventh
    doc = made(at(5, 5), 5 * 24 + 5, 24 + 19)
    assert doc["today"] == "2026-12-06"
    got = by_day(doc)
    assert list(got) == ["2026-12-04", "2026-12-05", "2026-12-06", "2026-12-07"]
    assert [d["forecast_h"] for d in got.values()] == [0, 0, 19, 24]
    assert list(got["2026-12-06"]["bands"]) == ["below", "near"] and doc["heights_m"] == {"below": 2400, "near": 2800}


def test_tomorrow_is_left_out_until_the_forecast_reaches_its_end():
    assert "2026-12-07" not in by_day(made(at(5, 5), 5 * 24 + 5, 24 + 18))


def test_a_storm_in_the_forecast_raises_tomorrow():
    doc = made(at(5, 5), 5 * 24 + 5, 24 + 19, storm=(at(6, 0), at(6, 20)), cfg=CFG)
    # 40 mm on the seventh day, on ground that was bare
    days = by_day(doc)
    assert days["2026-12-06"]["bands"]["near"]["storm"]["why"] == "bare"
    last = days["2026-12-07"]["bands"]["near"]
    assert last["storm"]["level"] == 3 and last["behind"]["snow_mm"] == pytest.approx(40.0)
    assert last["behind"]["snow_2d_mm"] == pytest.approx(40.0) and last["behind"]["on_ground_mm"] == pytest.approx(40.0)


def test_the_members_spread_with_the_hours_ahead_and_not_before(monkeypatch):
    seen = []
    monkeypatch.setattr(live.members, "member_days", lambda *a: seen.append(a[-1]) or [[]] * 5)
    monkeypatch.setattr(live.shown, "area", lambda *a: [])
    monkeypatch.setattr(live, "series", lambda text: {})
    made(at(5, 5), 5 * 24 + 5, 3)
    assert len(seen[0]) == 5 * 24 + 5 + 3 and seen[0][-4:] == [0, 1, 2, 3] and not any(seen[0][:-3])


def test_old_weather_gives_no_level():
    fresh, late = (made(at(5, 5) + timedelta(hours=h), 5 * 24 + 5, 24 + 19) for h in (6, 6.1))
    assert by_day(fresh)["2026-12-06"]["bands"]["near"]["storm"]["level"] == 2
    assert {b["storm"]["why"] for d in late["days"] for b in d["bands"].values()} == {"old"}
    assert {b["storm"]["level"] for d in late["days"] for b in d["bands"].values()} == {0}


def test_the_problems_are_the_ones_a_forest_gives_an_even_chance():
    assert by_day(made(at(5, 5), 125, 43, u700_ms=20.0))["2026-12-06"]["bands"]["near"]["problems"] == ["wind"]
    assert by_day(made(at(5, 5), 125, 43))["2026-12-06"]["bands"]["near"]["problems"] == []


def test_no_problem_is_named_on_bare_ground_or_from_old_weather():
    windy = {"u700_ms": 20.0}
    assert by_day(made(at(5, 5), 125, 43, storm=None, **windy))["2026-12-06"]["bands"]["near"]["problems"] == []
    assert by_day(made(at(5, 12), 125, 43, **windy))["2026-12-06"]["bands"]["near"]["problems"] == []


def test_the_forecast_stops_at_the_first_hour_that_is_not_there():
    got = live.forecast_rows(START, START + 5 * HOUR, lambda t: t if t <= START + 3 * HOUR else None)
    assert got == [START + k * HOUR for k in (1, 2, 3)]
    assert len(live.forecast_rows(START, START + 5 * HOUR, lambda t: t)) == 5


def test_the_first_file_of_a_day_is_kept(tmp_path):
    folder = tmp_path / "level" / "baldy"
    first, second = made(at(5, 1), 121, 47), made(at(5, 5), 125, 43)
    live.write(tmp_path, first)
    live.write(tmp_path, second)
    assert json.loads((folder / "2026-12-06.json").read_text())["issued"] == first["issued"]
    assert json.loads((folder / "latest.json").read_text())["issued"] == second["issued"] != first["issued"]
    # a run with no level for today keeps the day open for a later one
    short = made(at(6, 1), 125, 0)
    live.write(tmp_path, short)
    assert not (folder / "2026-12-07.json").exists()


class Clock(datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(2026, 12, 6, 20, 15, tzinfo=timezone.utc)


def test_the_command_runs_every_area_and_says_which_failed(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(cli, "datetime", Clock)
    monkeypatch.setattr(cli.config, "load_config", lambda: FEW)
    for r in hours(125, storm=(START, START + 10 * HOUR)):
        for area, names in cli._socal_areas(["baldy", "crest"], FEW).items():
            if area == "baldy":
                points.append_row(tmp_path / "data", area, names, points.Row(r.valid, r.cycle, r.lead_h, **{
                    k: np.repeat(getattr(r, k), len(names)) for k in points.SOURCES}))  # fmt: skip
    asked = []

    def fetch(valid, cells, north, http, cfg, newest_cycle):
        asked.append(valid)
        r = hours(0, start=valid)[0]
        return {a: points.Row(r.valid, r.cycle, r.lead_h, **{k: np.repeat(getattr(r, k), len(c)) for k in points.SOURCES}) for a, c in cells.items()}

    monkeypatch.setattr(cli.points, "fetch_rows", fetch)
    argv = ["avy-run", "--data", str(tmp_path / "data"), "--out", str(tmp_path / "out"), "--area", "crest", "--area", "baldy"]
    assert cli.main(argv) == 1
    said = capsys.readouterr()
    assert "crest: " in said.err and "no hours" in said.err and "baldy: 4 days, 43 forecast hours" in said.out
    doc = json.loads((tmp_path / "out" / "level" / "baldy" / "latest.json").read_text())
    assert set(doc["days"][-1]["bands"]["near"]) == {"storm", "model", "problems", "behind"}
    assert min(asked) == START + 126 * HOUR and max(asked) == datetime(2026, 12, 8, 15, tzinfo=timezone.utc)
