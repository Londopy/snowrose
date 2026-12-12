import json
from datetime import datetime, timedelta, timezone

import pytest

from socal_snow import config, fieldobs

CFG = config.load_config()
LEVELS = {"watch": 20, "elevated": 45, "strong": 75}
HEAD = {
    "aspects": ["N", "NE", "E", "SE", "S", "SW", "W", "NW"],
    "band_edges_m": [2000.0, 2300.0, 2600.0, 2900.0, 3200.0, 3510.0],
    "index_scale": 100,
    "surface_names": ["none", "powder", "wind-affected", "firm", "ice", "soft", "wet"],
}
ZONES = 40
# Baldy Bowl: about 700 m from Mt. Baldy's summit and 1.1 km from Mt. Harwood's
BOWL = {"slug": "baldy-bowl", "name": "Baldy Bowl", "lat": 34.2830, "lon": -117.6440}


def zone(band, aspect):
    return band * 8 + aspect


def hour(valid, surface=None, snow_bands=(), flat=(), **problems):
    """One published hour for the Baldy area: surface is {zone: class}, snow_bands the bands with firm snow on
    every aspect, flat the zones with no steep ground, problems {zone: value} for storm, wind, wet or persistent.
    No snow falls in these hours, so snow_mm is 0 whatever lies on the ground."""
    values = {k: [0] * ZONES for k in ("storm", "wind", "wet", "persistent")}
    for name, at in problems.items():
        for z, v in at.items():
            values[name][z] = v
    classes = [3 if z // 8 in snow_bands else 0 for z in range(ZONES)]
    for z, c in (surface or {}).items():
        classes[z] = c
    peak = {
        "has_terrain": [0 if z in flat else 1 for z in range(ZONES)],
        "surface": classes,
        "swe_mm": [300.0 if c else 0.0 for c in classes],
        "snow_mm": [0.0] * ZONES,
        **values,
    }
    return {**HEAD, "area": "baldy", "valid": valid.strftime("%Y-%m-%dT%H:00Z"), "peaks": {"baldy": peak, "harwood": peak}}


def report(**answers):
    """A conditions report as Community exports it: Baldy Bowl on 14 December, in the morning."""
    base = {
        "id": "a1b2c3d4e5f60718", "seen_on": "2026-12-14", "time_of_day": "morning", "area": "mt_baldy",
        "route": dict(BOWL), "no_snow": False, "snow_line_ft": None, "surface": [], "aspects": [],
        "surface_ft": None, "instability": [], "wind": "", "blowing_snow": "", "traction": [],
    }  # fmt: skip
    return {**base, **answers}


def reader(*records):
    """Stands in for the data branch: the records whose hour falls in the span asked for."""

    def read(area, first, last):
        at = lambda r: datetime.strptime(r["valid"], "%Y-%m-%dT%H:00Z").replace(tzinfo=timezone.utc)  # noqa: E731
        return [r for r in records if r["area"] == area and first <= at(r) <= last]

    return read


# 9 am local on 14 December is 17:00Z
NINE = datetime(2026, 12, 14, 17, tzinfo=timezone.utc)


def pair(answers, *records):
    return fieldobs.pair(report(**answers), reader(*records), LEVELS, CFG)


def test_a_report_lands_on_the_nearest_peak_within_reach():
    row = pair({}, hour(NINE))
    assert (row["area"], row["peak"]) == ("baldy", "baldy")
    assert "unpaired" not in row


def test_a_route_with_no_point_is_not_paired_and_says_why():
    row = pair({"route": {**BOWL, "lat": None, "lon": None}}, hour(NINE))
    assert row["unpaired"] == "route has no point"


def test_a_route_far_from_every_peak_is_not_paired():
    row = pair({"route": {**BOWL, "lat": 34.05, "lon": -118.25}}, hour(NINE))
    assert row["unpaired"] == "no peak within 2 km"


def test_a_day_the_model_has_no_hours_for_is_not_paired():
    assert pair({})["unpaired"] == "no model hours yet"


def test_the_morning_is_read_from_the_mornings_hours_only():
    # ice at 9 am, powder at 3 pm: a morning report is set beside the ice
    z = zone(3, 4)
    row = pair(
        {"surface": ["ice"], "aspects": ["s"], "surface_ft": 9800},
        hour(NINE, surface={z: 4}), hour(NINE + timedelta(hours=6), surface={z: 1}),
    )  # fmt: skip
    assert row["surface"] == {"said": ["ice"], "model": ["ice"], "agrees": True}


def test_the_zone_is_the_band_of_the_elevation_and_the_sector_of_each_aspect():
    # 9,800 ft is 2,987 m: the fourth band. South and south-east are sectors 4 and 3.
    row = pair({"surface": ["powder"], "aspects": ["s", "se"], "surface_ft": 9800}, hour(NINE))
    assert row["zones"] == [zone(3, 3), zone(3, 4)]


@pytest.mark.parametrize("said,model,agrees", [
    ("powder", 1, True), ("powder", 3, False),
    ("wind", 2, True),
    ("crust", 3, True), ("crust", 4, True), ("ice", 3, True), ("crust", 5, False),
    ("corn", 5, True), ("slush", 6, True), ("corn", 3, False),
    ("rotten", 6, True), ("rotten", 5, False),
])  # fmt: skip
def test_surface_words_are_matched_to_the_models_classes(said, model, agrees):
    z = zone(3, 4)
    row = pair({"surface": [said], "aspects": ["s"], "surface_ft": 9800}, hour(NINE, surface={z: model}))
    assert row["surface"]["agrees"] is agrees


def test_any_hour_of_the_time_of_day_can_agree():
    z = zone(3, 4)
    row = pair(
        {"surface": ["corn"], "aspects": ["s"], "surface_ft": 9800},
        hour(NINE, surface={z: 3}), hour(NINE + timedelta(hours=1), surface={z: 5}),
    )  # fmt: skip
    assert row["surface"] == {"said": ["corn"], "model": ["firm", "soft"], "agrees": True}


def test_mixed_alone_is_not_scored():
    row = pair({"surface": ["mixed"], "aspects": ["s"], "surface_ft": 9800}, hour(NINE))
    assert row["surface"] is None


def test_a_surface_with_no_aspect_or_elevation_is_not_scored():
    assert pair({"surface": ["ice"], "surface_ft": 9800}, hour(NINE))["surface"] is None
    assert pair({"surface": ["ice"], "aspects": ["s"]}, hour(NINE))["surface"] is None


def test_an_elevation_outside_the_models_bands_is_not_scored():
    row = pair({"surface": ["ice"], "aspects": ["s"], "surface_ft": 5000}, hour(NINE))
    assert row["surface"] is None and row["zones"] == []


def test_a_word_the_model_does_not_know_is_kept_as_not_scored():
    row = pair({"surface": ["sastrugi"], "aspects": ["s"], "surface_ft": 9800}, hour(NINE))
    assert row["surface"] is None
    assert row["unknown"] == ["sastrugi"]


def test_the_snow_line_is_set_beside_the_models_lowest_band_with_snow():
    # snow from the third band up: its lower edge is 2,600 m, 8,530 ft
    row = pair({"snow_line_ft": 8000, "aspects": ["s"]}, hour(NINE, snow_bands=(2, 3, 4)))
    assert row["snow_line"] == {"said_ft": 8000, "model_ft": 8530, "model_minus_said_ft": 530}


def test_snow_in_the_lowest_band_means_the_models_line_is_at_or_below_it():
    row = pair({"snow_line_ft": 5500}, hour(NINE, snow_bands=(0, 1, 2, 3, 4)))
    assert row["snow_line"] == {"said_ft": 5500, "model_ft": 6562, "model_at_or_below": True}


def test_snow_lying_from_an_earlier_storm_counts_though_none_falls_now():
    record = hour(NINE, snow_bands=(3, 4))
    assert not any(record["peaks"]["baldy"]["snow_mm"])
    assert pair({"snow_line_ft": 9000, "aspects": ["s"]}, record)["snow_line"]["model_ft"] == 9514


def test_snow_falling_on_bare_ground_is_not_snow_on_the_ground():
    record = hour(NINE)
    record["peaks"]["baldy"]["snow_mm"] = [0.4] * ZONES
    assert pair({"snow_line_ft": 9000, "aspects": ["s"]}, record)["snow_line"] == {"said_ft": 9000, "model_has_snow": False}


def test_the_models_line_skips_bands_with_no_steep_ground_on_the_reported_aspects():
    # south has no steep ground in the two lowest bands, so the lowest band the model judges there is the third
    record = hour(NINE, snow_bands=(2, 3, 4), flat=(zone(0, 4), zone(1, 4)))
    assert pair({"snow_line_ft": 8000, "aspects": ["s"]}, record)["snow_line"] == {"said_ft": 8000, "model_ft": 8530, "model_at_or_below": True}


def test_no_snow_reported_is_set_beside_the_model_at_and_below_where_they_were():
    high = hour(NINE, snow_bands=(4,))
    assert pair({"no_snow": True, "surface_ft": 8000}, hour(NINE))["snow_line"] == {"said_no_snow": True, "model_has_snow": False}
    # snow only above where the party was does not contradict them
    assert pair({"no_snow": True, "surface_ft": 8000}, high)["snow_line"] == {"said_no_snow": True, "model_has_snow": False}
    assert pair({"no_snow": True, "surface_ft": 10600}, high)["snow_line"] == {"said_no_snow": True, "model_has_snow": True}


def test_no_snow_with_no_elevation_cannot_be_placed():
    assert pair({"no_snow": True}, hour(NINE, snow_bands=(4,)))["snow_line"] == {"said_no_snow": True, "model_has_snow": None}


def test_no_snow_line_given_is_not_scored():
    assert pair({}, hour(NINE))["snow_line"] is None


@pytest.mark.parametrize("value,word", [(0, "none noted"), (19, "none noted"), (20, "watch"), (45, "elevated"), (75, "strong signal")])
def test_signs_are_set_beside_the_highest_level_in_the_named_zones(value, word):
    z = zone(3, 4)
    row = pair({"instability": ["cracks"], "aspects": ["s"], "surface_ft": 9800}, hour(NINE, wind={z: value}, storm={zone(0, 0): 90}))
    assert row["signs"] == {"seen": ["cracks"], "model": word}


def test_none_seen_is_kept_as_nothing_seen():
    row = pair({"instability": ["none_seen"], "aspects": ["s"], "surface_ft": 9800}, hour(NINE))
    assert row["signs"] == {"seen": [], "model": "none noted"}


def test_signs_with_no_zone_named_take_the_whole_peak():
    row = pair({"instability": ["avalanches"]}, hour(NINE, storm={zone(0, 0): 90}))
    assert row["signs"] == {"seen": ["avalanches"], "model": "strong signal"}


def test_no_answer_about_signs_is_not_scored():
    assert pair({}, hour(NINE))["signs"] is None


def test_a_row_carries_no_id_only_the_place_and_the_comparisons():
    row = pair({"surface": ["ice"], "aspects": ["s"], "surface_ft": 9800}, hour(NINE))
    assert set(row) == {"area", "peak", "zones", "surface", "snow_line", "signs", "unknown"}


def export(*reports):
    return {"schema": 1, "notice": "n", "reports": list(reports)}


def sync(made, *records):
    return fieldobs.sync(made, reader(*records), LEVELS, CFG)


def test_a_report_gone_from_the_export_leaves_the_rows():
    assert len(sync(export(report()), hour(NINE))) == 1
    assert sync(export(), hour(NINE)) == []


def test_every_report_is_read_again_each_run_so_later_hours_count():
    said = export(report(surface=["ice"], aspects=["s"], surface_ft=9800))
    early = sync(said, hour(NINE - timedelta(hours=1), surface={zone(3, 4): 3}))
    assert early[0]["surface"]["model"] == ["firm"]
    later = sync(said, hour(NINE - timedelta(hours=1), surface={zone(3, 4): 3}), hour(NINE, surface={zone(3, 4): 5}))
    assert later[0]["surface"]["model"] == ["firm", "soft"]


def test_a_report_waiting_for_model_hours_says_so():
    assert sync(export(report()))[0] == {"unpaired": "no model hours yet"}


def test_an_export_of_another_shape_is_refused():
    with pytest.raises(ValueError, match="schema"):
        fieldobs.sync({"schema": 2, "reports": []}, reader(), LEVELS, CFG)


@pytest.mark.parametrize("odd", [
    "not a report", {"id": "x"}, {**report(), "seen_on": "the 14th"}, {**report(), "surface_ft": "high"},
    {**report(), "route": {"lat": "north", "lon": 1}}, {**report(surface_ft=9800), "aspects": None},
])  # fmt: skip
def test_one_odd_report_is_set_aside_and_the_rest_are_counted(odd):
    rows = sync(export(odd, report(surface=["ice"], aspects=["s"], surface_ft=9800)), hour(NINE, surface={zone(3, 4): 4}))
    assert rows[0] == {"unpaired": "report could not be read"}
    assert rows[1]["surface"]["agrees"] is True


def _rows():
    z = zone(3, 4)
    return sync(
        export(
            report(id="1" * 16, surface=["ice"], aspects=["s"], surface_ft=9800, instability=["cracks"]),
            report(id="2" * 16, surface=["powder"], aspects=["s"], surface_ft=9800, instability=["none_seen"]),
            report(id="3" * 16, snow_line_ft=8000),
            report(id="4" * 16, route={**BOWL, "lat": None, "lon": None}),
            report(id="5" * 16, snow_line_ft=7100),
            report(id="6" * 16, snow_line_ft=9200),
        ),
        hour(NINE, surface={z: 4}, snow_bands=(2, 3, 4), wind={z: 50}),
    )  # fmt: skip


def test_the_summary_counts_and_names_no_report():
    made = fieldobs.summary(_rows(), datetime(2026, 12, 15, tzinfo=timezone.utc))
    assert made["reports"] == 6 and made["paired"] == 5
    assert made["unpaired"] == {"route has no point": 1}
    assert made["surface"] == {"scored": 2, "agree": 1, "by_word": {"ice": {"scored": 1, "agree": 1}, "powder": {"scored": 1, "agree": 0}}}
    # 8,530 ft in the model against 8,000, 7,100 and 9,200 reported: 530 and 1,430 above, 670 below
    assert made["snow_line"]["scored"] == 3
    assert made["snow_line"]["by_1000_ft"] == {"-1000": 1, "0": 1, "1000": 1}
    assert made["signs"] == {"seen": {"elevated": 1}, "none_seen": {"elevated": 1}}
    assert made["by_peak"] == {"baldy": 5}
    text = json.dumps(made)
    for trace in ("1111", "2026-12-14", "morning", "8000", "7100", "9200", "530", "1430", "-670"):
        assert trace not in text
    assert made["notice"]


def test_snow_lines_that_give_no_number_are_still_counted():
    rows = sync(
        export(report(id="1" * 16, snow_line_ft=8000), report(id="2" * 16, no_snow=True), report(id="3" * 16, no_snow=True, surface_ft=8000)),
        hour(NINE),
    )  # fmt: skip
    low = sync(export(report(snow_line_ft=5500)), hour(NINE, snow_bands=(0, 1, 2, 3, 4)))
    line = fieldobs.summary(rows + low, datetime(2026, 12, 15, tzinfo=timezone.utc))["snow_line"]
    assert line["scored"] == 0 and line["by_1000_ft"] == {}
    assert line["model_no_snow"] == 1
    assert line["model_at_or_below"] == 1
    assert line["no_snow"] == {"scored": 1, "model_agrees": 1, "no_elevation": 1}


def _made():
    return fieldobs.summary(_rows(), datetime(2026, 12, 15, tzinfo=timezone.utc))


def test_the_report_counts_one_report_in_the_singular():
    rows = sync(export(report(no_snow=True, surface_ft=8000)), hour(NINE))
    text = fieldobs.to_markdown(fieldobs.summary(rows, datetime(2026, 12, 15, tzinfo=timezone.utc)))
    assert "1 report so far" in text and "1 reports" not in text
    assert "No snow was reported once" in text


def test_the_report_leads_with_how_few_reports_there_are():
    text = fieldobs.to_markdown(_made())
    assert text.startswith("# Field reports beside the model\n")
    assert "**Experimental model run. Not validated against field observations. Not an avalanche forecast.**" in text
    assert "6 reports so far, 5 of them paired with a peak. That is far too few to say how well the model does." in text
    assert "| ice | 1 | 1 |" in text and "| powder | 1 | 0 |" in text
    assert "| route has no point | 1 |" in text
    assert "| elevated | 1 | 1 |" in text
    assert "| 0 to 999 above | 1 |" in text and "| 1 to 1,000 below | 1 |" in text and "| 1,000 to 1,999 above | 1 |" in text
    assert "530" not in text
    assert text.isascii()
    lowered = text.lower()
    assert "safe" not in lowered and "stable" not in lowered


def test_the_report_with_no_reports_says_so():
    text = fieldobs.to_markdown(fieldobs.summary([], datetime(2026, 12, 15, tzinfo=timezone.utc)))
    assert "No reports yet." in text
    assert "|" not in text.split("## How a report is paired")[0]


def test_fifty_reports_is_where_the_caution_changes():
    made = _made()
    made["reports"], made["paired"] = 60, 55
    assert "far too few" not in fieldobs.to_markdown(made)
