import dataclasses
import json

import numpy as np
import pytest

from socal_snow import cli
from socal_snow.avy import train, trainreport
from socal_snow.avy.forest import Forest
from tests.test_avy_train import QUICK, TABLES, by_snow, ratings

EX = train.examples(ratings(by_snow), TABLES, QUICK, moved={"low": TABLES, "high": TABLES})
COUNTS = {"joined": len(EX.level), "no_rating": 3, "no_weather": 2, "short_day": 1, "other_center": 0, "unrated_weather": 9}
REPORT = trainreport.build(EX, COUNTS, QUICK)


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


@pytest.mark.parametrize("model, storm, zones, want", [
    (0.5, 0.4, [(0.5, 0.4), (0.5, 0.4), (0.3, 0.4)], "better"),
    (0.5, 0.4, [(0.9, 0.4), (0.3, 0.4), (0.3, 0.4)], "no better"),
    (0.4, 0.5, [(0.5, 0.4), (0.5, 0.4), (0.3, 0.4)], "no better"),
    (0.4, 0.4, [(0.5, 0.4), (0.5, 0.4), (0.5, 0.4)], "no better"),
    (None, 0.4, [(None, 0.4)] * 3, "no better"),
])
def test_better_takes_being_ahead_overall_and_in_two_thirds_of_the_zones(model, storm, zones, want):
    assert trainreport.verdict(model, storm, zones) == want


def test_the_text_leads_with_the_verdict_and_says_what_it_is_not():
    text = trainreport.markdown(REPORT)
    head = text.split("## ")[0]
    assert "Not an avalanche forecast" in head
    assert "better than the storm rule" in head
    assert "None" not in text and "nan" not in text and "-0.00" not in text


def test_bands_moved_to_the_same_height_change_nothing():
    assert REPORT["moved"]["low"]["kappa"] == REPORT["new_range"]["methods"]["model"]["kappa"]


def test_the_command_writes_the_report_and_models_that_load(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(cli, "_zone_of_center", lambda: {z.upper(): z for z in TABLES})
    monkeypatch.setattr(cli.config, "load_config", lambda: QUICK)
    labels = ["center,zone,date,band,level,problems"]
    labels += [f"{r['zone'].upper()},z,{r['date']},{r['band']},{r['level']},{r['problems']}" for r in ratings(by_snow)]
    (tmp_path / "labels.csv").write_text("\n".join(labels) + "\n", encoding="utf-8")
    for name in ("days", "low", "high"):
        (tmp_path / name).mkdir()
        for z, text in TABLES.items():
            (tmp_path / name / f"{z}.csv").write_text(text, encoding="utf-8")
    argv = ["avy-train", "--labels", str(tmp_path / "labels.csv"), "--out", str(tmp_path / "out")]
    for name in ("days", "low", "high"):
        argv += [f"--{name}", str(tmp_path / name)]
    assert cli.main(argv) == 0
    assert "better than the storm rule" in capsys.readouterr().out
    out = tmp_path / "out"
    assert json.loads((out / "report.json").read_text(encoding="utf-8"))["verdict"] == REPORT["verdict"]
    level = Forest.load(out / "level.npz")
    assert level.shares(EX.x[:5]).shape == (5, len(level.classes))
    made = json.loads((out / "model.json").read_text(encoding="utf-8"))
    assert made["rows"] == len(EX.level) and len(made["inputs"]) == 64
    # wet was never named, so there is nothing to learn it from
    assert sorted(made["models"]) == ["level", "storm", "wind"] and not (out / "wet.npz").exists()


def test_the_input_hash_follows_the_ratings_and_the_weather():
    a = trainreport.inputs_hash(b"x", TABLES)
    assert a == trainreport.inputs_hash(b"x", dict(reversed(TABLES.items())))
    assert a != trainreport.inputs_hash(b"y", TABLES)
    assert a != trainreport.inputs_hash(b"x", {**TABLES, "north": TABLES["south"]})


def test_too_early_ratings_reach_the_report():
    r = trainreport.build(dataclasses.replace(EX, too_early=7), COUNTS, QUICK)
    assert r["left_out"]["too_early"] == 7 and "7 " in trainreport.markdown(r)


def test_bands_are_listed_from_the_bottom_up():
    band = np.array(["above", "below", "near"] * (len(EX.level) // 3 + 1))[: len(EX.level)]
    r = trainreport.build(dataclasses.replace(EX, band=band), COUNTS, QUICK)
    assert list(r["by_band"]["model"]) == ["below", "near", "above"]
