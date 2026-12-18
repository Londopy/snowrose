import json
from datetime import date

import pytest

from socal_snow import cli, config
from socal_snow.avy import labels, varsom

CFG = config.load_config()
BANDS = {"below": 100, "near": 500, "above": 900}


def problem(fill, top=0, bottom=0, kind=10, rank=1):
    return {"AvalancheProblemId": rank, "AvalancheProblemTypeId": kind, "AvalancheProblemTypeName": "x", "ExposedHeight1": top,
            "ExposedHeight2": bottom, "ExposedHeightFill": fill}


def warning(level, *problems, day="2019-02-14", tendency=False):
    return {"ValidFrom": f"{day}T00:00:00", "DangerLevel": str(level), "RegionId": 3010, "IsTendency": tendency, "problems": list(problems)}


def rated(*warnings, bands=BANDS):
    return [(band, level, named) for _, _, _, band, level, named in varsom.rows("lyngen", warnings, bands)]


@pytest.mark.parametrize("fill, top, bottom, reached", [
    (1, 400, 0, ["near", "above"]),
    (1, 500, 0, ["near", "above"]),
    (2, 500, 0, ["below", "near"]),
    (4, 800, 400, ["near"]),
    (4, 400, 800, ["near"]),
    (4, 400, 950, ["near", "above"]),
    (3, 800, 400, ["below", "above"]),
])
def test_the_level_counts_where_the_main_problem_is(fill, top, bottom, reached):
    assert [band for band, _, _ in rated(warning(3, problem(fill, top, bottom)))] == reached


@pytest.mark.parametrize("main, band", [
    (problem(1, 1200), "above"),
    (problem(2, 50), "below"),
    (problem(4, 750, 600), "near"),
    (problem(4, 850, 650), "above"),
    (problem(4, 800, 600), "above"),
    (problem(3, 950, 50), "above"),
])
def test_a_main_problem_between_or_beyond_the_bands_counts_for_the_nearest(main, band):
    assert rated(warning(2, main, problem(1, 400, kind=30, rank=2))) == [(band, 2, "wind_slab" if band == "below" else "persistent_slab;wind_slab")]


def test_beyond_the_only_bands_a_region_has():
    assert rated(warning(2, problem(2, 200)), bands={"below": None, "near": 500, "above": 900}) == [("near", 2, "wind_slab")]


def test_the_main_problem_is_the_first_ranked_not_the_first_listed():
    got = rated(warning(3, problem(2, 200, kind=45, rank=2), problem(1, 700, kind=7, rank=1)))
    assert got == [("above", 3, "storm_slab")]


def test_each_band_names_the_problems_that_reach_it():
    got = rated(warning(3, problem(1, 400, kind=10), problem(4, 800, 300, kind=30, rank=2), problem(2, 500, kind=5, rank=3)))
    assert got == [("near", 3, "persistent_slab;wet_loose;wind_slab"), ("above", 3, "wind_slab")]


def test_with_no_problem_or_no_height_only_the_above_band_counts():
    assert rated(warning(1)) == [("above", 1, "")]
    assert rated(warning(2, problem(0, kind=30))) == [("above", 2, "persistent_slab")]


def test_a_second_problem_with_no_heights_is_named_wherever_the_level_counts():
    got = rated(warning(3, problem(1, 400), problem(0, kind=5, rank=2)))
    assert got == [("near", 3, "wet_loose;wind_slab"), ("above", 3, "wet_loose;wind_slab")]


def test_a_day_without_a_rating_says_so_once_and_an_outlook_is_not_one():
    assert rated(warning(0, problem(1, 0))) == [("above", 0, "wind_slab")]
    assert rated(warning(3, problem(1, 400), tendency=True)) == []


def test_a_band_the_region_does_not_reach_is_left_out():
    assert rated(warning(3, problem(1, 0)), bands={"below": 700, "near": None, "above": None}) == [("below", 3, "wind_slab")]


def test_a_problem_they_left_unnamed_still_says_where():
    assert rated(warning(2, problem(1, 700, kind=0), problem(1, 400, kind=37, rank=2))) == [("above", 2, "deep_slab")]


@pytest.mark.parametrize("kind, name", [(3, "dry_loose"), (5, "wet_loose"), (7, "storm_slab"), (10, "wind_slab"), (30, "persistent_slab"),
                                        (37, "deep_slab"), (45, "wet_slab"), (50, "glide")])
