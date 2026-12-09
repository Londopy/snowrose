from datetime import date

import pytest
from socal_snowpack.params import load_params

from socal_snow import config, days
from socal_snow.times import parse_time

CFG = config.load_config()
PARAMS = load_params()
DAY = date(2026, 12, 8)


def hour(valid, surface=4, storm=0, swe_mm=10.0, precip_mm=0.0, snow_by_band=(0.0,) * 5, snow_level_m=2500,
         wind_ms=5.0, wind_from_deg=270, t_c=(1.0, 0.0, -1.0, -2.0, -3.0), cloud_pct=0):  # fmt: skip
    """One published hour for the single peak "baldy", every zone alike."""
    weather = {"t_c": list(t_c), "precip_mm": precip_mm, "snow_level_m": snow_level_m, "wind_ms": wind_ms,
               "wind_from_deg": wind_from_deg, "cloud_pct": cloud_pct, "sw_wm2": 0}  # fmt: skip
    peak = {"weather": weather, "has_terrain": [1] * 39 + [0], "storm": [storm] * 40, "wind": [0] * 40,
            "wet": [0] * 40, "persistent": [0] * 40, "surface": [surface] * 40, "swe_mm": [swe_mm] * 40,
            "snow_mm": [s for s in snow_by_band for _ in range(8)]}  # fmt: skip
    return {"valid": valid, "model": {"ingest": "abc"}, "peaks": {"baldy": peak}}


def summary(records, issued, day=DAY):
    return days.summarize(day, records, parse_time(issued), CFG, PARAMS)


def test_an_hour_belongs_to_the_local_day_it_ends_in():
    assert days.local_day(parse_time("2026-12-08T09:00Z"), CFG) == date(2026, 12, 8)
    assert days.local_day(parse_time("2026-12-08T08:00Z"), CFG) == date(2026, 12, 7)
    assert days.first_valid(date(2026, 12, 8), CFG) == parse_time("2026-12-08T09:00Z")


def test_missing_hours_are_dashes_not_guesses():
    d = summary([hour("2026-12-08T09:00Z", surface=4), hour("2026-12-08T11:00Z", surface=5)], "2026-12-08T11:00Z")
    assert d["peaks"]["baldy"]["surface"][0] == "4-5" + "-" * 21
    assert (d["analysed"], d["forecast"], d["complete"]) == (2, 0, False)
    assert (d["day"], d["first_valid"]) == ("2026-12-08", "2026-12-08T09:00Z")


def test_records_may_come_in_any_order():
    d = summary([hour("2026-12-08T11:00Z", surface=5), hour("2026-12-08T09:00Z", surface=4)], "2026-12-08T11:00Z")
    assert d["peaks"]["baldy"]["surface"][0][:3] == "4-5"


def test_hours_after_the_issue_time_count_as_forecast():
    d = summary([hour(f"2026-12-08T{h:02d}:00Z") for h in (9, 10, 11, 12)], "2026-12-08T10:00Z")
    assert (d["analysed"], d["forecast"]) == (2, 2)


def test_a_day_is_complete_once_its_last_hour_is_analysed():
    assert summary([hour("2026-12-09T08:00Z")], "2026-12-09T08:00Z")["complete"] is True
    assert summary([hour("2026-12-09T08:00Z")], "2026-12-09T07:00Z")["complete"] is False
    assert summary([hour("2026-12-09T08:00Z")], "2026-12-09T08:00Z")["peaks"]["baldy"]["surface"][0] == "-" * 23 + "4"


def test_indices_keep_the_days_highest_and_snow_water_its_last():
    recs = [hour("2026-12-08T09:00Z", storm=10, swe_mm=50.0), hour("2026-12-08T10:00Z", storm=60, swe_mm=40.0),
            hour("2026-12-08T11:00Z", storm=20, swe_mm=30.0)]  # fmt: skip
    peak = summary(recs, "2026-12-08T11:00Z")["peaks"]["baldy"]
    assert peak["storm"] == [60] * 40 and peak["swe_mm"] == [30.0] * 40
    assert peak["wind"] == [0] * 40 and peak["has_terrain"] == [1] * 39 + [0]


def test_snow_and_rain_are_split_by_band():
    recs = [hour("2026-12-08T09:00Z", precip_mm=4.0, snow_by_band=[0.0, 1.0, 4.0, 4.0, 4.0]),
            hour("2026-12-08T10:00Z", precip_mm=1.0, snow_by_band=[0.0, 0.0, 0.5, 1.0, 1.0])]  # fmt: skip
    w = summary(recs, "2026-12-08T10:00Z")["peaks"]["baldy"]["weather"]
    assert w["precip_mm"] == 5.0
    assert w["snow_mm"] == [0.0, 1.0, 4.5, 5.0, 5.0]


