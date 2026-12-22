import json
from datetime import date

import numpy as np
import pytest

from socal_snow import cli, config
from socal_snow.avy import incidents, socalreport
from socal_snow.avy.forest import Forest
from socal_snow.hindcast import events
from tests.avytables import table

CFG = config.load_config()
MADE = {"source": "norway", "learned_with": "x", "inputs": "y", "verdict": "better", "storm_levels": {"below": [2, 3], "above": [2, 3]}}
CHECK = {t: {"snow": 100, "kept": 0.96, "bare": 50, "found": 0.99} for t in ("classification", "index")}
INDEX = {"events": 7, "hits": 7, "expected": 5.6, "expected_any_date": 4.3, "skill": 0.2, "skill_any_date": 0.38}
COLD = {"snow_mm": 6.0}
START = "2017-01-01"


def forest(cut):
    """3 with at least cut mm in a day, else 2."""
    tree = (np.array([1, -1, -1]), np.array([2, -1, -1]), np.array([0, -2, -2]), np.array([cut - 0.5, -2.0, -2.0]),
            np.array([[0.5, 0.5], [1.0, 0.0], [0.0, 1.0]]))
    return Forest.of([tree], [2, 3], ("snow_1d",))


def event(day, area="baldy", **kw):
    whole = next(e for e in events.load_events(cfg=CFG) if e.id == "2017-01-26-baldy-bowl")
    return type(whole)(**{**vars(whole), "id": f"{day}-{area}", "date": date.fromisoformat(day), "area": area, **kw})


def members(days, others=None, bands=("below", "above")):
    return [table(START, days, bands)] + [table(START, others or days, bands)] * (CFG.ensemble.members - 1)


def winter(**storms):
    """Sixty days on a little snow, with the days named d1 to d60 replaced."""
    days = [dict(COLD) if k < 3 else {} for k in range(60)]
    for name, values in storms.items():
        days[int(name[1:]) - 1] = values
    return days


def build(tables, found, cut=20):
    return socalreport.build(tables, forest(cut), MADE, found, CHECK, INDEX, CFG)


def test_each_method_is_scored_on_what_it_would_have_shown():
    # two days hold the storm of the 20th, so the rule flags the 20th to 23rd; the model shows 3 on the 20th alone
    r = build({"baldy": members(winter(d20={"snow_mm": 40.0}))}, [event("2017-01-20"), event("2017-01-23")])
    assert {k: v["hits"] for k, v in r["skill"].items() if k != "index"} == {"storm_alone": 2, "storm": 2, "model_alone": 1, "model": 1}
    assert [o["status"]["model"] for o in r["outcomes"]] == ["hit", "miss"]
    assert r["verdict"] == "behind" and "is behind the storm rule: 1 caught" in socalreport.opening(r)
    assert "too few to rank them by" in socalreport.opening(r)


def test_what_the_other_members_say_reaches_the_shown_level_only():
    r = build({"baldy": members(winter(d20={"snow_mm": 10.0}), winter(d20={"snow_mm": 40.0}))}, [event("2017-01-20")])
    assert {k: v["hits"] for k, v in r["skill"].items() if k != "index"} == {"storm_alone": 0, "storm": 1, "model_alone": 0, "model": 1}


def test_a_method_ahead_and_one_level_are_said_so():
    storm = {"baldy": members(winter(d20={"snow_mm": 40.0}))}
    assert build(storm, [event("2017-01-20")])["verdict"] == "ahead of"
    assert build({"baldy": members(winter())}, [event("2017-01-20")])["verdict"] == "level with"
    r = build(storm, [event("2018-01-20")])
    assert r["verdict"] is None and "nothing to say" in socalreport.opening(r)


def test_the_days_shown_around_an_avalanche_are_the_days_it_was_looked_for_on():
    r = build({"baldy": members(winter(d20={"snow_mm": 40.0}))}, [event("2017-01-19")])
    got = r["outcomes"][0]["shown"]["storm"]
    assert list(got) == ["below", "above"]
    assert [(d["day"][-2:], d["level"]) for d in got["below"]] == [("18", 2), ("19", 2), ("20", 3)]


