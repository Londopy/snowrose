import dataclasses
import json
from datetime import date, datetime, timedelta, timezone

import numpy as np
import pytest
from socal_snowpack.grid import NB
from socal_snowpack.params import load_params

from socal_snow import cli, config, points
from socal_snow.cli import Tables
from socal_snow.hindcast import coverreport
from socal_snow.hindcast.coverreport import Season
from socal_snow.hindcast.snowcover import Observation, load_settings
from tests.rows import row
from tests.test_run import GROUND, ZONES

SETTINGS = load_settings()
DAY, HOUR = timedelta(days=1), timedelta(hours=1)
STAMP = {"socal_snow": "test"}
N, E, S = 0, 2, 4
CELLS = 40


def zone(model, last, bare, index=None):
    """One zone's winter. model is its first bare day in the model, None for snow to the end,
    "never" for ten days of snow. last and bare are the scenes' last snowy and first bare day
    (bare None for snow to the end, last None for no snow at all); index the same two days by
    the snow index, where it differs."""
    return {"model": model, "scenes": (last, bare), "index": index or (last, bare)}


def _counts(day, year, last, bare):
    """Valid and snow cells on a scene day: snow from 1 December to last, unseen until bare."""
    snowy = last is not None and date(year, 12, 1) <= day <= last
    unseen = last is not None and bare is not None and last < day < bare
    return (0 if unseen else CELLS), (CELLS if snowy else 0)


def season(year, area, zones):
    """A one-peak area's winter, with a scene every day from 1 November to 30 June."""
    cells = np.zeros((1, NB, 8), np.int32)
    days = [date(year, 11, 1) + i * DAY for i in range((date(year + 1, 5, 1) - date(year, 11, 1)).days)]
    swe = np.zeros((len(days), 1, NB, 8), np.float32)
    for (band, sector), z in zones.items():
        cells[0, band, sector] = CELLS
        end = date(year, 12, 11) if z["model"] == "never" else z["model"] or date(year + 1, 5, 1)
        swe[[date(year, 12, 1) <= d < end for d in days], 0, band, sector] = 100.0
    observations = []
    for i in range((date(year + 1, 7, 1) - date(year, 11, 1)).days):
        day = date(year, 11, 1) + i * DAY
        valid, snow, index = (np.zeros((1, NB, 8), np.int32) for _ in range(3))
        for (band, sector), z in zones.items():
            valid[0, band, sector], snow[0, band, sector] = _counts(day, year, *z["scenes"])
            index[0, band, sector] = _counts(day, year, *z["index"])[1]
        when = datetime(day.year, day.month, day.day, 18, 40, tzinfo=timezone.utc)
        observations.append(Observation(f"S2A_11SMT_{day:%Y%m%d}_0_L2A", when, "11SMT", valid, snow, index))
    return Season(year, area, cells, days, swe, observations)


def march(year, day):
    return date(year + 1, 3, day)


def april(year, day):
    return date(year + 1, 4, day)


def world(index_bare=None):
    """Three winters of two areas. South-facing zones run early, north-facing ones are close,
    and the east-facing zone has a melt-out in only two winters. index_bare is the day of March
    the snow index first shows the south zones bare, where that is not the classification's."""
    out = []

    def by_index(year):
        return index_bare and (march(year, index_bare - 1), march(year, index_bare))

    for year, south, north in ((2020, 1, 12), (2021, 10, 18), (2022, 22, 3)):
        out.append(season(year, "baldy", {
            (2, S): zone(march(year, south), march(year, 20), march(year, 25), by_index(year)),
            (3, N): zone(april(year, north), april(year, 10), april(year, 15)),
            (1, E): zone("never" if year == 2022 else march(year, 5 if year == 2020 else 1),
                         march(year, 25 if year == 2020 else 31), march(year, 28) if year == 2020 else april(year, 2)),
        }))  # fmt: skip
    out.append(season(2020, "jacinto", {(2, S): zone(march(2020, 14), march(2020, 20), march(2020, 25), by_index(2020)),
                                        (3, N): zone(april(2020, 23), april(2020, 10), april(2020, 15))}))  # fmt: skip
    out.append(season(2021, "jacinto", {(2, S): zone(None, march(2021, 20), march(2021, 25), by_index(2021)),
                                        (3, N): zone(april(2021, 12), april(2021, 10), april(2021, 15))}))  # fmt: skip
    out.append(season(2022, "jacinto", {(2, S): zone(None, date(2023, 6, 2), date(2023, 6, 7), by_index(2022)),
                                        (3, N): zone("never", april(2022, 10), april(2022, 15))}))  # fmt: skip
    return out


