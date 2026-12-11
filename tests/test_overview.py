from datetime import datetime, timedelta, timezone

from socal_snow import config, overview
from socal_snow.times import format_time

CFG = config.load_config()
HOUR = timedelta(hours=1)
# 4 pm local on 10 December
NOW = datetime(2026, 12, 11, 0, tzinfo=timezone.utc)
LEVELS = {"watch": 20, "elevated": 45, "strong": 75}
SURFACES = ["none", "powder", "wind-affected", "firm", "ice", "soft", "wet"]
ICE = 4
ZONES = 40


def zone(band, aspect):
    return band * 8 + aspect


def peak(steep_bands=range(5), t_c=-5.0, precip_mm=0.0, snow_level_m=2000, wind_ms=3.0, wind_from_deg=270,
         snow_mm=(0, 0, 0, 0, 0), surface=None, **problems):  # fmt: skip
    """One peak in an hour record. problems are {zone: value} for storm, wind, wet or persistent."""
    values = {k: [0] * ZONES for k in ("storm", "wind", "wet", "persistent")}
    for name, at in problems.items():
        for z, v in at.items():
            values[name][z] = v
    return {
        "weather": {"t_c": [t_c] * 5, "precip_mm": precip_mm, "snow_level_m": snow_level_m, "wind_ms": wind_ms,
                    "wind_from_deg": wind_from_deg},  # fmt: skip
        "has_terrain": [int(z // 8 in steep_bands) for z in range(ZONES)],
        "surface": surface or [1] * ZONES,
        "snow_mm": [float(snow_mm[z // 8]) for z in range(ZONES)],
        **values,
    }


def record(valid, **peaks):
    return {"valid": format_time(valid), "surface_names": SURFACES, "peaks": peaks or {"baldy": peak()}}


def hours(n, make, end=NOW):
    """n records ending at end, oldest first; make(valid) gives each hour's peaks."""
    return [record(end - k * HOUR, **make(end - k * HOUR)) for k in reversed(range(n))]


def entry(records):
    return overview.entry(records, LEVELS, CFG)


def test_new_snow_is_the_last_72_hours_at_the_highest_steep_band_of_the_snowiest_peak():
    def make(valid):
        return {
            # steep up to band 2 only: what falls on bands 3 and 4 is not counted
            "low": peak(steep_bands=range(3), snow_mm=(0, 0, 0.5, 9, 9)),
            "high": peak(snow_mm=(0, 0, 0, 0, 0.25)),
        }

    assert entry(hours(72, make))["new_snow_mm"] == 36.0


def test_a_73_hour_old_snowfall_does_not_count():
    def make(valid):
        return {"baldy": peak(snow_mm=(0, 0, 0, 0, 40.0 if valid == NOW - 72 * HOUR else 1.0 if valid == NOW else 0))}

    assert entry(hours(80, make))["new_snow_mm"] == 1.0


def storms(wet):
    """Records for 14 days with precipitation at the hours-before-NOW in wet: {hours_ago: (mm, snow level)}."""
    def make(valid):
        mm, level = wet.get(round((NOW - valid) / HOUR), (0.0, 3000))
        return {"dry": peak(precip_mm=mm / 10, snow_level_m=500), "wet": peak(precip_mm=mm, snow_level_m=level)}

    return hours(14 * 24, make)


def test_storm_is_the_newest_run_of_wet_hours_that_adds_up_to_enough():
    # 2 mm ten hours ago is too little to be a storm; the one before it counts
    found = entry(storms({10: (2.0, 2500), 40: (3.0, 1800), 41: (9.0, 2000)}))["storm"]
    assert found == {"ended": format_time(NOW - 40 * HOUR), "snow_level_m": 1950}


def test_storm_is_the_newest_at_any_peak_not_the_wettest_peaks_last():
    def make(valid):
        ago = round((NOW - valid) / HOUR)
        return {
            "a": peak(precip_mm={240: 30.0, 24: 4.0}.get(ago, 0.0), snow_level_m=1500),
            "b": peak(precip_mm=8.0 if ago == 24 else 0.0, snow_level_m=2100),
        }

    found = entry(hours(14 * 24, make))["storm"]
    assert found == {"ended": format_time(NOW - 24 * HOUR), "snow_level_m": 2100}


def test_wet_hours_join_across_a_dry_gap_shorter_than_12_hours():
    # 11 dry hours between 52 and 40 hours ago: one storm of 5 mm
    joined = entry(storms({40: (2.5, 1800), 52: (2.5, 2204)}))["storm"]
    assert joined == {"ended": format_time(NOW - 40 * HOUR), "snow_level_m": 2000}
    # 12 dry hours: two showers, neither enough
    assert entry(storms({40: (2.5, 1800), 53: (2.5, 2204)}))["storm"] is None


def test_an_hour_under_a_tenth_of_a_millimetre_is_dry():
    assert entry(storms({40: (5.0, 1800), 30: (0.09, 3000)}))["storm"]["ended"] == format_time(NOW - 40 * HOUR)


def test_no_storm_in_14_days_is_null():
    assert entry(storms({}))["storm"] is None


def nights(end, cold):
    """Three days of records ending at end; cold is {local (day, hour): band-2 temperature of the colder peak}."""
    def make(valid):
        local = valid - 8 * HOUR
        t = cold.get((local.day, local.hour), 5.0)
        return {"warm": peak(t_c=t + 3), "cold": {**peak(), "weather": {**peak()["weather"], "t_c": [9, 9, t, 9, 9]}}}

    return hours(72, make, end)


def test_low_is_the_coldest_hour_of_the_night_at_band_2_over_the_peaks():
    # newest hour is 10 am local on the 10th: last night is the night of the 9th
    cold = {(9, 17): -20.0, (9, 18): -3.0, (10, 2): -6.5, (10, 9): -4.0, (10, 10): -30.0}
    found = entry(nights(datetime(2026, 12, 10, 18, tzinfo=timezone.utc), cold))["low"]
    assert found == {"night_of": "2026-12-09", "t_c": -6.5}


def test_tonight_counts_once_the_newest_hour_is_past_4_am():
    cold = {(9, 23): -8.0, (10, 23): -2.0, (11, 3): -12.0, (11, 4): -1.0}
    at_3 = entry(nights(datetime(2026, 12, 11, 11, tzinfo=timezone.utc), cold))["low"]
    assert at_3 == {"night_of": "2026-12-09", "t_c": -8.0}
    at_4 = entry(nights(datetime(2026, 12, 11, 12, tzinfo=timezone.utc), cold))["low"]
    assert at_4 == {"night_of": "2026-12-10", "t_c": -12.0}


def test_an_evening_hour_still_shows_last_night():
    cold = {(9, 23): -8.0, (10, 19): -15.0}
    found = entry(nights(datetime(2026, 12, 11, 4, tzinfo=timezone.utc), cold))["low"]
    assert found == {"night_of": "2026-12-09", "t_c": -8.0}


def test_low_is_null_when_no_night_hour_is_there():
    assert entry([record(NOW)])["low"] is None


def test_wind_is_the_newest_hour_at_the_windiest_peak():
    older = record(NOW - HOUR, a=peak(wind_ms=30.0, wind_from_deg=10), b=peak())
    newest = record(NOW, a=peak(wind_ms=4.0, wind_from_deg=90), b=peak(wind_ms=11.2, wind_from_deg=250))
    assert entry([older, newest])["wind"] == {"speed_ms": 11.2, "from_deg": 250}


def test_ice_counts_steep_zones_reading_ice_at_the_newest_hour():
    icy = [1] * ZONES
    for z in (zone(0, 0), zone(1, 3), zone(4, 7)):
        icy[z] = ICE
    older = record(NOW - HOUR, a=peak(surface=[ICE] * ZONES), b=peak())
    # band 4 is not steep on a, so its ice there is not counted
    newest = record(NOW, a=peak(steep_bands=range(4), surface=icy), b=peak(surface=icy))
    found = entry([older, newest])
    assert found["ice"] == [5, 72]
    assert found["peaks"]["a"]["ice"] == [2, 32] and found["peaks"]["b"]["ice"] == [3, 40]


def test_concerns_are_the_two_highest_problems_at_watch_or_above():
    newest = record(
        NOW,
        a=peak(storm={3: 50}, wind={5: 19}, wet={0: 30}),
        b=peak(storm={7: 80, 8: 60}, persistent={9: 46}),
    )
    found = entry([newest])
    assert found["concerns"] == [
        {"problem": "storm", "level": 3, "peak": "b"},
        {"problem": "persistent", "level": 2, "peak": "b"},
    ]
    assert found["peaks"] == {"a": {"level": 2, "ice": [0, 40]}, "b": {"level": 3, "ice": [0, 40]}}


def test_equal_concerns_keep_the_order_storm_wind_wet_persistent():
    newest = record(NOW, a=peak(persistent={1: 45}, wet={2: 45}, wind={3: 45}))
    assert [c["problem"] for c in entry([newest])["concerns"]] == ["wind", "wet"]


def test_a_concern_on_ground_that_is_not_steep_is_left_out():
    newest = record(NOW, a=peak(steep_bands=range(4), storm={zone(4, 0): 90, zone(1, 0): 20}))
    found = entry([newest])
    assert found["concerns"] == [{"problem": "storm", "level": 1, "peak": "a"}]
    assert found["peaks"]["a"]["level"] == 1


def test_nothing_at_watch_gives_no_concerns():
    assert entry([record(NOW, a=peak(storm={0: 19}))])["concerns"] == []


def test_valid_is_the_newest_hour():
    assert entry([record(NOW - HOUR), record(NOW)])["valid"] == format_time(NOW)


def test_an_area_with_nothing_yet_is_listed_and_empty():
    assert entry([]) == {"valid": None}


def test_the_document_lists_areas_in_the_order_given_under_the_notice():
    doc = overview.document({"crest": {"valid": None}, "baldy": entry([record(NOW)])}, NOW + timedelta(minutes=20), LEVELS)
    assert list(doc) == ["schema", "notice", "ran_at", "levels", "areas"]
    assert doc["schema"] == 1 and doc["notice"] == config.NOTICE and doc["levels"] == LEVELS
    assert doc["ran_at"] == "2026-12-11T00:20Z"
    assert list(doc["areas"]) == ["crest", "baldy"] and doc["areas"]["baldy"]["valid"] == "2026-12-11T00:00Z"