def test_the_tallies_add_up_by_area_and_by_winter():
    bare = [{}] * 60
    r = build({"baldy": members(winter(d20={"snow_mm": 40.0})), "crest": members(bare, bands=("below",))}, [event("2017-01-20")])
    every = r["all"]["storm"]
    # the first three days cannot be read
    assert every["band_days"] == 57 * 3 and every["bare"] == 57 and every["spread"] == 0
    assert every["levels"] == {"1": 0, "2": 53 * 2, "3": 4 * 2, "4": 0, "5": 0}
    assert r["by_area"]["storm"]["crest"]["bare"] == 57 == r["by_area"]["storm"]["crest"]["band_days"]
    assert r["by_winter"]["storm"] == {"2016": every}


def test_dates_with_snow_are_those_with_any_band_not_bare():
    # bare until the storm of the 30th, so half the dates have snow and all the calls are on them
    days = [{}] * 29 + [{"snow_mm": 40.0}] + [{}] * 30
    s = build({"baldy": members(days)}, [event("2017-01-30")])["skill"]["storm"]
    assert s["expected"] > s["expected_any_date"] * 1.5


def test_snow_by_area_and_day_reaches_the_chance_and_nothing_else():
    flags = {"baldy": {date(2017, 1, d): d in (10, 11) for d in range(1, 31)}}
    snow = {"baldy": {date(2017, 1, d): d <= 15 for d in range(1, 31)}}
    (_, plain), (_, known) = (incidents.score(flags, [event("2017-01-10")], CFG, s) for s in (None, snow))
    assert known.expected_any_date == plain.expected_any_date == plain.expected
    assert known.hits == 1 and known.expected == pytest.approx(4 / 14)


def test_the_text_says_what_it_is_and_what_it_found():
    r = build({"baldy": members(winter(d20={"snow_mm": 40.0}))}, [event("2017-01-23"), event("2016-01-01")])
    text = socalreport.markdown(r)
    assert text.count(config.NOTICE) == 1
    assert "| 2017-01-23-baldy | hit | miss | below treeline 3, 3, 2; above treeline 3, 3, 2 | below treeline 2, 2, 2; above treeline 2, 2, 2 |" in text
    assert "2016-01-01-baldy was not tested" in text
    assert "below treeline 2 and 3" in text and "| baldy | 114 |" in text and "| 2016-17 | 114 |" in text
    assert "| [danger index](index.md), by peak | 7 | 7 | 5.6 | +0.20 | 4.3 | +0.38 |" in text
    assert "MODEL INDEX - simulated, not a forecast" in text and "does not mean safe" in text
    assert "nan" not in text and "None" not in text


def test_the_command_reads_the_members_and_writes_the_report(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(cli.snowstore, "looks", lambda *a: {t: [(date(2017, 1, 5), 1.0)] for t in ("classification", "index")})
    for m, text in enumerate(members(winter(d26={"snow_mm": 10.0}), winter(d26={"snow_mm": 40.0}))):
        (tmp_path / "in" / f"{m:02d}").mkdir(parents=True)
        (tmp_path / "in" / f"{m:02d}" / "baldy.csv").write_text(text, encoding="utf-8")
    forest(20).save(tmp_path / "level.npz")
    (tmp_path / "model.json").write_text(json.dumps(MADE), encoding="utf-8")
    (tmp_path / "index.json").write_text(json.dumps({"skill": {"index": INDEX}}), encoding="utf-8")
    argv = ["avy-socal-report", "--members", str(tmp_path / "in"), "--archive", str(tmp_path), "--model", str(tmp_path), "--out", str(tmp_path / "out"),
            "--index", str(tmp_path / "index.json")]
    assert cli.main(argv) == 0
    r = json.loads((tmp_path / "out" / "avy-socal.json").read_text(encoding="utf-8"))
    assert {k: v["hits"] for k, v in r["skill"].items() if k != "index"} == {"storm_alone": 0, "storm": 1, "model_alone": 0, "model": 1}
    assert r["snow_check"]["index"]["kept"] == 1.0
    assert "1 avalanche" in capsys.readouterr().out and (tmp_path / "out" / "avy-socal.md").exists()
