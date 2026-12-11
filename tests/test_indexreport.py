import json
from datetime import date

import pytest
from socal_snowpack.params import load_params

from socal_snow import cli, config, dangerindex, points
from socal_snow.hindcast import indexreport
from tests.rows import row
from tests.test_report import CFG, EVENTS, HOUR, STORM, TABLES
from tests.test_run import ZONES


@pytest.fixture(scope="module")
def result(tmp_path_factory):
    data = tmp_path_factory.mktemp("hindcast")
    for year in (2021, 2022):
        start = STORM[0].replace(year=year, month=12, day=27, hour=0)
        for h in range(240):
            valid = start + h * HOUR
            points.append_row(
                data, "baldy", ZONES.slugs, row(valid, n=2, t2m_c=-6.0, z0c_m=1500.0, precip_mm=4.0 if valid in STORM else 0.0)
            )
    return indexreport.build(data, CFG, load_params(), TABLES, EVENTS, {"socal_snow": "test"})


def outcome(result, ident):
    return next(o for o in result["outcomes"] if o["id"] == ident)


def test_only_avalanche_incidents_are_scored(result):
    assert [o["id"] for o in result["outcomes"]] == ["storm-day", "quiet-day", "old-one"]


def test_the_storm_day_is_a_hit_for_the_index_and_the_baseline(result):
    o = outcome(result, "storm-day")
    assert o["index"]["status"] == "hit" and o["baseline"]["status"] == "hit"
    assert max(v for v in o["index"]["values"] if v is not None) >= CFG.index.flag_at


def test_a_quiet_day_is_a_miss_and_an_old_one_untested(result):
    assert outcome(result, "quiet-day")["index"]["status"] == "miss"
    assert outcome(result, "old-one")["index"]["status"] == "untested"


def test_skill_is_given_for_both_and_a_verdict_drawn(result):
    index, base = result["skill"]["index"], result["skill"]["baseline"]
    assert (index["events"], index["hits"], base["events"], base["hits"]) == (2, 1, 2, 1)
    assert index["skill"] == pytest.approx((1 - index["expected"]) / 2)
    assert result["verdict"] in ("ahead of", "level with", "behind")
    expected = "ahead of" if index["skill"] > base["skill"] else "level with" if index["skill"] == base["skill"] else "behind"
    assert result["verdict"] == expected


def test_each_winter_says_how_its_zone_days_were_spread_over_the_levels(result):
    stormy, dry = result["winters"]
    assert (stormy["winter"], dry["winter"]) == (2021, 2022)
    for w in (stormy, dry):
        assert len(w["share_by_level"]) == 6 and sum(w["share_by_level"]) == pytest.approx(1)
    # nothing fell in the second winter: every zone-day is a 1 and no day is flagged
    assert dry["share_by_level"][1] == 1 and dry["flagged_peak_days"] == 0
    assert stormy["flagged_peak_days"] > 0 and sum(stormy["share_by_level"][CFG.index.flag_at :]) > 0
    # ten days of hours from midnight UTC hold nine whole local days, on two peaks
    assert stormy["peak_days"] == 18


def test_the_days_after_the_storm_do_not_read_one(result):
    o = outcome(result, "storm-day")
    after = o["index"]["values"][2:4]
    assert all(v >= 2 for v in after)


def test_markdown_opens_with_the_notice_and_says_which_is_ahead(result):
    text = indexreport.to_markdown(result)
    head = text.split("\n## ")[0]
    assert config.NOTICE in head and dangerindex.LABEL in head
    assert f"the index is {result['verdict']} the storm baseline" in head
    assert "too few to rely on" in head
    assert "## Misses" in text and "quiet-day (2023-01-02)" in text.split("## Misses")[1]
    assert "| 2021-22 |" in text and "| 2022-23 |" in text
    assert "old-one (2008-01-25): before November 2016" in text
    for word in ("safe", "stable", "good to go"):
        assert word not in text.lower()


def test_a_winter_with_no_archive_is_reported_not_fatal(tmp_path):
    r = indexreport.build(tmp_path, CFG, load_params(), TABLES, EVENTS, {})
    assert all(w["problem"] == "no archive for this winter" for w in r["winters"])
    assert r["skill"]["index"]["events"] == 0 and r["verdict"] is None
    assert "no incident could be tested" in indexreport.to_markdown(r)


def test_json_round_trips(result):
    assert json.loads(json.dumps(result)) == result


def test_index_report_command_writes_both_files(tmp_path, monkeypatch):
    monkeypatch.setattr(cli.events, "load_events", lambda cfg=None: [])
    monkeypatch.setattr(cli.indexreport, "build", lambda *a: {"fake": True})
    monkeypatch.setattr(cli.indexreport, "to_markdown", lambda r: "# index\n")
    assert cli.main(["index-report", "--data", str(tmp_path), "--out", str(tmp_path / "docs")]) == 0
    assert (tmp_path / "docs" / "index.md").read_text(encoding="utf-8") == "# index\n"
    assert json.loads((tmp_path / "docs" / "index.json").read_text(encoding="utf-8")) == {"fake": True}


def test_the_storm_date_is_what_the_fixture_says():
    assert STORM[0].date() == date(2021, 12, 30)