@pytest.fixture(scope="module")
def result():
    return coverreport.summarize(world(), [], SETTINGS, STAMP)


def group(result, test, by, name):
    return next(r for r in result["melt_out"][test][by] if r["group"] == name)


def test_the_south_row_counts_every_way_a_zone_winter_can_fall(result):
    # errors -19, -10, 0, -6, at least +37, and one censored
    row = group(result, "classification", "aspect", "S")
    assert row == {"group": "S", "zone_winters": 6, "compared": 5, "within": 2, "early": 2, "late": 1,
                   "median_days": -6.0, "bounds": 1, "censored": 1, "left_out": 0, "winters": 3, "after_record": 0}  # fmt: skip


def test_the_north_row_leaves_out_a_winter_with_no_melt_out(result):
    # errors 0, +3, -7, +8, 0
    row = group(result, "classification", "aspect", "N")
    assert row == {"group": "N", "zone_winters": 6, "compared": 5, "within": 4, "early": 0, "late": 1,
                   "median_days": 0.0, "bounds": 0, "censored": 0, "left_out": 1, "winters": 3, "after_record": 0}  # fmt: skip


def test_an_aspect_with_no_steep_terrain_has_an_empty_row(result):
    row = group(result, "classification", "aspect", "W")
    assert row["zone_winters"] == 0 and row["compared"] == 0 and row["median_days"] is None


def test_rows_by_band_and_by_winter(result):
    assert group(result, "classification", "band", "8,500-9,500 ft")["zone_winters"] == 6
    assert group(result, "classification", "band", "7,500-8,500 ft")["compared"] == 2
    # 2020-21: south -19 and -6, north 0 and +8, east -20
    row = group(result, "classification", "winter", "2020-21")
    assert (row["compared"], row["within"], row["early"], row["late"], row["median_days"]) == (5, 2, 2, 1, -6.0)
    assert result["melt_out"]["classification"]["all"]["zone_winters"] == 15


def verdict(result, aspect):
    return next(v for v in result["verdicts"] if v["aspect"] == aspect)


def test_verdicts_for_close_early_and_too_few_winters(result):
    assert verdict(result, "N") == {"aspect": "N", "classification": "within about a week",
                                    "index": "within about a week", "agree": True}  # fmt: skip
    assert verdict(result, "S")["classification"] == "early by a median of 6 days"
    assert verdict(result, "E")["classification"] == "too few winters"
    assert verdict(result, "W")["classification"] == "too few winters"


def test_a_late_aspect_says_so():
    late = [season(y, "baldy", {(2, S): zone(april(y, 20), march(y, 20), march(y, 25))}) for y in (2020, 2021, 2022)]
    r = coverreport.summarize(late, [], SETTINGS, STAMP)
    assert verdict(r, "S")["classification"] == "late by a median of 26 days"


def test_an_aspect_split_both_ways_is_called_mixed():
    days = (march(2020, 1), march(2020, 22), april(2020, 20), march(2020, 21))
    split = [season(2020 + i, "baldy", {(2, S): zone(d + 365 * i * DAY, march(2020 + i, 20), march(2020 + i, 25))})
             for i, d in enumerate(days[:3])]  # fmt: skip
    split.append(season(2020, "jacinto", {(2, S): zone(days[3], march(2020, 20), march(2020, 25))}))
    # errors -19, 0, +26 and 0: half within, so close
    assert verdict(coverreport.summarize(split, [], SETTINGS, STAMP), "S")["classification"] == "within about a week"
    # without the fourth: a third within and a median of 0
    r = coverreport.summarize(split[:3], [], SETTINGS, STAMP)
    assert verdict(r, "S")["classification"] == "mixed: 33% over a week early, 33% over a week late"


