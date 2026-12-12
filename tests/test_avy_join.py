import csv
from datetime import date

import pytest

from socal_snow import cli
from socal_snow.avy import join, trainzones
from socal_snow.avy.labels import Label

HEAD = "date,band,height_m,hours,filled_h,snow_mm"


def table(*lines):
    return "\n".join([HEAD, *lines]) + "\n"


def label(day, band, level=3, center="SAC", problems=("wind_slab",)):
    return Label(center, "central-sierra-nevada", date.fromisoformat(day), band, level, problems)


TABLES = {"sac-central": table(
    "2020-01-05,below,2564,24,0,4.00",
    "2020-01-05,near,2964,24,0,6.00",
    "2020-01-06,below,2564,15,0,0.00",
    "2020-01-07,below,2564,24,0,1.00",
)}
CENTERS = {"SAC": "sac-central", "MSAC": "shasta"}


def test_a_rating_meets_its_zones_weather_for_that_day_and_band():
    rows, counts = join.join([label("2020-01-05", "near", 4, problems=("storm_slab", "wind_slab"))], TABLES, CENTERS)
    assert rows == [{"zone": "sac-central", "date": "2020-01-05", "band": "near", "height_m": "2964", "hours": "24",
                     "filled_h": "0", "snow_mm": "6.00", "level": "4", "problems": "storm_slab;wind_slab"}]
    assert counts["joined"] == 1


def test_everything_that_does_not_join_is_counted_by_reason():
    labels = [
        label("2020-01-05", "below"),
        label("2020-01-05", "near", level=0),  # the center gave no rating
        label("2020-01-05", "above"),  # no such band in the weather
        label("2020-01-06", "below"),  # the weather day is short
        label("2020-02-01", "below"),  # no weather that day
        label("2020-01-05", "below", center="UAC"),  # not a center we train on
        label("2020-01-05", "below", center="MSAC"),  # a zone with no table
    ]
    rows, counts = join.join(labels, TABLES, CENTERS)
    assert [(r["date"], r["band"]) for r in rows] == [("2020-01-05", "below")]
    assert counts == {"joined": 1, "no_rating": 1, "no_weather": 3, "short_day": 1, "other_center": 1, "unrated_weather": 1}


def test_full_weather_days_nobody_rated_are_counted():
    _, counts = join.join([], TABLES, CENTERS)
    # the short day is not usable, so it is not counted as waiting for a rating
    assert counts["unrated_weather"] == 3 and counts["joined"] == 0


def test_avy_join_writes_the_table_and_says_what_is_missing(tmp_path, capsys):
    (tmp_path / "labels.csv").write_text(
        "center,zone,date,band,level,problems\n"
        "SAC,central-sierra-nevada,2020-01-05,below,2,wind_slab\n"
        "SAC,central-sierra-nevada,2020-02-01,below,2,\n", encoding="utf-8")
    days = tmp_path / "days"
    days.mkdir()
    (days / "sac-central.csv").write_text(TABLES["sac-central"], encoding="utf-8")
    out = tmp_path / "private" / "joined.csv"
    assert cli.main(["avy-join", "--labels", str(tmp_path / "labels.csv"), "--days", str(days), "--out", str(out)]) == 0
    with open(out, encoding="utf-8", newline="") as f:
        got = list(csv.DictReader(f))
    assert [(r["zone"], r["date"], r["level"], r["snow_mm"]) for r in got] == [("sac-central", "2020-01-05", "2", "4.00")]
    said = capsys.readouterr().out
    assert "1 joined" in said and "1 with no weather" in said and "2 full weather lines with no rating" in said


LABEL_HEAD = "center,zone,date,band,level,problems\n"


def rated(center, day, band, level=3, zone="z"):
    return Label(center, zone, date.fromisoformat(day), band, level, ())


def line(day, band, hours=24):
    return f"{day},{band},2564,{hours},0,1.00"


def labels_file(path, rows):
    path.write_text(LABEL_HEAD + "".join(f"{c},z,{d},{b},{lv},\n" for c, d, b, lv in rows), encoding="utf-8")
    return path


def test_a_zones_weather_is_not_covered_by_another_zones_rating():
    tables = {"sac-central": table(line("2020-01-05", "below")), "esac": table(line("2020-01-05", "below"))}
    rows, counts = join.join([rated("SAC", "2020-01-05", "below")], tables, {"SAC": "sac-central", "ESAC": "esac"})
    assert [r["zone"] for r in rows] == ["sac-central"]
    assert counts["joined"] == 1 and counts["unrated_weather"] == 1


def test_no_rating_beats_missing_weather_and_short_days_but_not_other_centers():
    tables = {"sac-central": table(line("2020-01-06", "below", 15))}
    labels = [
        rated("SAC", "2020-01-05", "below", level=0),  # no weather that day
        rated("SAC", "2020-01-06", "below", level=0),  # short weather day
        rated("UAC", "2020-01-05", "below", level=0),  # not our center
    ]
    _, counts = join.join(labels, tables, {"SAC": "sac-central"})
    assert (counts["no_rating"], counts["other_center"], counts["no_weather"], counts["short_day"]) == (2, 1, 0, 0)


