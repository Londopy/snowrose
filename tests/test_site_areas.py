import dataclasses
import json
import os

from socal_snowpack.peaks import in_area

from socal_snow import config

PATH = os.path.join(os.path.dirname(__file__), "..", "site", "src", "areas.json")


def expected():
    cfg = config.load_config()
    names = dataclasses.asdict(cfg.areas)
    return [
        {
            "area": area,
            "name": names[area],
            "peaks": [
                {"slug": slug, "name": name, "lat": lat, "lon": lon, "summit_ft": summit_ft}
                for slug, name, _, lat, lon, summit_ft in in_area(names[area])
            ],
        }
        for area in config.area_names(cfg)
    ]


def test_the_pages_area_list_is_the_configured_areas_and_the_models_peaks():
    with open(PATH, encoding="utf-8") as f:
        assert json.load(f) == expected(), "site/src/areas.json is out of date with config.toml or the model's peak list"


def test_no_two_peaks_share_a_slug():
    slugs = [peak["slug"] for area in expected() for peak in area["peaks"]]
    assert len(slugs) == 34 == len(set(slugs))
