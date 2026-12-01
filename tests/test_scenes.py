import json
from datetime import datetime, timezone

from socal_snow.hindcast import scenes
from socal_snow.hindcast.snowcover import load_settings

SETTINGS = load_settings()
NEXT = "https://earth-search.aws.element84.com/v1/search?collections=sentinel-2-l2a&limit=100&next=abc"


def item(ident, when, epsg=32611, tile="MGRS-11SMT"):
    return {
        "id": ident,
        "properties": {"datetime": when, "proj:epsg": epsg, "grid:code": tile,
                       "s2:processing_baseline": "05.09", "earthsearch:boa_offset_applied": False},
        "assets": {
            "scl": {
                "href": f"https://example.test/{ident}/SCL.tif",
                "proj:shape": [5490, 5490],
                "proj:transform": [20, 0, 399960, 0, -20, 3800040],
            },
            "green": {"href": f"https://example.test/{ident}/B03.tif"},
            "swir16": {"href": f"https://example.test/{ident}/B11.tif"},
        },
    }


class Pages:
    def __init__(self, pages):
        self.pages, self.urls = pages, []

    def get(self, url, start=None, end=None):
        self.urls.append(url)
        return json.dumps(self.pages[len(self.urls) - 1]).encode()


def two_pages():
    first = {
        "features": [item("S2B_11SMT_20230227_0_L2A", "2023-02-27T18:45:00.293000Z"),
                     item("S2A_10SGD_20230222_0_L2A", "2023-02-22T18:44:56Z", epsg=32610)],
        "links": [{"rel": "next", "method": "GET", "href": NEXT}, {"rel": "root", "href": "https://example.test"}],
    }  # fmt: skip
    second = {"features": [item("S2A_11SMT_20230212_0_L2A", "2023-02-12T18:44:50Z")], "links": []}
    return Pages([first, second])


def search(http):
    start, end = datetime(2023, 2, 1, tzinfo=timezone.utc), datetime(2023, 3, 1, tzinfo=timezone.utc)
    return scenes.search((-117.66, 34.27, -117.62, 34.30), start, end, http, SETTINGS)


def test_every_page_is_read_and_scenes_come_back_oldest_first():
    http = two_pages()
    found, left_out = search(http)
    assert [s.id for s in found] == ["S2A_11SMT_20230212_0_L2A", "S2B_11SMT_20230227_0_L2A"]
    assert http.urls[1] == NEXT and len(http.urls) == 2
    assert left_out == {"skipped": 1, "unreadable": 0}  # the scene on another UTM zone's grid


def test_the_first_request_names_the_place_and_the_dates():
    http = two_pages()
    search(http)
    first = http.urls[0]
    assert first.startswith(SETTINGS.stac_url + "?") and "collections=sentinel-2-l2a" in first
    assert "bbox=-117.66%2C34.27%2C-117.62%2C34.3" in first
    assert "datetime=2023-02-01T00%3A00%3A00Z%2F2023-03-01T00%3A00%3A00Z" in first


def test_a_scene_carries_its_grid_and_file():
    (first, _), _ = search(two_pages())
    assert first.when == datetime(2023, 2, 12, 18, 44, 50, tzinfo=timezone.utc) and first.tile == "11SMT"
    assert first.origin == (399960.0, 3800040.0) and first.pixel_m == 20.0 and first.shape == (5490, 5490)
    assert first.scl_url == "https://example.test/S2A_11SMT_20230212_0_L2A/SCL.tif"
    assert first.green_url.endswith("/B03.tif") and first.swir_url.endswith("/B11.tif")
    assert first.offset is None  # the catalogue cannot be believed about this scene's band values


def test_a_scene_whose_files_are_not_on_https_is_left_out_and_counted():
    old = item("S2B_11SMT_20180213_1_L2A", "2018-02-13T18:44:50Z")
    for name in ("scl", "green", "swir16"):
        old["assets"][name]["href"] = f"s3://sentinel-s2-l2a/tiles/11/S/MT/2018/2/13/1/{name}.jp2"
    http = Pages([{"features": [old, item("S2A_11SMT_20180218_0_L2A", "2018-02-18T18:44:50Z")], "links": []}])
    found, left_out = search(http)
    assert [s.id for s in found] == ["S2A_11SMT_20180218_0_L2A"]
    assert left_out == {"skipped": 0, "unreadable": 1}
