import dataclasses
from datetime import date

import numpy as np
import pytest

from socal_snow import cli, config
from socal_snow.avy import incidents
from socal_snow.hindcast import events
from tests.avytables import snow, table

CFG = config.load_config()
BOWL = next(e for e in events.load_events(cfg=CFG) if e.id == "2017-01-26-baldy-bowl")


def event(day, **kw):
    return dataclasses.replace(BOWL, id=day, date=date.fromisoformat(day), **kw)


def scored(days, found, start="2017-01-01"):
    flags = incidents.storm_flags({"baldy": table(start, days, bands=("below", "above"))}, CFG)
    return incidents.score(flags, found, CFG)


def test_an_incident_is_caught_by_a_flag_within_a_day_of_it():
    # 40 mm on the 5th flags the 5th to the 8th
    days = snow(0, 0, 0, 0, 40, *[0] * 25)
    outcomes, _ = scored(days, [event(f"2017-01-{d:02d}") for d in (3, 4, 6, 9, 10)])
    assert [o.status for o in outcomes] == ["miss", "hit", "hit", "hit", "miss"]


def test_a_date_known_to_within_days_is_looked_for_that_much_wider():
    days = snow(0, 0, 0, 0, 40, *[0] * 25)
    outcomes, _ = scored(days, [event("2017-01-11", date_slack_days=2)])
    assert outcomes[0].status == "hit"


def test_chance_is_how_often_the_same_look_would_hit_on_any_date():
    # flags on the 5th to the 8th: three-day looks centred on the 4th to the 9th hit, of 28 that fit in the 30 days
    _, skill = scored(snow(0, 0, 0, 0, 40, *[0] * 25), [event("2017-01-06")])
    assert (skill.events, skill.hits) == (1, 1)
    assert skill.expected_any_date == pytest.approx(6 / 28)
    assert skill.skill_any_date == pytest.approx(1 - 6 / 28)


def test_looks_do_not_run_from_one_winter_into_the_next():
    two = table("2017-04-01", snow(*[0] * 10)) + table("2017-12-01", snow(40, *[0] * 9)).split("\n", 1)[1]
    flags = incidents.storm_flags({"baldy": two}, CFG)
    _, skill = incidents.score(flags, [event("2017-12-02")], CFG)
    # 8 looks fit in each winter; flags on 1 to 4 December are seen from the 2nd to the 5th
    assert skill.expected_any_date == pytest.approx(4 / 16)


def test_one_band_flagging_is_enough_for_the_area():
    lines = table("2017-01-01", snow(0, 40, 0, 0), bands=("below",)) + table("2017-01-01", snow(0, 0, 0, 0), bands=("above",)).split("\n", 1)[1]
    flags = incidents.storm_flags({"baldy": lines}, CFG)
    assert [d.day for d, on in flags["baldy"].items() if on] == [2, 3, 4]


def test_an_incident_with_no_weather_or_marked_untested_is_left_out():
    outcomes, skill = scored(snow(*[0] * 30), [event("2016-01-06"), event("2017-01-06", tested=False, why_not="no"), event("2017-01-06", area="crest")])
    assert [o.status for o in outcomes] == ["untested"] * 3 and skill.events == 0


def test_avy_incidents_says_how_the_storm_rule_did(tmp_path, capsys):
    quiet = snow(*[0] * 400)
    quiet[25] = {"snow_mm": 40.0}
    (tmp_path / "baldy.csv").write_text(table("2017-01-01", quiet), encoding="utf-8")
    assert cli.main(["avy-incidents", "--days", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "2017-01-26-baldy-bowl: hit" in out
    assert "storm rule: 1 of 1" in out


def test_the_command_reads_every_area_it_has_a_table_for(tmp_path, capsys):
    quiet = snow(*[0] * 400)
    quiet[25] = {"snow_mm": 40.0}
    (tmp_path / "baldy.csv").write_text(table("2017-01-01", quiet), encoding="utf-8")
    later = snow(*[0] * 400)
    later[56] = {"snow_mm": 40.0}
    (tmp_path / "jacinto.csv").write_text(table("2023-01-01", later), encoding="utf-8")
    assert cli.main(["avy-incidents", "--days", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "2023-02-26-san-jacinto-north-face: hit" in out
    assert "storm rule: 2 of 2" in out


def test_without_snow_cover_in_the_tables_the_snowy_date_chance_is_the_any_date_chance():
    quiet = snow(*[0] * 400)
    quiet[25] = {"snow_mm": 40.0}
    _, s = scored(quiet, [BOWL])
    assert s.expected == pytest.approx(s.expected_any_date) and s.skill == pytest.approx(s.skill_any_date)


class ByTwoDaySnow:
    """Considerable when it snowed 30 mm in two days, as a trained model would be read."""

    names = ("band", "snow_2d")
    classes = np.array([1, 3])

    def shares(self, x):
        high = x[:, 1] >= 30
        return np.column_stack([~high, high]).astype(float)


def test_a_models_calls_are_the_days_any_band_is_considerable():
    text = table("2017-01-01", snow(0, 0, 0, 0, 0, 40, 0, 0, 0), bands=("below", "above"))
    got = incidents.model_flags({"baldy": text}, ByTwoDaySnow(), CFG)["baldy"]
    assert [d.day for d, on in got.items() if on] == [6, 7]
    # the first three days have too little behind them to be read
    assert min(got) == date(2017, 1, 4)


class SnowFirst(ByTwoDaySnow):
    """The same, with its columns out of alphabetical order."""

    names = ("snow_2d", "band")

    def shares(self, x):
        return super().shares(x[:, ::-1])


def test_a_models_columns_come_in_its_own_order_and_either_band_calls_the_day():
    below, above = snow(*[0] * 20), snow(*[0] * 20)
    below[5], above[11] = {"snow_mm": 40.0}, {"snow_mm": 40.0}
    upper = table("2017-01-01", above, bands=("above",)).split("\n", 1)[1]
    got = incidents.model_flags({"baldy": table("2017-01-01", below, bands=("below",)) + upper}, SnowFirst(), CFG)["baldy"]
    assert sorted(d.day for d, on in got.items() if on) == [6, 7, 12, 13]


def test_the_command_scores_a_model_in_the_storm_rules_place(tmp_path, capsys, monkeypatch):
    days = snow(*[0] * 60)
    days[25] = {"snow_mm": 40.0}
    (tmp_path / "baldy.csv").write_text(table("2017-01-01", days), encoding="utf-8")
    monkeypatch.setattr(cli.Forest, "load", classmethod(lambda cls, path: ByTwoDaySnow()))
    assert cli.main(["avy-incidents", "--days", str(tmp_path), "--model", "level.npz"]) == 0
    assert "model: 1 of 1" in capsys.readouterr().out
