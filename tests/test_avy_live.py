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
    # the first to reach the end of the next day is kept for that day
    assert json.loads((folder / "2026-12-07-ahead.json").read_text())["issued"] == first["issued"]
    # a run with no level for today keeps the day open for a later one
    short = made(at(6, 1), 125, 0)
    live.write(tmp_path, short)
    assert not (folder / "2026-12-07.json").exists() and not (folder / "2026-12-08-ahead.json").exists()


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


def test_the_file_carries_what_a_page_ages_it_by():
    # two hours behind the clock
    doc = made(at(5, 5) + timedelta(minutes=20), 5 * 24 + 3, 24 + 21)
    assert (doc["issued"], doc["newest"]) == ("2026-12-06T20:20Z", "2026-12-06T18:00Z")
    assert (doc["stale_after_h"], doc["day_start_h"], doc["notice"]) == (6, 7, config.NOTICE)
    assert by_day(doc)["2026-12-06"]["forecast_h"] == 21


def test_today_turns_at_seven_though_the_newest_hour_is_from_before():
    assert made(at(6, 0) + timedelta(minutes=20), 6 * 24 - 1, 48)["today"] == "2026-12-07"
    assert made(at(6, 0) - timedelta(minutes=20), 6 * 24 - 2, 48)["today"] == "2026-12-06"


def test_a_week_behind_and_no_day_after_tomorrow():
    doc = made(at(12, 5), 12 * 24 + 5, 24 * 3)
    assert [d["day"] for d in doc["days"]] == [f"2026-12-{n:02d}" for n in range(6, 15)] and doc["today"] == "2026-12-13"


def test_the_totals_are_the_days_own():
    rows = []
    for k in range(7 * 24 + 1):
        day, wet = (k - 1) // 24, 0 < (k - 1) % 24 <= 10
        # 10, 20, 30 ... mm on days 1, 2, 3; the wind blows hard for one hour a day and the nights are cold
        rows.append(row(START + k * HOUR, t2m_c=-9.0 if (k - 1) % 24 > 12 else -4.0, z0c_m=500.0, precip_mm=float(day) if wet else 0.0, u700_ms=25.0 if (k - 1) % 24 in (5, 6) else 5.0))
    doc = live.document("baldy", rows[: 5 * 24 + 6], rows[5 * 24 + 6 :], at(5, 5), HEIGHTS, GROUND, {"storm": shown.storm({"below": (2, 3), "near": (2, 3)})}, {}, {}, FEW, load_params())
    b = by_day(doc)["2026-12-06"]["bands"]["near"]["behind"]
    assert (b["snow_mm"], b["snow_2d_mm"], b["snow_3d_mm"], b["rain_mm"]) == (50.0, 90.0, 120.0, 0.0)
    assert b["t_min_c"] < b["t_max_c"] - 4 and b["wind_max_ms"] > 2 * b["wind_mean_ms"]


def test_the_level_is_the_doubting_members_not_the_first():
    # 28 mm as it stands, short of the rule's 30, with more in five or so of the twenty
    doc = made(at(4, 5), 4 * 24 + 5, 43, storm=(at(4, 0), at(4, 14)), cfg=CFG)
    b = by_day(doc)["2026-12-05"]["bands"]["near"]
    assert b["behind"]["snow_2d_mm"] == pytest.approx(28.0) and (b["storm"]["low"], b["storm"]["high"], b["storm"]["level"]) == (2, 3, 3)


def test_old_weather_keeps_no_range():
    late = made(at(5, 12), 125, 43)
    assert {(b["storm"]["low"], b["storm"]["high"]) for d in late["days"] for b in d["bands"].values()} == {(0, 0)}


def chance(p):
    tree = (np.array([-1]), np.array([-1]), np.array([-2]), np.array([-2.0]), np.array([[1 - p, p]]))
    return Forest.of([tree], [0, 1], ("wind_mean",))


@pytest.mark.parametrize("p,named", [(0.5, ["wet"]), (0.49, [])])
def test_a_problem_is_named_from_an_even_chance_up(p, named):
    rows = hours(168, storm=(START, START + 10 * HOUR))
    doc = live.document("baldy", rows[:126], rows[126:], at(5, 5), HEIGHTS, GROUND, {"storm": shown.storm({"below": (2, 3), "near": (2, 3)})}, {"wet": chance(p)}, {}, FEW, load_params())
    assert by_day(doc)["2026-12-06"]["bands"]["near"]["problems"] == named


def fill(folder, areas, n=125, change=lambda r: r):
    for r in hours(n, storm=(START, START + 10 * HOUR)):
        for area, names in cli._socal_areas(areas, FEW).items():
            r = change(r)
            points.append_row(folder, area, names, points.Row(r.valid, r.cycle, r.lead_h, **{k: np.repeat(getattr(r, k), len(names)) for k in points.SOURCES}))


