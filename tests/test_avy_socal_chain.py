"""From archived hours to the level shown and the report, one step feeding the next."""
import dataclasses
import json
from datetime import date, datetime, timedelta, timezone

import numpy as np
import pytest
from socal_snowpack.forcing import Forcing, snow_fraction
from socal_snowpack.grid import BANDS_M
from socal_snowpack.params import load_params

from socal_snow import cli, config, ensemble, points
from socal_snow.avy import daytable, members, shown, snowstore, socalreport, weather
from socal_snow.avy.daytable import series
from socal_snow.forcing import air
from socal_snow.hindcast.snowcover import Observation, load_settings
from socal_snow.points import Row
from tests.avytables import table
from tests.test_avy_socalreport import CHECK, INDEX, MADE, build, event, forest, members as area_members, winter

CFG = config.load_config()
PARAMS = load_params()
HOUR = timedelta(hours=1)
START = datetime(2019, 2, 14, 15, tzinfo=timezone.utc)
GROUND = np.array([2000.0, 2350.0])
BANDS = np.array([1900.0, 2500.0, 2950.0])


# members


def weather_rows(n, seed=5):
    """Rows where nothing repeats: two points, wind from every side, a snow level among the bands."""
    r = np.random.default_rng(seed)
    return [
        Row(START + k * HOUR, START + (k - 1) * HOUR, 0 if k in (4, 5) else 1, t2m_c=r.uniform(-6, 5, 2), z0c_m=r.uniform(2300, 3300, 2),
            rh0c_pct=r.uniform(30, 100, 2), t700_c=r.uniform(-9, 0, 2), z700_m=r.uniform(3000, 3150, 2), t500_c=r.uniform(-28, -14, 2),
            z500_m=r.uniform(5500, 5800, 2), u700_ms=r.uniform(-20, 20, 2), v700_ms=r.uniform(-20, 20, 2), precip_mm=r.uniform(0, 5, 2),
            cloud_pct=r.uniform(0, 100, 2), sw_wm2=r.uniform(0, 500, 2))
        for k in range(n + 1)
    ]  # fmt: skip


def as_the_ensemble_has_it(rows, leads, cfg):
    """Each member's totals over the rows, by ensemble.perturb hour by hour."""
    snow, rain, warm, speed, east, cloud, sun = ([] for _ in range(7))
    for prev, cur, lead in zip(rows, rows[1:], leads):
        t2m, gamma, level, u, v = air(prev, cur, GROUND, cfg)
        t = t2m[:, None] + gamma[:, None] * (GROUND[:, None] - BANDS[None])
        plain = Forcing(t_c=t[:, :, None], precip_mm=cur.precip_mm[:, None, None], snow_level_m=level[:, None, None],
                        snow_level_sd_m=np.asarray(cfg.forcing.snow_level_sd_m), wind_ms=np.hypot(u, v)[:, None, None],
                        wind_from_deg=0.0, cloud=0.0, doy=1, hour=0.0)  # fmt: skip
        got = ensemble.perturb(plain, cur.valid, cfg, lead)
        part = snow_fraction(BANDS[None, None, :, None], got.snow_level_m, got.snow_level_sd_m, got.precip_mm, PARAMS)
        snow.append((got.precip_mm * part)[..., 0].mean(axis=1))
        rain.append((got.precip_mm * (1 - part))[..., 0].mean(axis=1))
        warm.append(got.t_c[..., 0].mean(axis=1))
        speed.append(got.wind_ms[..., 0, 0])
        east.append(got.wind_ms[..., 0, 0] * u / np.hypot(u, v))
        cloud.append((prev.cloud_pct + cur.cloud_pct).mean() / 200)
        sun.append((prev.sw_wm2 + cur.sw_wm2).mean() / 2)
    return np.sum(snow, 0), np.sum(rain, 0), np.mean(warm, 0), np.mean(speed, (0, 2)), np.mean(east, (0, 2)), np.mean(cloud), np.mean(sun)


# the snowpack package never blends rain and snow over less than 150 m, so only a wider spread shows who has it
WIDE = dataclasses.replace(CFG, forcing=dataclasses.replace(CFG.forcing, snow_level_sd_m=400.0))


