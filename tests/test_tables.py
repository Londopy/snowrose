import numpy as np
import pytest
from socal_snowpack.peaks import PEAKS

from socal_snow import cli, config

CFG = config.load_config()
AREAS = ["baldy", "cucamonga", "wrightwood", "crest", "gorgonio", "bigbear", "jacinto"]


def test_the_seven_areas_are_configured_in_order():
    assert config.area_names(CFG) == AREAS


def test_every_peak_is_in_exactly_one_area():
    slugs = [p[0] for area in AREAS for p in config.area_peaks(CFG, area)]
    assert sorted(slugs) == sorted(p[0] for p in PEAKS)
    assert len(slugs) == len(set(slugs)) == 34


@pytest.mark.parametrize("area", AREAS)
def test_packaged_tables_cover_every_area(area):
    tables = cli.load_tables(area, CFG)
    slugs = [p[0] for p in config.area_peaks(CFG, area)]
    assert tables.zones.slugs == slugs
    assert ((tables.zones.cells > 0).sum(axis=(1, 2)) > 0).all(), "a peak has no steep terrain at all"
    assert len(tables.cells) == len(tables.ground_m) == len(tables.grid_north) == len(slugs)
    assert (tables.ground_m > 500).all() and (np.abs(tables.grid_north) < 20).all()


def test_unknown_area_has_no_tables():
    with pytest.raises(ValueError, match="baldy"):
        cli.load_tables("tahoe", CFG)
