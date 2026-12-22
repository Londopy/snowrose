import dataclasses
import json
from datetime import date

import numpy as np
import pytest

from socal_snow import cli
from socal_snow.avy import features, train, trainreport
from socal_snow.avy.forest import Forest
from tests.test_avy_train import QUICK, TABLES, by_snow, ratings

EX = train.examples(ratings(by_snow), TABLES, QUICK, moved={"low": TABLES, "high": TABLES})
COUNTS = {"joined": len(EX.level), "no_rating": 3, "no_weather": 2, "short_day": 1, "other_center": 4, "unrated_weather": 9}
REPORT = trainreport.build(EX, COUNTS, QUICK)
DRY = {z: "\n".join([t.split("\n")[0], *(",".join([*(c := ln.split(","))[:5], "0.0", *c[6:]]) for ln in t.split("\n")[1:] if ln)]) + "\n"
       for z, t in TABLES.items()}


def test_each_split_scores_every_method_on_the_same_rows():
    for split in ("new_range", "new_winter"):
        got = REPORT[split]["methods"]
        assert list(got) == ["model", "storm", "commonest", "yesterday"]
        assert got["model"]["rows"] == got["storm"]["rows"] == got["commonest"]["rows"] == len(EX.level)
        assert got["yesterday"]["rows"] == (EX.yesterday > 0).sum()


def test_the_winter_range_is_the_worst_and_best_single_winter():
    shown = train.predict(EX, train.new_range_folds(EX), QUICK)["model"]
    each = [trainreport.kappa(shown[EX.winter == w], EX.level[EX.winter == w]) for w in np.unique(EX.winter)]
    assert REPORT["new_range"]["methods"]["model"]["winters"] == pytest.approx([min(each), max(each)])


AHEAD, BEHIND = (0.5, 0.4), (0.3, 0.4)


@pytest.mark.parametrize("model, storm, zones, winters, want", [
    (0.5, 0.4, [AHEAD, AHEAD, BEHIND], [AHEAD, AHEAD, BEHIND], "better"),
    (0.5, 0.4, [(0.9, 0.4), BEHIND, BEHIND], [AHEAD] * 3, "no better"),
    (0.5, 0.4, [AHEAD] * 3, [(0.9, 0.4), BEHIND, BEHIND], "no better"),
    (0.4, 0.5, [AHEAD] * 3, [AHEAD] * 3, "no better"),
    (0.4, 0.4, [AHEAD] * 3, [AHEAD] * 3, "no better"),
    (0.09, -0.01, [AHEAD] * 3, [AHEAD] * 3, "no better"),
    (0.1, -0.01, [AHEAD] * 3, [AHEAD] * 3, "better"),
    (None, 0.4, [(None, 0.4)] * 3, [(None, 0.4)] * 3, "no better"),
])
def test_better_takes_some_skill_and_being_ahead_overall_and_in_most_zones_and_winters(model, storm, zones, winters, want):
    assert trainreport.verdict(model, storm, zones, winters) == want


def test_ratings_the_weather_has_no_part_in_never_make_the_model_better():
    for seed in range(4):
        level = np.random.default_rng(seed).permutation(EX.level)
        r = trainreport.build(dataclasses.replace(EX, level=level, moved={}), COUNTS, QUICK)
        assert r["verdict"] == "no better"
        assert "No skill" in trainreport.opening(r)


def test_the_text_leads_with_the_verdict_and_says_what_it_is_not():
    text = trainreport.markdown(REPORT)
    head = text.split("## ")[0]
    assert "Not an avalanche forecast" in head
    assert "the model is better than the storm rule" in head and "No skill" not in head
    assert "None" not in text and "nan" not in text and "-0.00" not in text


def test_bands_moved_to_the_same_height_change_nothing():
    assert REPORT["moved"]["low"]["kappa"] == REPORT["new_range"]["methods"]["model"]["kappa"]