def test_the_two_tests_are_kept_apart_and_a_disagreement_is_said():
    # by the index the south zones are bare from 5 March: errors -3, +5, +17, +9, and at least +57 twice
    r = coverreport.summarize(world(index_bare=5), [], SETTINGS, STAMP)
    assert group(r, "classification", "aspect", "S")["median_days"] == -6.0
    south = group(r, "index", "aspect", "S")
    assert (south["compared"], south["within"], south["late"], south["bounds"], south["median_days"]) == (6, 2, 4, 2, 13.0)
    v = verdict(r, "S")
    assert v["classification"] == "early by a median of 6 days" and v["index"] == "late by a median of 13 days"
    assert v["agree"] is False
    text = coverreport.to_markdown(r)
    assert "- S: the two tests disagree. Classification: early by a median of 6 days. Index: late by a median of 13 days." in text
    assert "- N: within about a week by both tests." in text


def one_zone(model=march(2020, 1)):
    return season(2020, "baldy", {(2, S): zone(model, march(2020, 20), march(2020, 25))})


def test_snow_that_fell_after_the_models_record_is_counted_and_owned_up_to():
    s = one_zone()
    for o in s.observations:
        if date(2021, 5, 10) <= o.when.date() <= date(2021, 5, 20):
            o.snow[0, 2, S] = o.index[0, 2, S] = CELLS
    r = coverreport.summarize([s], [], SETTINGS, STAMP)
    # the model's 1 March against a bracket of 20 to 21 May
    south = group(r, "classification", "aspect", "S")
    assert (south["compared"], south["early"], south["median_days"], south["after_record"]) == (1, 1, -80.0, 1)
    assert "In 1 / 1 of the compared zone-winters the scenes' last snow fell after the model's record ended, on ground at least one scene had shown bare." in coverreport.to_markdown(r)
    assert group(coverreport.summarize([one_zone()], [], SETTINGS, STAMP), "classification", "aspect", "S")["after_record"] == 0


def test_late_snow_is_only_counted_where_the_zone_winter_was_compared():
    s = one_zone("never")
    for o in s.observations:
        if date(2021, 5, 10) <= o.when.date() <= date(2021, 5, 20):
            o.snow[0, 2, S] = o.index[0, 2, S] = CELLS
    south = group(coverreport.summarize([s], [], SETTINGS, STAMP), "classification", "aspect", "S")
    assert (south["left_out"], south["after_record"]) == (1, 0)


def test_snow_on_the_day_is_counted_scene_by_scene():
    r = coverreport.summarize([one_zone()], [], SETTINGS, STAMP)
    south = next(x for x in r["on_the_day"]["classification"]["aspect"] if x["group"] == "S")
    # 181 model days, four of them between the last snowy and first bare scene
    assert south == {"group": "S", "judged": 177, "agree": 157, "model_bare_scene_snow": 20, "model_snow_scene_bare": 0}
    mar = next(x for x in r["on_the_day"]["classification"]["month"] if x["group"] == "March")
    assert mar == {"group": "March", "judged": 27, "agree": 7, "model_bare_scene_snow": 20, "model_snow_scene_bare": 0}
    assert [x["group"] for x in r["on_the_day"]["classification"]["month"]][-1] == "April"


def test_snow_on_the_day_counts_the_model_holding_snow_too_long():
    r = coverreport.summarize([one_zone(april(2020, 4))], [], SETTINGS, STAMP)
    south = next(x for x in r["on_the_day"]["classification"]["aspect"] if x["group"] == "S")
    # 25 March to 3 April
    assert (south["model_bare_scene_snow"], south["model_snow_scene_bare"], south["agree"]) == (0, 10, 167)


