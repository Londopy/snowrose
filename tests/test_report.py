import dataclasses
import json
from datetime import date, datetime, timedelta, timezone

import pytest
from socal_snowpack.params import load_params

from socal_snow import cli, config, points
from socal_snow.cli import Tables
from socal_snow.hindcast import report
from socal_snow.hindcast.events import Event
from tests.rows import row
from tests.test_run import GROUND, ZONES

HOUR = timedelta(hours=1)
BASE = config.load_config()
# two ten-day "winters", so the test replays 480 hours instead of 8,700
CFG = dataclasses.replace(BASE, hindcast=dataclasses.replace(BASE.hindcast, winters=[2021, 2022], winter_start="12-27", winter_end="01-06"))
TABLES = {"baldy": Tables(ZONES, None, GROUND, None)}
STORM = [datetime(2021, 12, 30, 20, tzinfo=timezone.utc) + h * HOUR for h in range(12)]  # midday 30 December, local


def event(ident, day, **kw):
    base = dict(
        id=ident,
        kind="avalanche",
        date=day,
        date_slack_days=0,
        area="baldy",
        peak="baldy",
        aspects=(),
        elev_m=None,
        problem=None,
        tested=True,
        why_not=None,
        summary=f"Summary of {ident}.",
        sources=("https://example.test/" + ident,),
    )
    return Event(**{**base, **kw})


EVENTS = [
    event("storm-day", date(2021, 12, 30), problem="storm"),
    event("quiet-day", date(2023, 1, 2)),
    event("old-one", date(2008, 1, 25), area="wrightwood", peak=None, tested=False, why_not="before November 2016"),
    event("icy-fall", date(2023, 1, 3), kind="ice"),
]


@pytest.fixture(scope="module")
def result(tmp_path_factory):
    data = tmp_path_factory.mktemp("hindcast")
    for year in (2021, 2022):
        start = datetime(year, 12, 27, tzinfo=timezone.utc)
        for h in range(240):
            valid = start + h * HOUR
            stormy = valid in STORM
            points.append_row(
                data, "baldy", ZONES.slugs, row(valid, n=2, t2m_c=-6.0, z0c_m=1500.0, precip_mm=4.0 if stormy else 0.0)
            )
    return report.build(data, CFG, load_params(), TABLES, EVENTS, {"socal_snow": "test"})


def outcome(result, ident):
    return next(o for o in result["outcomes"] if o["id"] == ident)


def test_the_storm_day_is_a_hit_for_model_and_baseline(result):
    o = outcome(result, "storm-day")
    assert o["model"]["status"] == "hit" and o["baseline"]["status"] == "hit" and o["level"] == "peak"
    assert len(o["model"]["values"]) == 5 and max(v for v in o["model"]["values"] if v is not None) >= 0.45
    assert o["sources"] == ["https://example.test/storm-day"]


def test_the_quiet_day_is_a_miss(result):
    assert outcome(result, "quiet-day")["model"]["status"] == "miss"


def test_the_old_event_is_untested_with_its_reason(result):
    o = outcome(result, "old-one")
    assert o["model"]["status"] == "untested" and o["model"]["why"] == "before November 2016"


def test_an_ice_event_is_scored_on_the_ice_flag_and_has_no_baseline(result):
    o = outcome(result, "icy-fall")
    assert o["model"]["status"] in ("hit", "miss") and o["baseline"] is None


def test_skill_is_given_for_model_and_baseline(result):
    s = result["skill"]["any"]
    assert s["model"]["events"] == 2 and s["model"]["hits"] == 1 and s["baseline"]["hits"] == 1
    assert s["model"]["pod"] == 0.5 and 0 <= s["model"]["pofd"] < 0.5
    assert result["skill"]["storm"]["model"]["events"] == 1
    assert result["skill"]["wet"]["model"]["events"] == 0 and result["skill"]["wet"]["model"]["pod"] is None
    assert result["skill"]["ice"]["model"]["events"] == 1


def test_coverage_counts_hours_per_winter(result):
    w = result["winters"]
    assert [x["winter"] for x in w] == [2021, 2022] and all(x["area"] == "baldy" for x in w)
    assert w[0]["hours"] == 240 and w[0]["expected_hours"] == 240 and w[0]["filled_hours"] == 0
    assert w[0]["snowfall_mm_by_band"][4] == pytest.approx(48.0, abs=0.1) and w[1]["snowfall_mm_by_band"][4] == 0
    assert w[0]["flagged_peak_days"]["any"] > w[1]["flagged_peak_days"]["any"] == 0
    assert w[0]["baseline_peak_days"] >= 3 * 2


def test_a_winter_with_no_archive_is_reported_not_fatal(tmp_path):
    out = report.build(tmp_path, CFG, load_params(), TABLES, EVENTS, {"socal_snow": "test"})
    assert all(w["hours"] == 0 and "no archive" in w["problem"] for w in out["winters"])
    assert outcome(out, "storm-day")["model"]["status"] == "untested"


def test_markdown_says_everything_plainly(result):
    text = report.to_markdown(result)
    assert config.NOTICE in text
    for ident in ("storm-day", "quiet-day", "old-one", "icy-fall"):
        assert ident in text
    misses = text[text.index("## Misses") : text.index("## Quiet winters")]
    assert "quiet-day" in misses and "storm-day" not in misses
    untested = text[text.index("## Not tested") :]
    assert "old-one" in untested and "before November 2016" in untested and "So Cal Snow Avalanche Center" in untested
    assert "no events of this type" in text
    verdicts = text[text.index("## Skill against the baseline"):text.index("## Coverage")]
    assert "on only 2 incidents" in verdicts and "on only 1 incident," in verdicts
    assert "https://example.test/storm-day" in text
    assert "nan" not in text.lower().replace("unannounced", "") and "None" not in text
    assert "2 avalanche incidents" in text and "1 ice fall" in text


def test_json_round_trips(result):
    assert json.loads(json.dumps(result)) == result


def test_report_command_writes_both_files(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(cli.events, "load_events", lambda cfg=None: [])
    monkeypatch.setattr(cli.report, "build", lambda *a: {"fake": True})
    monkeypatch.setattr(cli.report, "to_markdown", lambda r: "# report\n")
    assert cli.main(["report", "--data", str(tmp_path), "--out", str(tmp_path / "docs")]) == 0
    assert (tmp_path / "docs" / "hindcast.md").read_text(encoding="utf-8") == "# report\n"
    assert json.loads((tmp_path / "docs" / "hindcast.json").read_text(encoding="utf-8")) == {"fake": True}