@pytest.mark.parametrize("cfg", [CFG, WIDE], ids=["as set", "wide"])
@pytest.mark.parametrize("leads", [[0] * 24, list(range(1, 25))], ids=["now", "ahead"])
def test_every_member_has_the_ensembles_own_weather(leads, cfg):
    rows = weather_rows(24)
    snow, rain, warm, speed, east, cloud, sun = as_the_ensemble_has_it(rows, leads, cfg)
    found = members.member_days(rows, GROUND, BANDS, cfg, PARAMS, 7, None if not any(leads) else leads)
    for m, days in enumerate(found):
        assert [d.band for d in days] == [0, 1, 2] and {(d.hours, d.filled_h) for d in days} == {(24, 2)}
        for b, d in enumerate(days):
            got = (d.snow_mm, d.rain_mm, d.t_mean_c, d.wind_mean_ms, d.wind_u_ms, d.cloud, d.sw_wm2)
            assert got == pytest.approx((snow[m, b], rain[m, b], warm[m, b], speed[m], east[m], cloud, sun))


def test_members_put_rows_in_order_with_their_own_leads():
    rows, leads = weather_rows(24), list(range(1, 25))
    want = members.member_days(rows, GROUND, BANDS, CFG, PARAMS, 7, leads)
    turned = [rows[0], *rows[:0:-1]]
    assert members.member_days(turned, GROUND, BANDS, CFG, PARAMS, 7, leads[::-1]) == want


def test_the_members_command_writes_each_member_its_own_table(tmp_path, monkeypatch, capsys):
    names = [p[0] for p in config.area_peaks(CFG, "jacinto")]
    n = len(names)
    rows = [dataclasses.replace(r, **{k: np.resize(getattr(r, k), n) for k in points.SOURCES}) for r in weather_rows(48)]
    for r in rows:
        points.append_row(tmp_path / "in", "jacinto", names, r)
    assert cli.main(["avy-members", "--data", str(tmp_path / "in"), "--out", str(tmp_path / "out"), "--area", "jacinto"]) == 0
    texts = [(tmp_path / "out" / f"{m:02d}" / "jacinto.csv").read_text(encoding="utf-8") for m in range(CFG.ensemble.members)]
    assert len(set(texts)) == len(texts)
    assert cli.main(["avy-days", "--set", "socal", "--data", str(tmp_path / "in"), "--out", str(tmp_path / "plain"), "--zone", "jacinto"]) == 0
    assert texts[0] == (tmp_path / "plain" / "jacinto.csv").read_text(encoding="utf-8")
    assert "jacinto: 20 members, 2 days" in capsys.readouterr().out


# snow on the ground


def scene(day, cells, snow, index=None):
    index = snow if index is None else index
    return Observation("x", datetime(*day, 18, tzinfo=timezone.utc), "t", *(np.array(v) for v in (cells, snow, index)))


def test_a_look_adds_the_shaded_slopes_of_every_peak_and_divides_by_the_clear_ones():
    cells, valid, snow = np.zeros((3, 2, 5, 8), int)
    cells[:, 1, [0, 1, 7]] = [[10, 20, 30], [40, 50, 60]]
    valid[:, 1, [0, 1, 7]] = [[10, 0, 30], [40, 0, 40]]
    snow[:, 1, [0, 1, 7]] = [[1, 0, 2], [4, 0, 23]]
    got = snowstore.looks([scene((2019, 1, 12), valid, snow)], cells, 2400.0, load_settings(), CFG)
    assert got["classification"] == [(date(2019, 1, 12), pytest.approx(30 / 120))]


def test_a_look_is_taken_in_the_model_band_nearest_the_height():
    cells = np.ones((1, 5, 8), int)
    snow = np.zeros((1, 5, 8), int)
    for band, middle in enumerate(BANDS_M):
        snow[:] = 0
        snow[:, band] = 1
        for height in (middle, middle - 100, middle + 100):
            assert snowstore.looks([scene((2019, 1, 12), cells, snow)], cells, height, load_settings(), CFG)["index"][0][1] == 1.0


def test_a_check_uses_the_melt_it_is_given():
    s = series(table("2019-01-10", [{"snow_mm": 30.0}, {"t_mean_c": 10.0}]))["below"]
    seen = {t: [(date(2019, 1, 11), 1.0)] for t in ("classification", "index")}
    assert [snowstore.check([(s, seen)], melt, load_settings(), CFG)["index"]["kept"] for melt in (1.0, 2.5)] == [1.0, 0.0]