def test_coverage_counts_zone_scenes_judged_by_aspect_and_month():
    r = coverreport.summarize([one_zone()], [], SETTINGS, STAMP)
    cov = r["coverage"]
    assert cov["months"] == ["November", "December", "January", "February", "March", "April", "May", "June"]
    assert cov["zone_scenes"][S] == [30, 31, 31, 28, 31, 30, 31, 30]
    assert cov["judged"]["classification"][S] == [30, 31, 31, 28, 27, 30, 31, 30]
    assert cov["judged"]["index"][S] == [30, 31, 31, 28, 27, 30, 31, 30]
    assert cov["zone_scenes"][N] == [0] * 8
    assert r["winters"] == [{"winter": "2020-21", "scenes": 242, "scene_days": 242, "zone_scenes": 242,
                             "judged": {"classification": 238, "index": 238}}]  # fmt: skip


def test_a_scene_without_an_index_is_a_zone_scene_the_index_did_not_judge():
    s = one_zone()
    s.observations[0] = dataclasses.replace(s.observations[0], index=None, no_index="offset")
    r = coverreport.summarize([s], [], SETTINGS, STAMP)
    assert r["coverage"]["judged"]["index"][S][0] == 29 and r["coverage"]["judged"]["classification"][S][0] == 30
    assert r["coverage"]["zone_scenes"][S][0] == 30


def test_a_scene_shared_by_two_areas_is_one_scene():
    r = coverreport.summarize([one_zone(), dataclasses.replace(one_zone(), area="jacinto")], [], SETTINGS, STAMP)
    assert r["winters"][0]["scenes"] == 242 and r["winters"][0]["zone_scenes"] == 484


def test_the_two_snow_tests_are_set_against_each_other():
    r = coverreport.summarize(world(index_bare=5), [], SETTINGS, STAMP)
    a = r["tests_agree"]
    assert a["judged_by_both"] == a["both_snow"] + a["both_bare"] + a["classification_only"] + a["index_only"]
    # five south zone-winters from 5 to 20 March, and one from 5 March to 2 June
    assert a["classification_only"] == 5 * 16 + 90 and a["index_only"] == 0


def test_sensitivity_moves_only_with_the_setting_that_matters():
    thin = one_zone()
    # the model keeps 8 mm on the ground until the scenes' last snowy day
    thin.swe_mm[[march(2020, 1) <= d < march(2020, 20) for d in thin.dates], 0, 2, S] = 8.0
    patchy = season(2020, "baldy", {(3, N): zone(april(2020, 1), march(2020, 1), march(2020, 2))})
    for o in patchy.observations:
        if march(2020, 2) <= o.when.date() <= march(2020, 30):
            o.snow[0, 3, N] = o.index[0, 3, N] = 16
    r = coverreport.summarize([thin, patchy], [], SETTINGS, STAMP)
    rows = {x["label"]: x["within"]["classification"] for x in r["sensitivity"]}
    assert list(rows) == ["as set", "model_swe_mm 5", "model_swe_mm 20", "snow_frac 0.3", "snow_frac 0.7",
                          "min_episode_days 3", "min_episode_days 7", "short scene spells kept"]  # fmt: skip
    assert [rows[k][S] for k in rows] == [[0, 1], [1, 1], [0, 1], [0, 1], [0, 1], [0, 1], [0, 1], [0, 1]]
    assert [rows[k][N] for k in rows] == [[0, 1], [0, 1], [0, 1], [1, 1], [0, 1], [0, 1], [0, 1], [0, 1]]


def snowy_again(s, band, sector, first, last):
    for o in s.observations:
        if first <= o.when.date() <= last:
            o.snow[0, band, sector] = o.index[0, band, sector] = CELLS