def test_the_input_hash_follows_the_ratings_and_the_weather():
    a = trainreport.inputs_hash(b"x", TABLES)
    assert a == trainreport.inputs_hash(b"x", dict(reversed(TABLES.items())))
    assert a != trainreport.inputs_hash(b"y", TABLES)
    assert a != trainreport.inputs_hash(b"x", {**TABLES, "north": TABLES["south"]})
    assert trainreport.inputs_hash(b"x", TABLES, DRY) != trainreport.inputs_hash(b"x", DRY, TABLES)


def test_too_early_ratings_reach_the_report():
    r = trainreport.build(dataclasses.replace(EX, too_early=7), COUNTS, QUICK)
    assert r["left_out"]["too_early"] == 7 and "7 " in trainreport.markdown(r)


def test_bands_are_listed_from_the_bottom_up():
    band = np.array(["above", "below", "near"] * (len(EX.level) // 3 + 1))[: len(EX.level)]
    r = trainreport.build(dataclasses.replace(EX, band=band), COUNTS, QUICK)
    assert list(r["new_range"]["by_band"]["model"]) == ["below", "near", "above"]


def tiny():
    """24 rows made by hand: 2 zones, 2 winters, 3 days, 2 bands. The weather is never looked at."""
    rows = [(z, w, d, b) for z in ("a", "b") for w in (1, 2) for d in range(3) for b in ("below", "above")]
    n = len(rows)
    level = np.tile([1, 2, 3, 4], n // 4)
    named = {g: np.zeros(n, bool) for g in train.GROUPS}
    named["storm"][[0, 1, 2, 3]] = True
    named["wind"][[6, 7, 8]] = True
    unseen = np.zeros(n, bool)
    unseen[[0, 5, 9, 10]] = True
    x = np.zeros((n, len(features.NAMES)))
    return train.Examples(
        zone=np.array([r[0] for r in rows]), day=np.array([date(2016 + r[1], 12, 1 + r[2]) for r in rows], dtype=object),
        winter=np.array([r[1] for r in rows]), band=np.array([r[3] for r in rows]), x=x, level=level, storm=np.zeros(n, bool),
        yesterday=np.roll(level, 1), problems=named, unseen=unseen, moved={"lower": x, "higher": x},
    )


def perfect(ex):
    return ex.level.copy()


def flat(ex):
    return np.ones(len(ex.level), int)


def fake(range_says, winter_says):
    def predict(ex, folds, cfg):
        says = winter_says if len(folds) == len(np.unique(ex.winter)) else range_says
        out = {name: says[name](ex) for name in ("model", "storm", "commonest")}
        out.update({name: says[name](ex) for name in ex.moved})
        return out

    return predict


CALLED = {"storm": [0, 1, 2, 4, 5], "wind": [6, 7, 9], "wet": []}


def built(monkeypatch, range_says, winter_says):
    ex = tiny()
    called = {g: np.isin(np.arange(len(ex.level)), CALLED[g]) for g in train.GROUPS}
    monkeypatch.setattr(trainreport, "predict", fake(range_says, winter_says))
    monkeypatch.setattr(trainreport, "predict_problems", lambda ex, folds, cfg: called)
    return trainreport.build(ex, COUNTS, QUICK)


WINS = {"model": perfect, "storm": flat, "commonest": flat, "lower": flat, "higher": perfect}
LOSES = {"model": flat, "storm": perfect, "commonest": flat}


def test_the_verdict_and_each_table_come_from_the_split_they_are_named_for(monkeypatch):
    r = built(monkeypatch, WINS, LOSES)
    assert r["verdict"] == "better"
    assert r["new_range"]["methods"]["model"]["kappa"] == pytest.approx(1)
    assert r["new_range"]["methods"]["storm"]["kappa"] == pytest.approx(0, abs=1e-9)
    assert r["new_winter"]["methods"]["model"]["kappa"] == pytest.approx(0, abs=1e-9)
    assert r["new_winter"]["methods"]["storm"]["kappa"] == pytest.approx(1)
    assert r["moved"]["lower"]["kappa"] == pytest.approx(0, abs=1e-9)
    assert r["moved"]["higher"]["kappa"] == pytest.approx(1)


def test_a_model_that_wins_only_on_winters_is_no_better(monkeypatch):
    r = built(monkeypatch, {**LOSES, "lower": flat, "higher": flat}, {"model": perfect, "storm": flat, "commonest": flat})
    assert r["verdict"] == "no better"
    assert "the model is no better than the storm rule" in trainreport.opening(r)


def test_the_opening_says_the_verdict_it_has(monkeypatch):
    r = built(monkeypatch, WINS, LOSES)
    assert "the model is better than the storm rule" in trainreport.opening(r)
    assert "the model is no better than the storm rule" in trainreport.opening({**r, "verdict": "no better"})


def test_rows_and_days_unseen_and_the_problem_shares_are_what_they_are(monkeypatch):
    r = built(monkeypatch, WINS, LOSES)
    assert (r["rows"], r["days"]) == (24, 12)
    assert r["unseen"] == pytest.approx(4 / 24)
    assert r["problems"]["storm"] == pytest.approx({"named": 4 / 24, "caught": 3 / 4, "false_calls": 2 / 5})
    assert r["problems"]["wind"] == pytest.approx({"named": 3 / 24, "caught": 2 / 3, "false_calls": 1 / 3})
    assert r["problems"]["wet"] == {"named": 0.0, "caught": None, "false_calls": None}


def test_the_text_says_what_was_left_out_and_percentages_out_of_a_hundred(monkeypatch):
    text = trainreport.markdown(built(monkeypatch, WINS, LOSES))
    assert "Left out: 3 with no rating given, 2 with no weather, 4 from other centers, 1 on a day short of 24 hours of weather and 0 without three whole days" in text
    assert "exactly right 100% of the time" in text


def command(tmp_path, monkeypatch, low, high):
    monkeypatch.setattr(cli, "_zone_of_center", lambda: {z.upper(): z for z in TABLES})
    monkeypatch.setattr(cli.config, "load_config", lambda: QUICK)
    lines = ["center,zone,date,band,level,problems"]
    lines += [f"{r['zone'].upper()},z,{r['date']},{r['band']},{r['level']},{r['problems']}" for r in ratings(by_snow)]
    labels = tmp_path / "labels.csv"
    labels.write_text("\n".join(lines) + "\n", encoding="utf-8")
    argv = ["avy-train", "--labels", str(labels), "--out", str(tmp_path / "out"), "--models", str(tmp_path / "models")]
    for name, tables in (("days", TABLES), ("low", low), ("high", high)):
        (tmp_path / name).mkdir()
        for z, text in tables.items():
            (tmp_path / name / f"{z}.csv").write_text(text, encoding="utf-8")
        argv += [f"--{name}", str(tmp_path / name)]
    assert cli.main(argv) == 0
    return tmp_path / "out", tmp_path / "models", labels


def test_the_low_folder_is_the_lower_heights_and_the_high_folder_the_higher(tmp_path, monkeypatch):
    out, _, _ = command(tmp_path, monkeypatch, low=DRY, high=TABLES)
    r = json.loads((out / "report.json").read_text(encoding="utf-8"))
    base = r["new_range"]["methods"]["model"]["kappa"]
    assert r["moved"]["higher"]["kappa"] == pytest.approx(base)
    assert r["moved"]["lower"]["kappa"] < base - 0.3


def test_model_json_carries_the_verdict_the_hash_of_the_inputs_and_a_level_model_of_the_levels(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(trainreport, "verdict", lambda *a: "no better")
    out, models, labels = command(tmp_path, monkeypatch, low=TABLES, high=TABLES)
    made = json.loads((models / "model.json").read_text(encoding="utf-8"))
    assert made["verdict"] == "no better" == json.loads((out / "report.json").read_text(encoding="utf-8"))["verdict"]
    assert made["inputs"] == trainreport.inputs_hash(labels.read_bytes(), TABLES, TABLES, TABLES)
    assert made["rows"] == len(EX.level) and made["learned_with"].startswith("scikit-learn ")
    assert Forest.load(models / "level.npz").classes.tolist() == sorted(set(EX.level.tolist()))
    for band, (quiet, on) in made["storm_levels"].items():
        assert (quiet, on) == train.storm_levels(EX.storm[EX.band == band], EX.level[EX.band == band])
    assert set(made["storm_levels"]) == set(EX.band.tolist())
    assert "the model is no better than the storm rule" in capsys.readouterr().out


def test_the_models_stay_out_of_the_reports_folder_and_an_old_one_is_cleared(tmp_path, monkeypatch):
    (tmp_path / "models").mkdir()
    (tmp_path / "models" / "wet.npz").write_bytes(b"from a run that had wet slabs")
    out, models, _ = command(tmp_path, monkeypatch, low=TABLES, high=TABLES)
    assert sorted(p.name for p in out.iterdir()) == ["report.json", "report.md"]
    # wet was never named, so there is nothing to learn it from
    assert sorted(p.name for p in models.iterdir()) == ["level.npz", "model.json", "storm.npz", "wind.npz"]


def test_each_split_is_scored_by_band():
    for split in ("new_range", "new_winter"):
        assert REPORT[split]["by_band"]["model"]["below"]["rows"] == len(EX.level)


def test_a_model_that_wins_every_zone_on_one_winter_alone_is_no_better(monkeypatch):
    says = {
        **WINS,
        "model": lambda ex: np.where(ex.winter == 1, ex.level, 1),
        "storm": lambda ex: np.where(ex.winter == 2, np.minimum(ex.level, 2), 1),
    }
    r = built(monkeypatch, says, WINS)
    model, storm = r["by_zone"]["model"], r["by_zone"]["storm"]
    assert all(model[z]["kappa"] > storm[z]["kappa"] for z in model)
    assert r["verdict"] == "no better"


def test_norways_report_credits_its_sources_and_says_what_its_levels_are():
    text = trainreport.markdown({**REPORT, "source": "norway"})
    assert "Varsler fra Sn\u00f8skredvarslingen i Norge og www.varsom.no" in text
    assert "NORA3" in text and "CC BY 4.0" in text and "one level for a region" in text
    assert "HRRR" not in text and "| region | rows" in text
    assert "HRRR" in trainreport.markdown(REPORT) and "varsom" not in trainreport.markdown(REPORT)


def test_the_command_learns_from_norway_without_the_sun(tmp_path, monkeypatch):
    regions, trusted = dict(zip(("lyngen", "romsdal", "hardanger"), TABLES)), []
    monkeypatch.setattr(train, "storm_pairs", lambda ex, band=None: trusted.append(band) or {str(b): [2, 4] for b in np.unique(ex.band)})
    dark = {z: "\n".join(ln if not k else ln.rsplit(",", 1)[0] + ",nan" for k, ln in enumerate(t.replace(",below,", ",above,").splitlines())) + "\n" for z, t in TABLES.items()}
    monkeypatch.setattr(cli.config, "load_config", lambda: QUICK)
    argv = ["avy-train", "--source", "norway", "--labels", str(tmp_path / "l.csv"), "--out", str(tmp_path / "out"), "--models", str(tmp_path / "m")]
    lines = ["center,zone,date,band,level,problems"]
    back = {z: r for r, z in regions.items()}
    lines += [f"{back[r['zone']]},1,{r['date']},above,{r['level']},{r['problems']}" for r in ratings(by_snow)]
    (tmp_path / "l.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")
    for name in ("days", "low", "high"):
        (tmp_path / name).mkdir()
        for region, zone in regions.items():
            (tmp_path / name / f"{region}.csv").write_text(dark[zone], encoding="utf-8")
        argv += [f"--{name}", str(tmp_path / name)]
    assert cli.main(argv) == 0
    made = json.loads((tmp_path / "m" / "model.json").read_text(encoding="utf-8"))
    assert made["source"] == "norway" and "sun" not in made["features"]
    assert made["storm_levels"] == {"above": [2, 4]} and trusted == ["above"]
    assert Forest.load(tmp_path / "m" / "level.npz").names == tuple(made["features"])
    r = json.loads((tmp_path / "out" / "report.json").read_text(encoding="utf-8"))
    assert r["rows"] == len(EX.level) and list(r["by_zone"]["model"]) == sorted(regions)
    assert r["source"] == "norway"
    assert "Varsler fra Sn\u00f8skredvarslingen i Norge og www.varsom.no" in (tmp_path / "out" / "report.md").read_text(encoding="utf-8")
