import csv
from datetime import date

from socal_snow import cli
from socal_snow.avy import join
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
        label("2020-01-05", "near", level=0),            # the center gave no rating
        label("2020-01-05", "above"),                    # no such band in the weather
        label("2020-01-06", "below"),                    # the weather day is short
        label("2020-02-01", "below"),                    # no weather that day
        label("2020-01-05", "below", center="UAC"),      # not a center we train on
        label("2020-01-05", "below", center="MSAC"),     # a zone with no table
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