def test_a_snow_day_has_no_rain_whatever_the_hour_files_round_to():
    recs = [hour(f"2026-12-08T{h:02d}:00Z", precip_mm=1.04, snow_by_band=[1.0] * 5, snow_level_m=1500) for h in range(9, 15)]
    assert summary(recs, "2026-12-08T14:00Z")["peaks"]["baldy"]["weather"]["rain_mm"] == [0.0] * 5


def test_rain_is_split_at_each_hours_snow_level():
    recs = [hour("2026-12-08T09:00Z", precip_mm=2.0, snow_level_m=2750),
            hour("2026-12-08T10:00Z", precip_mm=3.0, snow_level_m=4000),
            hour("2026-12-08T11:00Z", precip_mm=4.0, snow_level_m=1500)]  # fmt: skip
    rain = summary(recs, "2026-12-08T11:00Z")["peaks"]["baldy"]["weather"]["rain_mm"]
    assert (rain[0], rain[2], rain[4]) == (5.0, 4.0, 3.0)
    assert rain[0] >= rain[1] > rain[2] > rain[3] >= rain[4]


def test_the_snow_level_is_only_that_of_wet_hours():
    recs = [hour("2026-12-08T09:00Z", precip_mm=0.0, snow_level_m=3000),
            hour("2026-12-08T10:00Z", precip_mm=1.0, snow_level_m=2400),
            hour("2026-12-08T11:00Z", precip_mm=1.0, snow_level_m=2600)]  # fmt: skip
    assert summary(recs, "2026-12-08T11:00Z")["peaks"]["baldy"]["weather"]["snow_level_m"] == [2400, 2600]
    assert summary(recs[:1], "2026-12-08T09:00Z")["peaks"]["baldy"]["weather"]["snow_level_m"] is None


def test_wind_direction_is_averaged_round_north():
    recs = [hour("2026-12-08T09:00Z", wind_ms=10.0, wind_from_deg=350),
            hour("2026-12-08T10:00Z", wind_ms=10.0, wind_from_deg=10)]  # fmt: skip
    w = summary(recs, "2026-12-08T10:00Z")["peaks"]["baldy"]["weather"]
    assert (w["wind_from_deg"], w["wind_max_ms"], w["wind_mean_ms"]) == (0, 10.0, 10.0)


def test_a_gale_outweighs_a_breeze_in_the_direction():
    recs = [hour("2026-12-08T09:00Z", wind_ms=20.0, wind_from_deg=270),
            hour("2026-12-08T10:00Z", wind_ms=2.0, wind_from_deg=90)]  # fmt: skip
    w = summary(recs, "2026-12-08T10:00Z")["peaks"]["baldy"]["weather"]
    assert (w["wind_from_deg"], w["wind_max_ms"], w["wind_mean_ms"]) == (270, 20.0, 11.0)


def test_temperatures_keep_each_bands_range_and_cloud_its_mean():
    recs = [hour("2026-12-08T09:00Z", t_c=[-4.0, -5.0, -6.0, -7.0, -8.0], cloud_pct=100),
            hour("2026-12-08T10:00Z", t_c=[2.0, 1.0, 0.0, -1.0, -2.0], cloud_pct=50),
            hour("2026-12-08T11:00Z", t_c=[5.0, 4.0, 3.0, 2.0, 1.0], cloud_pct=0)]  # fmt: skip
    w = summary(recs, "2026-12-08T11:00Z")["peaks"]["baldy"]["weather"]
    assert w["t_min_c"] == [-4.0, -5.0, -6.0, -7.0, -8.0] and w["t_max_c"] == [5.0, 4.0, 3.0, 2.0, 1.0]
    assert w["cloud_pct"] == 50


def test_an_hour_from_another_day_is_refused():
    with pytest.raises(ValueError, match="2026-12-09T09:00Z is not in the local day 2026-12-08"):
        summary([hour("2026-12-09T09:00Z")], "2026-12-09T09:00Z")


def test_a_day_with_no_hours_is_refused():
    with pytest.raises(ValueError, match="no hours for 2026-12-08"):
        summary([], "2026-12-08T09:00Z")


def test_a_days_precipitation_keeps_its_hundredths():
    recs = [hour(f"2026-12-08T{h:02d}:00Z", precip_mm=0.04, snow_level_m=1500) for h in (9, 10, 11)]
    assert summary(recs, "2026-12-08T11:00Z")["peaks"]["baldy"]["weather"]["precip_mm"] == 0.12
