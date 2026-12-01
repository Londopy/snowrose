import dataclasses
import json
from datetime import date, datetime, timedelta, timezone

import numpy as np
import pytest
from socal_snowpack.params import load_params

from socal_snow import cli, config, points
from socal_snow.cli import Tables
from socal_snow.hindcast import report
from socal_snow.hindcast.events import Event
from socal_snow.hindcast.replay import Days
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
    assert 0 < s["model"]["expected"] <= 2
    assert s["model"]["skill"] == pytest.approx((1 - s["model"]["expected"]) / 2)
    assert result["skill"]["storm"]["model"]["events"] == 1
    assert result["skill"]["wet"]["model"]["events"] == 0 and result["skill"]["wet"]["model"]["skill"] is None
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
    lost = outcome(out, "storm-day")["model"]
    assert lost["status"] == "untested" and "no full day" in lost["why"]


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


def test_only_the_any_row_is_set_against_the_baseline(result):
    # the baseline names no problem, so a row for one problem has nothing to be compared with
    assert result["skill"]["any"]["baseline"] is not None
    assert result["skill"]["storm"]["baseline"] is None and result["skill"]["ice"]["baseline"] is None


def test_each_incident_says_how_often_a_random_date_would_hit(result):
    o = outcome(result, "storm-day")
    assert 0 < o["model"]["chance"] <= 1 and 0 < o["baseline"]["chance"] <= 1
    assert "date picked at random" in report.to_markdown(result)


KEYS = ("storm", "wind", "wet", "persistent", "any")
FIRST = date(2023, 1, 1)
NORTH, SOUTH = 0, 4


class Zoned:
    def __init__(self, slugs, cells):
        self.slugs, self.cells = slugs, cells


def handmade(area, slugs, cells, n_days=20):
    """A replayed winter with nothing flagged, to set flags on by hand."""
    shape = (n_days, len(slugs), 5, 8)
    days = Days(
        dates=[FIRST + timedelta(days=d) for d in range(n_days)],
        index={k: np.zeros(shape, np.float32) for k in KEYS},
        ice=np.zeros(shape, bool),
        snowfall_mm=np.zeros(shape[:3], np.float32),
        swe_mm=np.full(shape, 100.0, np.float32),
        filled_hours=np.zeros(n_days, int),
    )
    flags = {k: np.zeros(shape, bool) for k in KEYS} | {"ice": days.ice}
    return report.Winter(2022, area, Zoned(slugs, cells), days, flags, np.zeros(shape, bool))


def raise_flag(winter, key, day, peak, band, aspect):
    winter.flags[key][day, peak, band, aspect] = True
    if key != "ice":
        winter.flags["any"][day, peak, band, aspect] = True
        winter.days.index[key][day, peak, band, aspect] = winter.days.index["any"][day, peak, band, aspect] = 0.9


@pytest.fixture
def two_areas(monkeypatch):
    """Baldy and Cucamonga, where the model and the baseline disagree and some flags sit off any terrain."""
    baldy = handmade("baldy", ["baldy", "harwood"], np.ones((2, 5, 8), np.int32))
    cells = np.ones((2, 5, 8), np.int32)
    cells[1, 4] = 0  # ontario has no terrain in the top band
    cuca = handmade("cucamonga", ["cucamonga", "ontario"], cells)
    raise_flag(cuca, "wind", 5, 0, 2, NORTH)
    raise_flag(cuca, "wet", 10, 1, 1, SOUTH)
    raise_flag(cuca, "wet", 17, 1, 4, NORTH)  # no terrain under it
    raise_flag(cuca, "ice", 12, 1, 2, SOUTH)
    raise_flag(cuca, "ice", 3, 1, 4, NORTH)  # no terrain under it
    raise_flag(baldy, "storm", 15, 0, 2, SOUTH)
    baldy.baseline[5] = True  # a storm on Baldy only, on the day of the Cucamonga avalanche
    baldy.baseline[[10, 15], 0] = True
    winters = {"baldy": baldy, "cucamonga": cuca}
    monkeypatch.setattr(report, "_replay_winter", lambda d, c, p, year, area, t: (report._coverage(year, area, 0, []), winters[area]))
    cfg = dataclasses.replace(BASE, hindcast=dataclasses.replace(BASE.hindcast, winters=[2022]))
    events = [
        event("cuca-wind", FIRST + timedelta(days=5), area="cucamonga", peak=None, problem="wind"),
        event("ontario-ice", FIRST + timedelta(days=12), area="cucamonga", peak="ontario", kind="ice"),
        event("baldy-slide", FIRST + timedelta(days=15), aspects=("S",)),
        event("ontario-ice-off-terrain", FIRST + timedelta(days=3), area="cucamonga", peak="ontario", kind="ice"),
        event("north-side", FIRST + timedelta(days=15), aspects=("N",), elev_m=(2700.0, 2800.0)),
    ]
    return report.build(None, cfg, load_params(), {"baldy": None, "cucamonga": None}, events, {})