def run(tmp_path, monkeypatch, areas, asked=None, now=None):
    clock = type("C", (Clock,), {"now": classmethod(lambda cls, tz=None: now)}) if now else Clock
    monkeypatch.setattr(cli, "datetime", clock)
    monkeypatch.setattr(cli.config, "load_config", lambda: FEW)

    def fetch(valid, cells, north, http, cfg, newest_cycle):
        if asked is not None:
            asked.append(newest_cycle)
        r = hours(0, start=valid)[0]
        return {a: points.Row(r.valid, r.cycle, r.lead_h, **{k: np.repeat(getattr(r, k), len(c)) for k in points.SOURCES}) for a, c in cells.items()}

    monkeypatch.setattr(cli.points, "fetch_rows", fetch)
    code = cli.main(["avy-run", "--data", str(tmp_path / "data"), "--out", str(tmp_path / "out"), *(x for a in areas for x in ("--area", a))])
    docs = {}
    for a in areas:
        path = tmp_path / "out" / "level" / a / "latest.json"
        docs[a] = json.loads(path.read_text()) if path.exists() else None
    return code, docs


def test_the_command_puts_the_storm_rule_in_front_at_each_areas_own_heights(tmp_path, monkeypatch):
    # a model that always says 4 can not be taken for the rule
    monkeypatch.setattr(cli.shown, "model", lambda forest: lambda text, keys, cfg: {k: 4 for k in keys})
    fill(tmp_path / "data", ["baldy", "crest"])
    asked = []
    code, docs = run(tmp_path, monkeypatch, ["baldy", "crest"], asked)
    b = docs["baldy"]["days"][-1]["bands"]["near"]
    assert code == 0 and (b["storm"]["level"], b["model"]["level"]) == (2, 4)
    assert docs["baldy"]["heights_m"] == {"below": 2422, "near": 2822, "above": 2995} and docs["crest"]["heights_m"] == {"below": 2463}
    assert set(asked) == {datetime(2026, 12, 6, 20, tzinfo=timezone.utc)} and len(docs["crest"]["model"]["ingest"]) == 12


def test_the_command_reads_the_whole_season(tmp_path, monkeypatch):
    # one storm on the first day, 20 mm, and the cold keeps it on the ground for three weeks
    fill(tmp_path / "data", ["crest"], n=20 * 24 + 5)
    _, docs = run(tmp_path, monkeypatch, ["crest"], now=at(20, 5) + timedelta(minutes=15))
    b = docs["crest"]["days"][-1]["bands"]["below"]
    assert b["storm"]["why"] is None and b["behind"]["on_ground_mm"] == pytest.approx(20.0, abs=0.2)
    # 5 below at a point a few hundred metres from the band, never sea level's
    assert b["behind"]["t_max_c"] == pytest.approx(-5.0, abs=6)


def test_a_stale_first_run_does_not_take_the_days_record(tmp_path):
    live.write(tmp_path, made(at(5, 2), 5 * 24 - 5, 24 + 29))
    live.write(tmp_path, made(at(5, 3), 5 * 24 + 3, 24 + 21))
    kept = json.loads((tmp_path / "level" / "baldy" / "2026-12-06.json").read_text())
    assert by_day(kept)["2026-12-06"]["bands"]["near"]["storm"]["level"] == 2


def test_a_damaged_hour_in_one_area_leaves_the_others(tmp_path, monkeypatch):
    fill(tmp_path / "data", ["baldy", "crest"])
    path = tmp_path / "data" / "points" / "baldy" / "2026-12-04.json"
    doc = json.loads(path.read_text())
    doc["hours"][sorted(doc["hours"])[3]].pop("sw_wm2")
    path.write_text(json.dumps(doc))
    code, docs = run(tmp_path, monkeypatch, ["baldy", "crest"])
    assert code == 1 and docs["baldy"] is None and docs["crest"]["days"]


def test_hours_from_an_old_cycle_are_old_weather():
    # nothing new from HRRR for ten hours: the archive went on with what the last cycle had said
    rows = hours(168, storm=(START, START + 10 * HOUR))
    last = rows[115].cycle
    rows = [r if r.cycle <= last else dataclasses.replace(r, cycle=last, lead_h=round((r.valid - last) / HOUR)) for r in rows]
    doc = live.document("baldy", rows[:126], rows[126:], at(5, 5), HEIGHTS, GROUND, {"storm": shown.storm({"below": (2, 3), "near": (2, 3)})}, {}, {}, FEW, load_params())
    assert {b["storm"]["why"] for d in doc["days"] for b in d["bands"].values()} == {"old"} and doc["newest"] == "2026-12-06T10:00Z"


def test_a_download_that_fails_far_ahead_leaves_the_hours_before_it(capsys):
    def fetch(valid):
        if valid > START + 2 * HOUR:
            raise OSError("HTTP 503, after 3 tries")
        return valid

    assert live.forecast_rows(START, START + 9 * HOUR, fetch) == [START + HOUR, START + 2 * HOUR]
    assert "stops before 2026-12-01T18:00Z: HTTP 503" in capsys.readouterr().err