def test_sensitivity_shows_what_the_short_spell_rules_do():
    # the scenes show snow again for four days in April; the model's 22 March is inside the bracket without them
    seen_briefly = one_zone(march(2020, 22))
    snowy_again(seen_briefly, 2, S, april(2020, 10), april(2020, 13))
    # the model has six more days of snow in April, which the scenes show too
    north = season(2020, "baldy", {(3, N): zone(march(2020, 1), april(2020, 5), april(2020, 8))})
    north.swe_mm[[april(2020, 1) <= d <= april(2020, 6) for d in north.dates], 0, 3, N] = 100.0
    r = coverreport.summarize([seen_briefly, north], [], SETTINGS, STAMP)
    rows = {x["label"]: x["within"]["classification"] for x in r["sensitivity"]}
    assert rows["as set"][S] == [1, 1] and rows["as set"][N] == [1, 1]
    # a spell of four days counts at three: the scenes' last snow is then 13 April, 22 days after the model's
    assert rows["min_episode_days 3"][S] == [0, 1] and rows["min_episode_days 3"][N] == [1, 1]
    # at seven the model's six days no longer count, and its melt-out falls back to 1 March
    assert rows["min_episode_days 7"][S] == [1, 1] and rows["min_episode_days 7"][N] == [0, 1]
    # keeping every snowy scene moves the scenes and leaves the model's short spells out as before
    assert rows["short scene spells kept"][S] == [0, 1] and rows["short scene spells kept"][N] == [1, 1]
    assert rows["model_swe_mm 5"][S] == [1, 1]


def test_the_report_says_how_far_the_scene_rule_goes_and_what_came_before_it(result):
    text = coverreport.to_markdown(result)
    assert "in practice snow seen in a single scene, however far apart the bare scenes around it" in text
    assert "can only make the scenes' melt-out earlier" in text
    assert "before any comparison was run" not in text
    assert "after one early look at a single area and winter" in text
    assert "No rule or threshold was changed after seeing these results." in text
    assert "from the first to the last snowy scene of each spell" in text


def test_notes_and_settings_are_carried(result):
    r = coverreport.summarize(world(), ["jacinto 2019-20: no scenes archived"], SETTINGS, STAMP)
    assert r["notes"] == ["jacinto 2019-20: no scenes archived"]
    assert result["settings"] == {"min_valid_frac": 0.5, "snow_frac": 0.5, "model_swe_mm": 10.0, "min_episode_days": 5,
                                  "min_snow_days": 14, "within_days": 7, "min_winters": 3}  # fmt: skip
    assert result["model"] == STAMP and result["notice"] == config.NOTICE
    assert result["source"] == "Contains modified Copernicus Sentinel data 2020-2023, processed by ESA."


def test_markdown_says_everything_plainly(result):
    text = coverreport.to_markdown(result)
    assert text.startswith("# Snow cover against Sentinel-2\n\n> **" + config.NOTICE + "**")
    assert "Contains modified Copernicus Sentinel data 2020-2023, processed by ESA." in text
    assert "socal_snow test" in text
    for heading in ("## How to read this", "## Melt-out by aspect", "## Verdict by aspect", "## Snow on the day",
                    "## Coverage", "## Sensitivity", "## The two snow tests", "## Limits"):  # fmt: skip
        assert heading in text
    assert "| S | 6 | 5 / 5 | 40% / 40% | -6 / -6 | 40% / 40% | 20% / 20% | 1 / 1 | 0 / 0 |" in text
    assert "| 2020-21 | 5 | 5 / 5 | 40% / 40% | -6 / -6 | 40% / 40% | 20% / 20% | 0 / 0 | 0 / 0 |" in text
    assert "- E: too few winters by both tests." in text
    assert "- S: early by a median of 6 days by both tests." in text


def test_the_report_claims_no_validation(result):
    text = coverreport.to_markdown(result).lower()
    assert "not validated" in text
    for word in ("validates", "is validated", "confirms", "proves", "accurate"):
        assert word not in text


def test_json_round_trips_and_gives_the_same_markdown(result):
    again = json.loads(json.dumps(result))
    assert again == result
    assert coverreport.to_markdown(again) == coverreport.to_markdown(result)


def test_an_archive_for_other_zones_is_refused():
    s = one_zone()
    s.observations[5].valid[0, 2, S] = CELLS + 1
    with pytest.raises(ValueError, match="baldy 2020-21 .* S2A_11SMT_20201106_0_L2A .* more cells"):
        coverreport.summarize([s], [], SETTINGS, STAMP)