def test_model_and_baseline_areas_and_terrain_are_kept_apart(two_areas):
    out = {o["id"]: o for o in two_areas["outcomes"]}
    assert (out["cuca-wind"]["model"]["status"], out["cuca-wind"]["baseline"]["status"]) == ("hit", "miss")
    assert (out["baldy-slide"]["model"]["status"], out["baldy-slide"]["baseline"]["status"]) == ("hit", "hit")
    assert out["baldy-slide"]["model"]["values"] == pytest.approx([0, 0, 0.9, 0, 0])
    assert out["baldy-slide"]["baseline"]["values"] == [0, 0, 1, 0, 0]
    assert out["ontario-ice"]["model"]["status"] == "hit" and out["ontario-ice"]["model"]["values"] == [0, 0, 1, 0, 0]
    assert out["ontario-ice-off-terrain"]["model"]["status"] == "miss"


def test_chance_is_worked_out_on_each_methods_own_flags_over_terrain(two_areas):
    # 20 days hold 18 three-day windows; one flagged day puts a hit in 3 of them
    out = {o["id"]: o for o in two_areas["outcomes"]}
    assert out["cuca-wind"]["model"]["chance"] == pytest.approx(6 / 18)  # days 5 and 10, not the one off terrain
    assert out["cuca-wind"]["baseline"]["chance"] == 0
    assert out["baldy-slide"]["model"]["chance"] == pytest.approx(3 / 18)
    assert out["baldy-slide"]["baseline"]["chance"] == pytest.approx(9 / 18)
    assert out["ontario-ice"]["model"]["chance"] == pytest.approx(3 / 18)
    skill = two_areas["skill"]
    assert skill["any"]["model"]["hits"] == 3 and skill["any"]["model"]["expected"] == pytest.approx(12 / 18)
    assert skill["any"]["baseline"]["hits"] == 2 and skill["any"]["baseline"]["expected"] == pytest.approx(18 / 18)
    assert skill["wind"]["model"]["expected"] == pytest.approx(3 / 18)  # the wind flag alone, not any concern
    assert skill["ice"]["model"]["hits"] == 1 and skill["ice"]["model"]["expected"] == pytest.approx(6 / 18)


def test_a_zone_hit_names_only_what_the_sources_gave(two_areas):
    text = report.to_markdown(two_areas)
    slide = text[text.index("### baldy-slide") : text.index("### ontario-ice-off-terrain")]
    assert "Model: **hit, on the stated aspect**" in slide
    north = text[text.index("### north-side") : text.index("## Misses")]
    assert "Model: **hit on the peak, but not on the stated aspect and elevation**" in north


def test_the_report_owns_up_to_the_changed_ice_rule(result):
    text = report.to_markdown(result)
    assert "from 3:00 to 9:00" in text
    assert "6:00 to 12:00" in text and "after the first results" in text


def test_the_report_says_the_model_changed_after_first_results(result):
    text = report.to_markdown(result)
    assert "The model itself was changed once after the first results" in text
    assert "close to the model's daily version" in text and "cannot see the coming night" in text
    assert "four of these winters" in text and "no incident was used" in text


def test_the_report_does_not_claim_nothing_was_changed(result):
    text = report.to_markdown(result)
    assert "Nothing was tuned" not in text
    assert "No setting was fitted to these incidents" in text


def test_json_round_trips(result):
    assert json.loads(json.dumps(result)) == result


def test_report_command_writes_both_files(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(cli.events, "load_events", lambda cfg=None: [])
    monkeypatch.setattr(cli.report, "build", lambda *a: {"fake": True})
    monkeypatch.setattr(cli.report, "to_markdown", lambda r: "# report\n")
    assert cli.main(["report", "--data", str(tmp_path), "--out", str(tmp_path / "docs")]) == 0
    assert (tmp_path / "docs" / "hindcast.md").read_text(encoding="utf-8") == "# report\n"
    assert json.loads((tmp_path / "docs" / "hindcast.json").read_text(encoding="utf-8")) == {"fake": True}