@pytest.fixture
def archive(tmp_path, monkeypatch):
    """Every area's table and one scene a winter: snow in the two bands named, none in the rest."""
    asked = []
    day = [{"snow_mm": 30.0}] + [{}] * 3 + [{"t_mean_c": 10.0}] + [{}] * 3
    folder = tmp_path / "days"
    folder.mkdir()
    for area in config.area_names(CFG):
        bands = tuple(b for b, h in json.loads(open(cli.AVY_TREELINE).read())[area]["bands_m"].items() if h)
        text = table("2016-12-01", day, bands)
        text += "".join(table(f"{y}-12-01", day, bands).split("\n", 1)[1] for y in CFG.hindcast.winters[1:])
        (folder / f"{area}.csv").write_text(text, encoding="utf-8")

    def load_winter(data_dir, area, year):
        asked.append((area, year))
        cells = cli.load_tables(area, CFG).zones.cells
        return [scene((year, 12, 7), cells, cells), scene((year, 12, 8), cells, cells * 0)]

    monkeypatch.setattr(cli.snowcover, "load_winter", load_winter)
    return folder, asked


def test_the_snowstore_command_reads_every_winter_and_names_the_fastest_melt(archive, capsys):
    # 30 mm less one day at 10 C is 10 mm or more up to a melt of 2.0, not 2.1
    folder, asked = archive
    assert cli.main(["avy-snowstore", "--days", str(folder), "--archive", "nowhere"]) == 0
    said = capsys.readouterr().out
    assert set(asked) == {(a, y) for a in config.area_names(CFG) for y in CFG.hindcast.winters}
    assert "fastest that keeps 95%: 2.0;" in said and "2.1 mm: classification keeps 0.0% of 130," in said


def test_each_band_is_looked_at_at_its_own_height_and_the_report_checks_the_archived_weather(archive, monkeypatch, tmp_path):
    folder, _ = archive
    heights, first = [], []
    monkeypatch.setattr(cli.snowstore, "looks", lambda seen, cells, height, *a: heights.append(height) or {t: [] for t in ("classification", "index")})
    monkeypatch.setattr(cli.snowstore, "check", lambda pairs, *a: first.append(pairs[0][0].values["snow_mm"][0]) or CHECK)
    monkeypatch.setattr(cli.socalreport, "build", lambda *a: {"skill": {"storm": {}, "model": {}}, "verdict": None})
    monkeypatch.setattr(cli.socalreport, "markdown", lambda r: "x")
    for m in range(CFG.ensemble.members):
        (tmp_path / "in" / f"{m:02d}").mkdir(parents=True)
        (tmp_path / "in" / f"{m:02d}" / "baldy.csv").write_text(table("2016-12-01", [{"snow_mm": float(m)}], ("below", "near", "above")), encoding="utf-8")
    assert cli.main(["avy-socal-report", "--members", str(tmp_path / "in"), "--archive", "x", "--out", str(tmp_path / "out")]) == 0
    baldy = json.loads(open(cli.AVY_TREELINE).read())["baldy"]["bands_m"]
    assert heights == [baldy[b] for b in ("below", "near", "above")] and first == [0.0]


# the level shown