BASE = config.load_config()
CFG = dataclasses.replace(
    BASE, hindcast=dataclasses.replace(BASE.hindcast, winters=[2021, 2022], winter_start="12-27", winter_end="01-06")
)
TABLES = {"baldy": Tables(ZONES, None, GROUND, None)}


def scene_file(data, year, scenes):
    path = data / "snowcover" / "baldy" / f"{year}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"area": "baldy", "winter": year, "slugs": ZONES.slugs, "cells": ZONES.cells.tolist(),
                                "scenes": scenes}), encoding="utf-8")  # fmt: skip


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    data = tmp_path_factory.mktemp("cover")
    start = datetime(2021, 12, 27, tzinfo=timezone.utc)
    for h in range(240):
        stormy = 60 <= h < 72
        points.append_row(data, "baldy", ZONES.slugs,
                          row(start + h * HOUR, n=2, t2m_c=-6.0, z0c_m=1500.0, precip_mm=4.0 if stormy else 0.0))  # fmt: skip
    full = ZONES.cells.tolist()
    scene_file(data, 2021, [
        {"id": "S2A_11SMT_20211228_0_L2A", "time": "2021-12-28T18:40Z", "tile": "11SMT", "valid": full, "snow": None, "index": None},
        {"id": "S2A_11SMT_20220102_0_L2A", "time": "2022-01-02T18:40Z", "tile": "11SMT", "valid": full, "snow": full, "index": full, "offset": 0},
        {"id": "S2A_11SMT_20220104_0_L2A", "time": "2022-01-04T18:40Z", "tile": "11SMT", "valid": None, "snow": None, "index": None},
    ])  # fmt: skip
    return coverreport.build(data, CFG, load_params(), TABLES, SETTINGS, STAMP)


def test_build_replays_the_archive_and_reads_the_scene_files(built):
    terrain = int((ZONES.cells > 0).sum())
    assert built["melt_out"]["classification"]["all"]["zone_winters"] == terrain
    # ten days of winter is no melt-out for anyone
    assert built["melt_out"]["classification"]["all"]["left_out"] == terrain
    assert built["winters"] == [{"winter": "2021-22", "scenes": 3, "scene_days": 3, "zone_scenes": 3 * terrain,
                                 "judged": {"classification": 2 * terrain, "index": 2 * terrain}}]  # fmt: skip
    day = built["on_the_day"]["classification"]["aspect"]
    # before the storm both are bare, after it both have snow
    assert sum(x["judged"] for x in day) == sum(x["agree"] for x in day) == 2 * terrain
    assert built["tests_agree"]["both_snow"] == terrain and built["tests_agree"]["both_bare"] == terrain


def test_build_notes_what_it_could_not_use(built):
    assert built["notes"] == ["baldy 2022-23: no weather archive"]
    assert built["source"] == "Contains modified Copernicus Sentinel data 2021-2022, processed by ESA."


def test_build_notes_a_winter_with_no_scenes(tmp_path):
    start = datetime(2021, 12, 27, tzinfo=timezone.utc)
    for h in range(240):
        points.append_row(tmp_path, "baldy", ZONES.slugs, row(start + h * HOUR, n=2, t2m_c=-6.0, z0c_m=1500.0))
    out = coverreport.build(tmp_path, CFG, load_params(), TABLES, SETTINGS, STAMP)
    assert out["notes"] == ["baldy 2021-22: no scenes archived", "baldy 2022-23: no weather archive"]
    assert "- baldy 2021-22: no scenes archived" in coverreport.to_markdown(out)


