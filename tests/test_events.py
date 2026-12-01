from datetime import date

import numpy as np
import pytest

from socal_snow import config
from socal_snow.hindcast.events import load_events, zone_mask
from socal_snow.zones import Zones

CFG = config.load_config()
FULL = """
[[event]]
id = "2017-01-26-baldy-bowl"
kind = "avalanche"
date = 2017-01-26
area = "baldy"
peak = "baldy"
aspects = ["SE", "S"]
elev_m = [2600, 3000]
problem = "wind"
summary = "Three hikers carried in Baldy Bowl."
sources = ["https://example.test/a", "https://example.test/b"]
"""
MINIMAL = """
[[event]]
id = "2023-03-01-baldy-road"
kind = "avalanche"
date = 2023-03-01
date_slack_days = 1
area = "baldy"
summary = "Slide onto Mt. Baldy Road, below the lowest band the model covers."
sources = ["https://example.test/c"]
"""
UNTESTED = """
[[event]]
id = "2008-01-25-wrightwood"
kind = "avalanche"
date = 2008-01-25
area = "wrightwood"
tested = false
why_not = "before November 2016, when usable HRRR starts"
summary = "Three killed outside Mountain High."
sources = ["https://example.test/d"]
"""


def load(tmp_path, text):
    path = tmp_path / "events.toml"
    path.write_text(text, encoding="utf-8")
    return load_events(str(path), CFG)


def baldy_zones():
    peaks = config.area_peaks(CFG, "baldy")
    cells = np.ones((len(peaks), 5, 8), np.int32)
    cells[0, 4] = 0  # Mt. Baldy has nothing in the top band
    return Zones(
        slugs=[p[0] for p in peaks],
        lat=np.zeros(len(peaks)),
        lon=np.zeros(len(peaks)),
        summit_m=np.zeros(len(peaks)),
        cells=cells,
        horizon=np.zeros((len(peaks), 5, 8, 36), np.float32),
    )


def test_loads_a_full_event_and_a_minimal_one(tmp_path):
    full, minimal, untested = load(tmp_path, FULL + MINIMAL + UNTESTED)
    assert (full.id, full.kind, full.date, full.date_slack_days) == (
        "2017-01-26-baldy-bowl",
        "avalanche",
        date(2017, 1, 26),
        0,
    )
    assert (full.peak, full.aspects, full.elev_m, full.problem) == ("baldy", ("SE", "S"), (2600.0, 3000.0), "wind")
    assert full.tested and full.level == "zone" and len(full.sources) == 2
    assert (minimal.peak, minimal.aspects, minimal.elev_m, minimal.problem) == (None, (), None, None)
    assert minimal.date_slack_days == 1 and minimal.level == "area"
    assert not untested.tested and "November 2016" in untested.why_not


def test_a_named_peak_without_aspect_is_peak_level(tmp_path):
    (e,) = load(tmp_path, FULL.replace('aspects = ["SE", "S"]\n', "").replace("elev_m = [2600, 3000]\n", ""))
    assert e.level == "peak"


@pytest.mark.parametrize(
    "old, new, field",
    [
        ('area = "baldy"', 'area = "tahoe"', "area"),
        ('peak = "baldy"', 'peak = "san_gorgonio"', "peak"),
        ('kind = "avalanche"', 'kind = "rockfall"', "kind"),
        ('aspects = ["SE", "S"]', 'aspects = ["SE", "up"]', "aspects"),
        ("elev_m = [2600, 3000]", "elev_m = [3000, 2600]", "elev_m"),
        ("elev_m = [2600, 3000]", "elev_m = 2600", "elev_m"),
        ('aspects = ["SE", "S"]', 'aspects = "SE"', "aspects"),
        ('problem = "wind"', 'problem = "wind"\ntested = "false"\nwhy_not = "no weather"', "tested"),
        ('problem = "wind"', 'problem = "cornice"', "problem"),
        ("date = 2017-01-26", 'date = "late January 2017"', "date"),
        ('sources = ["https://example.test/a", "https://example.test/b"]', "sources = []", "sources"),
        ('sources = ["https://example.test/a", "https://example.test/b"]', 'sources = ["a newspaper"]', "sources"),
        ('summary = "Three hikers carried in Baldy Bowl."', 'summary = ""', "summary"),
    ],
)
def test_a_bad_field_names_the_event_and_the_field(tmp_path, old, new, field):
    assert old in FULL
    with pytest.raises(ValueError, match=f"2017-01-26-baldy-bowl.*{field}"):
        load(tmp_path, FULL.replace(old, new))


def test_untested_needs_a_reason(tmp_path):
    with pytest.raises(ValueError, match="2008-01-25-wrightwood.*why_not"):
        load(tmp_path, UNTESTED.replace('why_not = "before November 2016, when usable HRRR starts"\n', ""))


def test_an_event_outside_every_area_must_be_untested(tmp_path):
    with pytest.raises(ValueError, match="2023-03-01-baldy-road.*area"):
        load(tmp_path, MINIMAL.replace('area = "baldy"', 'area = "none"'))


def test_ids_must_be_unique(tmp_path):
    with pytest.raises(ValueError, match="2023-03-01-baldy-road.*twice"):
        load(tmp_path, MINIMAL + MINIMAL)


def test_mask_uses_aspect_and_elevation(tmp_path):
    (e,) = load(tmp_path, FULL)
    mask = zone_mask(e, baldy_zones())
    assert mask.shape == (7, 5, 8)
    assert mask[0, 2, [3, 4]].all() and mask[0, 3, [3, 4]].all()  # 2,600-2,900 and 2,900-3,200 m, SE and S
    assert mask.sum() == 4  # nothing else, and no other peak


def test_an_elevation_that_stops_at_a_band_edge_leaves_the_band_above_out(tmp_path):
    (e,) = load(tmp_path, FULL.replace("elev_m = [2600, 3000]", "elev_m = [2400, 2600]"))
    assert zone_mask(e, baldy_zones())[0].any(axis=1).tolist() == [False, True, False, False, False]


def test_mask_leaves_out_zones_without_terrain(tmp_path):
    (e,) = load(tmp_path, FULL.replace("elev_m = [2600, 3000]", "elev_m = [3250, 3400]"))
    assert not zone_mask(e, baldy_zones()).any()  # Mt. Baldy has no terrain that high


def test_mask_without_a_peak_covers_the_area(tmp_path):
    (e,) = load(tmp_path, MINIMAL)
    zones = baldy_zones()
    assert np.array_equal(zone_mask(e, zones), zones.cells > 0)


def test_event_below_the_lowest_band_has_an_empty_mask(tmp_path):
    (e,) = load(tmp_path, FULL.replace("elev_m = [2600, 3000]", "elev_m = [1700, 1950]"))
    assert not zone_mask(e, baldy_zones()).any()


def test_the_packaged_events_file_loads():
    events = load_events(cfg=CFG)
    assert len({e.id for e in events}) == len(events) >= 4
    old = [e for e in events if e.date < date(2016, 11, 1)]
    assert {e.date.year for e in old} >= {2005, 2008} and not any(e.tested for e in old)
    assert all(e.sources and e.summary for e in events)