class Says:
    """A model giving the same shares every day, or by the day's snow."""

    names, classes = ("snow_1d",), np.array([1, 2, 3, 4])

    def __init__(self, *shares):
        self.of = shares

    def shares(self, x):
        if self.of:
            return np.repeat([self.of], len(x), axis=0)
        return (np.clip(x[:, :1] // 10, 1, 4) == self.classes).astype(float)


def last(first, others=None, model=None, cfg=CFG):
    """The Call for the last day; others are the members after the first."""
    days = {name: [table("2019-01-01", d, ("below",))] for name, d in (("first", first), ("others", others or first))}
    calls = shown.area(days["first"] + days["others"] * (cfg.ensemble.members - 1), shown.model(model or Says()), cfg)
    return calls[-1]


def test_ground_is_bare_under_the_line_and_not_on_it():
    assert last([{"snow_mm": 10.0}] + [{}] * 5).why is None
    assert last([{"snow_mm": 9.99}] + [{}] * 5).why == "bare"


def test_the_archived_weather_alone_sets_the_floors_and_the_bare_ground():
    cold = [{"snow_mm": 12.0}] + [{}] * 5
    rain = cold[:-1] + [{"rain_mm": 5.0}]
    assert last(cold, rain).level == 1 and last(rain, cold).level == 2
    assert last([{}] * 6, cold).why == "bare" and last(cold, [{}] * 6).why is None


def test_bare_ground_is_the_reason_even_with_the_members_apart():
    calm, wild = [{}] * 6, [{}] * 5 + [{"snow_mm": 40.0}]
    texts = [table("2019-01-01", d, ("below",)) for d in [calm] * 14 + [wild] * 6]
    c = shown.area(texts, shown.model(Says()), CFG)[-1]
    assert (c.low, c.high, c.level, c.why) == (1, 4, 0, "bare")


def test_a_weeks_snow_is_there_for_the_wind_on_the_seventh_day_and_not_the_eighth():
    blow = {"wind_max_ms": 16.0}
    under = [{"snow_mm": 12.0}] + [{}] * 8
    assert last(under + [{"snow_mm": 5.0}] + [{}] * 5 + [blow]).level == 2
    assert last(under + [{"snow_mm": 5.0}] + [{}] * 6 + [blow]).level == 1


def test_the_models_level_is_the_middle_of_its_chances():
    assert last([{"snow_mm": 12.0}] + [{}] * 5, model=Says(0.4, 0.15, 0.0, 0.45)).level == 2


# the report


def rows_of(text, heading):
    part = text.split(f"## {heading}\n", 1)[1].split("\n## ", 1)[0]
    return {c[0]: c[1:] for c in ([v.strip() for v in ln.strip("|").split("|")] for ln in part.splitlines() if ln.startswith("| "))}


def report():
    """Storm rule and model apart, members apart, bare until the 16th, a bare area, and an avalanche whose day is not certain."""
    late = [{}] * 15 + winter()[:45]
    calm, some = ([*late[:29], {"snow_mm": mm}, *late[30:]] for mm in (10.0, 40.0))
    tables = {"baldy": area_members(calm, some), "crest": area_members([{}] * 60, bands=("below",))}
    return build(tables, [event("2017-01-30"), event("2017-02-02", date_slack_days=2)])


def test_each_table_stands_under_its_own_heading():
    r = report()
    text = socalreport.markdown(r)
    assert r["all"]["storm"]["levels"] != r["all"]["model"]["levels"]
    for name, heading in (("storm", "The storm rule, day by day"), ("model", "The model, day by day")):
        got, t = rows_of(text, heading), r["by_area"][name]["baldy"]
        assert got["baldy"][1:6] == [f"{100 * t['levels'][str(k)] / t['band_days']:.0f}%" for k in range(1, 6)]
        assert got["crest"] == ["57", "0%", "0%", "0%", "0%", "0%", "100%", "0%"]


def test_each_methods_row_holds_its_own_numbers_snowy_dates_first():
    r = report()
    # 0.38 on snowy dates and 0.31 on any, so a swap shows
    assert round(r["skill"]["storm"]["expected"], 1) > round(r["skill"]["storm"]["expected_any_date"], 1)
    got = rows_of(socalreport.markdown(r), "Against the avalanches on record")
    for label, name in (("storm rule, the weather as archived", "storm_alone"), ("storm rule, as shown", "storm"),
                        ("model, the weather as archived", "model_alone"), ("model, as shown", "model")):  # fmt: skip
        s = r["skill"][name]
        assert got[label] == ["2", str(s["hits"]), f"{s['expected']:.1f}", f"{s['skill']:+.2f}", f"{s['expected_any_date']:.1f}", f"{s['skill_any_date']:+.2f}"]
    assert len({tuple(v) for k, v in got.items() if k.startswith(("storm rule", "model"))}) > 1


def test_the_opening_gives_each_method_its_own_skill():
    r = report()
    r["skill"]["model"] |= {"hits": 1, "skill": 0.11}
    r["skill"]["storm"] |= {"hits": 2, "skill": 0.77}
    assert "1 caught with skill +0.11, against 2 with +0.77" in socalreport.opening(r)


def test_the_satellite_table_and_the_rule_for_bare_ground_give_the_settings():
    text = socalreport.markdown(report())
    assert "| classification | 100 | 96% | 50 | 99% |" in text
    assert f"less {CFG.avy.melt_mm_per_c_day} mm for each degree" in text and f"under {CFG.avy.bare_mm:.0f} mm is bare" in text


def test_the_days_shown_reach_as_far_as_the_date_is_loose():
    got = report()["outcomes"][1]["shown"]["storm"]["below"]
    assert [d["day"][-5:] for d in got] == ["01-30", "01-31", "02-01", "02-02", "02-03", "02-04", "02-05"]


def test_an_area_has_snow_when_one_band_does_and_when_the_members_disagree():
    seen = {}

    def score(flags, events, cfg, snow=None):
        seen.update(snow)
        return real(flags, events, cfg, snow)

    real = socalreport.incidents.score
    socalreport.incidents.score = score
    try:
        snowy, bare = [{"snow_mm": 12.0}] + [{}] * 5, [{}] * 6
        both = table("2017-01-01", snowy, ("above",)) + table("2017-01-01", bare, ("below",)).split("\n", 1)[1]
        wild = table("2017-01-01", snowy[:-1] + [{"snow_mm": 40.0}], ("above",)) + table("2017-01-01", bare, ("below",)).split("\n", 1)[1]
        made = {**MADE, "storm_levels": {"below": [1, 4], "above": [1, 4]}}
        r = socalreport.build({"baldy": [both] * 14 + [wild] * 6}, forest(20), made, [event("2017-01-05")], CHECK, INDEX, CFG)
    finally:
        socalreport.incidents.score = real
    assert r["all"]["storm"]["spread"] == 1
    assert seen["baldy"] == {date(2017, 1, d): True for d in (4, 5, 6)}


def test_the_model_in_the_package_reads_what_the_weather_gives():
    made = json.loads(open(f"{cli.AVY_MODEL}/model.json").read())
    level = cli.Forest.load(f"{cli.AVY_MODEL}/level.npz")
    assert list(level.names) == made["features"] and set(level.names) <= set(shown.features.NAMES)
    assert set(made["storm_levels"]) == {"below", "near", "above"}
    assert daytable.VALUES == [f.name for f in dataclasses.fields(weather.BandDay) if f.name not in ("day", "band")]


def level_after(*days):
    text = table("2019-01-01", [{"snow_mm": 12.0}] + [{}] * 8 + list(days))
    return shown.area([text] * CFG.ensemble.members, shown.model(Says()), CFG)[-1].level


def test_the_day_after_a_strong_wind_on_new_snow_is_not_a_1():
    blow = {"wind_max_ms": 16.0}
    assert level_after({"snow_mm": 9.0}, blow) == 2
    assert level_after({"snow_mm": 9.0}, blow, {}) == 2
    assert level_after({"snow_mm": 9.0}, blow, {}, {}) == 1
    # with no snow in the week there was nothing to blow
    assert level_after(blow, {}) == 1


def test_a_lead_for_the_first_row_too_is_refused():
    rs = weather_rows(24)
    with pytest.raises(ValueError, match="24"):
        members.member_days(rs, GROUND, BANDS, CFG, PARAMS, lead_h=[1] * 25)


def test_the_report_says_what_the_storm_rule_cannot_say_and_which_weather_it_had():
    text = socalreport.markdown(build({"baldy": area_members(winter(d20={"snow_mm": 40.0}))}, [event("2017-01-20")]))
    assert "never 1, 4 or 5" in text
    assert "close to what happened" in text


def test_the_report_does_not_claim_the_safe_side_for_the_bare_call():
    text = socalreport.markdown(build({"baldy": area_members(winter(d20={"snow_mm": 40.0}))}, [event("2017-01-20")]))
    assert "errs toward showing a level" not in text
    # CHECK keeps 96% and 96% of the snow and finds 99% of the bare ground
    assert "calls bare 4% of the looks where shaded slopes had snow, and shows a level on 1% of the bare ones" in text


def test_the_snowstore_command_runs_with_no_bare_look(tmp_path, monkeypatch, capsys):
    (tmp_path / "baldy.csv").write_text(table("2017-01-01", [{"snow_mm": 30.0}] + [{}] * 5), encoding="utf-8")
    day = date(2017, 1, 4)
    monkeypatch.setattr(cli.snowstore, "looks", lambda *a: {t: [(day, 1.0)] for t in ("classification", "index")})
    assert cli.main(["avy-snowstore", "--days", str(tmp_path), "--archive", "x"]) == 0
    assert "fastest that keeps 95%" in capsys.readouterr().out