def test_cover_report_command_writes_both_files(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(cli.coverreport, "build", lambda *a: {"fake": True})
    monkeypatch.setattr(cli.coverreport, "to_markdown", lambda r: "# cover\n")
    assert cli.main(["cover-report", "--data", str(tmp_path), "--out", str(tmp_path / "docs")]) == 0
    assert (tmp_path / "docs" / "snowcover.md").read_text(encoding="utf-8") == "# cover\n"
    assert json.loads((tmp_path / "docs" / "snowcover.json").read_text(encoding="utf-8")) == {"fake": True}
    assert "snowcover.md" in capsys.readouterr().out


def test_both_tests_early_by_different_medians_agree_and_say_which_is_which():
    early = [season(y, "baldy", {(2, S): zone(march(y, 1), march(y, 20), march(y, 25), (march(y, 10), march(y, 11)))})
             for y in (2020, 2021, 2022)]  # fmt: skip
    r = coverreport.summarize(early, [], SETTINGS, STAMP)
    assert verdict(r, "S")["agree"] is True
    text = coverreport.to_markdown(r)
    assert "- S: early by a median of 19 days by the classification, early by a median of 9 days by the index." in text


def test_an_aspect_within_by_one_test_only_is_not_within_by_both():
    split = [season(y, "baldy", {(2, S): zone(march(y, 22), march(y, 20), march(y, 25), (march(y, 10), march(y, 11)))})
             for y in (2020, 2021, 2022)]  # fmt: skip
    r = coverreport.summarize(split, [], SETTINGS, STAMP)
    assert verdict(r, "S")["classification"] == "within about a week" and verdict(r, "S")["agree"] is False
    assert "By both tests, 0 of 8 aspects are within about a week." in coverreport.to_markdown(r)


def test_the_winter_table_counts_zone_scenes_on_every_scene_day():
    s = one_zone()
    s.observations[0] = dataclasses.replace(s.observations[0], index=None, no_index="offset")
    assert coverreport.summarize([s], [], SETTINGS, STAMP)["winters"][0]["zone_scenes"] == 242


def test_the_day_table_keeps_its_columns_apart():
    text = coverreport.to_markdown(coverreport.summarize([one_zone()], [], SETTINGS, STAMP))
    assert "| S | 177 / 177 | 89% / 89% | 11% / 11% | 0% / 0% |" in text


def test_model_still_against_scenes_bare_eight_days_before_its_end_is_a_late_bound():
    s = season(2020, "baldy", {(2, S): zone(None, april(2020, 21), april(2020, 23))})
    south = group(coverreport.summarize([s], [], SETTINGS, STAMP), "classification", "aspect", "S")
    assert (south["compared"], south["late"], south["bounds"], south["censored"]) == (1, 1, 1, 0)


def test_seven_days_late_is_within_and_not_late():
    r = coverreport.summarize([one_zone(april(2020, 1))], [], SETTINGS, STAMP)
    south = group(r, "classification", "aspect", "S")
    assert (south["within"], south["late"], south["early"]) == (1, 0, 0)


def test_a_mixed_verdict_puts_early_before_late():
    zones = [("baldy", 2020, march(2020, 1)), ("baldy", 2021, march(2021, 22)), ("baldy", 2022, april(2022, 20)),
             ("jacinto", 2020, march(2020, 21)), ("jacinto", 2021, april(2021, 20))]  # fmt: skip
    split = [season(y, a, {(2, S): zone(m, march(y, 20), march(y, 25))}) for a, y, m in zones]
    r = coverreport.summarize(split, [], SETTINGS, STAMP)
    assert verdict(r, "S")["classification"] == "mixed: 20% over a week early, 40% over a week late"


def test_cover_report_hands_build_the_data_folder_every_area_and_the_stamp(tmp_path, monkeypatch):
    seen = []
    monkeypatch.setattr(cli.coverreport, "build", lambda *a: seen.append(a) or {"fake": True})
    monkeypatch.setattr(cli.coverreport, "to_markdown", lambda r: "# cover\n")
    assert cli.main(["cover-report", "--data", str(tmp_path / "data"), "--out", str(tmp_path / "docs")]) == 0
    data, cfg, _, tables, settings, stamp = seen[0]
    assert data == str(tmp_path / "data")
    assert sorted(tables) == sorted(config.area_names(cfg))
    assert stamp == config.model_stamp()
    assert settings.within_days == 7