def test_each_of_their_problem_types_has_its_name(kind, name):
    assert rated(warning(3, problem(1, 600, kind=kind))) == [("above", 3, name)]


def test_a_problem_we_have_no_name_for_stops_it():
    with pytest.raises(ValueError, match="99"):
        rated(warning(3, problem(1, 0, kind=99)))


def test_the_rows_read_back_as_labels(tmp_path):
    path = tmp_path / "labels.csv"
    path.write_text(varsom.to_csv(varsom.rows("lyngen", [warning(3, problem(1, 400)), warning(2, day="2019-02-15")], BANDS)), encoding="utf-8")
    got = labels.read_labels(path)
    assert [(g.center, g.zone, g.day.isoformat(), g.band, g.level) for g in got] == [
        ("lyngen", "3010", "2019-02-14", "near", 3), ("lyngen", "3010", "2019-02-14", "above", 3), ("lyngen", "3010", "2019-02-15", "above", 2)]


class Says:
    def __init__(self, doc):
        self.doc, self.asked = doc, []

    def get(self, url):
        self.asked.append(url)
        return json.dumps(self.doc).encode()


def test_fetch_keeps_only_what_the_labels_need():
    full = {**warning(2), "MainText": "long", "AvalancheProblems": [{**problem(1, 400), "AvalancheAdvice": "long"}]}
    del full["problems"]
    http = Says([full])
    assert varsom.fetch(http, 3010, "2019-02-14", "2019-02-14", CFG) == [warning(2, problem(1, 400))]
    assert http.asked[0].endswith("/AvalancheWarningByRegion/Detail/3010/2/2019-02-14/2019-02-14")
    with pytest.raises(ValueError, match="3010"):
        varsom.fetch(http, 3011, "2019-02-14", "2019-02-14", CFG)


def answer(*days):
    return Says([{k: v for k, v in warning(2, day=d).items() if k != "problems"} | {"AvalancheProblems": None} for d in days])


@pytest.mark.parametrize("days", [(), ("2019-02-14",), ("2019-02-14", "2019-02-14", "2019-02-15"), ("2019-02-13", "2019-02-14")])
def test_fetch_refuses_an_answer_without_one_rating_for_each_day(days):
    with pytest.raises(ValueError, match="2 days"):
        varsom.fetch(answer(*days), 3010, "2019-02-14", "2019-02-15", CFG)
    assert len(varsom.fetch(answer("2019-02-15", "2019-02-14"), 3010, "2019-02-14", "2019-02-15", CFG)) == 2


def test_a_winter_that_is_not_over_is_not_asked_for(tmp_path, monkeypatch):
    (tmp_path / "t.json").write_text(json.dumps({"lyngen": {"bands_m": BANDS}}), encoding="utf-8")
    monkeypatch.setattr(cli, "AVY_NORWAY_TREELINE", str(tmp_path / "t.json"))
    monkeypatch.setattr(varsom, "fetch", lambda *a: pytest.fail("asked"))
    winter = str(date.today().year - (date.today().month < 5))
    argv = ["avy-norway-ratings", "--raw", str(tmp_path / "raw"), "--out", str(tmp_path / "l.csv"), "--first-winter", winter,
            "--last-winter", winter, "--region", "lyngen"]
    assert cli.main(argv) == 1
    assert not (tmp_path / "raw").exists() and not (tmp_path / "l.csv").exists()


def test_the_command_keeps_what_it_fetched_and_does_not_ask_twice(tmp_path, monkeypatch, capsys):
    (tmp_path / "t.json").write_text(json.dumps({"lyngen": {"bands_m": BANDS}}), encoding="utf-8")
    monkeypatch.setattr(cli, "AVY_NORWAY_TREELINE", str(tmp_path / "t.json"))
    monkeypatch.setattr(cli.time, "sleep", lambda s: None)
    asked = []

    def fetch(http, region, first, last, cfg):
        asked.append((region, first, last))
        return [warning(3, problem(1, 400), day=f"{first[:4]}-12-01")]

    monkeypatch.setattr(varsom, "fetch", fetch)
    argv = ["avy-norway-ratings", "--raw", str(tmp_path / "raw"), "--out", str(tmp_path / "l.csv"), "--first-winter", "2016",
            "--last-winter", "2017", "--region", "lyngen"]
    assert cli.main(argv) == 0 and cli.main(argv) == 0
    assert asked == [(3010, "2016-11-01", "2017-04-30"), (3010, "2017-11-01", "2018-04-30")]
    assert len(labels.read_labels(tmp_path / "l.csv")) == 4