def test_a_day_of_23_hours_is_short_and_one_of_24_is_whole():
    tables = {"sac-central": table(line("2020-01-05", "below", 23), line("2020-01-06", "below", 24),
                                   line("2020-01-07", "below", 23), line("2020-01-08", "below", 24))}
    labels = [rated("SAC", "2020-01-05", "below"), rated("SAC", "2020-01-06", "below")]
    rows, counts = join.join(labels, tables, {"SAC": "sac-central"})
    assert [r["date"] for r in rows] == ["2020-01-06"]
    assert counts["short_day"] == 1 and counts["unrated_weather"] == 1


def test_the_summary_line_puts_each_count_in_its_own_slot(tmp_path, capsys):
    days = tmp_path / "days"
    days.mkdir()
    (days / "sac-central.csv").write_text(table(
        line("2020-01-01", "below"),
        *[line("2020-01-02", b, 15) for b in ("below", "near", "above")],
        *[line(d, b) for d in ("2020-01-20", "2020-01-21") for b in ("below", "near", "above")],
    ), encoding="utf-8")
    rows = [("SAC", "2020-01-01", "below", 2)]
    rows += [("SAC", "2020-01-02", b, 3) for b in ("below", "near", "above")]
    rows += [("SAC", f"2020-01-{d}", "below", 0) for d in (10, 11, 12, 13)]
    rows += [("SAC", f"2020-01-{d}", "below", 3) for d in (30, 31)]
    rows += [("UAC", f"2020-01-0{d}", "near", 3) for d in (1, 2, 3, 4, 5)]
    out = tmp_path / "out" / "joined.csv"
    assert cli.main(["avy-join", "--labels", str(labels_file(tmp_path / "l.csv", rows)), "--days", str(days),
                     "--out", str(out)]) == 0
    assert capsys.readouterr().out.strip() == (
        "1 joined, 2 with no weather, 3 on a short weather day, 4 with no rating given, "
        "5 from other centers, 6 full weather lines with no rating")
    assert b"\r" not in out.read_bytes()


def test_a_days_folder_with_no_tables_is_an_error_and_writes_nothing(tmp_path, capsys):
    days = tmp_path / "days"
    days.mkdir()
    out = tmp_path / "joined.csv"
    rc = cli.main(["avy-join", "--labels", str(labels_file(tmp_path / "l.csv", [("SAC", "2020-01-05", "below", 3)])),
                   "--days", str(days), "--out", str(out)])
    assert rc == 1 and not out.exists()
    assert str(days) in capsys.readouterr().err


def test_two_ratings_for_one_weather_line_are_refused():
    tables = {"sac-central": table(line("2020-01-05", "below"))}
    labels = [rated("SAC", "2020-01-05", "below", 2, zone="a"), rated("SAC", "2020-01-05", "below", 4, zone="b")]
    with pytest.raises(ValueError, match="2020-01-05"):
        join.join(labels, tables, {"SAC": "sac-central"})


def test_two_zones_on_one_center_are_refused(tmp_path, monkeypatch, capsys):
    zs = trainzones.load_zones()
    first = next(iter(zs.values()))
    twin = trainzones.Zone("twin", first.center, "Twin", first.points)
    monkeypatch.setattr(trainzones, "load_zones", lambda: {first.slug: first, "twin": twin})
    days = tmp_path / "days"
    days.mkdir()
    (days / f"{first.slug}.csv").write_text(table(line("2020-01-05", "below")), encoding="utf-8")
    out = tmp_path / "joined.csv"
    rc = cli.main(["avy-join", "--labels", str(labels_file(tmp_path / "l.csv", [(first.center, "2020-01-05", "below", 3)])),
                   "--days", str(days), "--out", str(out)])
    assert rc == 1 and not out.exists()
    assert "twin" in capsys.readouterr().err


def test_nothing_joined_is_an_error_and_the_old_file_stays(tmp_path, capsys):
    days = tmp_path / "days"
    days.mkdir()
    (days / "sac-central.csv").write_text(table(line("2020-01-05", "below")), encoding="utf-8")
    out = tmp_path / "joined.csv"
    out.write_text("earlier good run\n", encoding="utf-8")
    rc = cli.main(["avy-join", "--labels", str(labels_file(tmp_path / "l.csv", [("UAC", "2020-01-05", "below", 3)])),
                   "--days", str(days), "--out", str(out)])
    assert rc == 1
    assert out.read_text(encoding="utf-8") == "earlier good run\n"
    assert "0 joined" in capsys.readouterr().out


def test_out_can_be_a_bare_file_name(tmp_path, monkeypatch):
    days = tmp_path / "days"
    days.mkdir()
    (days / "sac-central.csv").write_text(table(line("2020-01-05", "below")), encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    assert cli.main(["avy-join", "--labels", str(labels_file(tmp_path / "l.csv", [("SAC", "2020-01-05", "below", 3)])),
                     "--days", str(days), "--out", "joined.csv"]) == 0
    with open(tmp_path / "joined.csv", encoding="utf-8", newline="") as f:
        assert [r["level"] for r in csv.DictReader(f)] == ["3"]
