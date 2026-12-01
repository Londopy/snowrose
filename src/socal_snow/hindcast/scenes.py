"""Find the Sentinel-2 scenes over a place in the Earth Search catalogue."""

import json
from dataclasses import dataclass
from datetime import datetime
from urllib.parse import urlencode

from .ndsi import catalogue_offset

EPSG = 32611  # UTM zone 11 north, the grid every modelled peak is on
PAGE = 100
FILES = ("scl", "green", "swir16")


@dataclass(frozen=True)
class Scene:
    id: str
    when: datetime
    tile: str  # MGRS tile, like 11SMT
    origin: tuple  # easting and northing of the upper-left corner of the 20 m grid
    pixel_m: float
    shape: tuple  # rows, columns
    scl_url: str  # the scene classification file, 20 m
    green_url: str  # band 3, 10 m
    swir_url: str  # band 11, 20 m
    offset: int | None  # what to add to band values to get reflectance times 10000; None if only the pixels can say


def _scene(item):
    scl = item["assets"]["scl"]
    dx, _, east, _, _, north = scl["proj:transform"][:6]
    return Scene(
        id=item["id"],
        when=datetime.fromisoformat(item["properties"]["datetime"].replace("Z", "+00:00")),
        tile=item["properties"]["grid:code"].removeprefix("MGRS-"),
        origin=(float(east), float(north)),
        pixel_m=float(dx),
        shape=tuple(scl["proj:shape"]),
        scl_url=scl["href"],
        green_url=item["assets"]["green"]["href"],
        swir_url=item["assets"]["swir16"]["href"],
        offset=catalogue_offset(item["properties"]),
    )


def _on_https(item):
    # a few old items point at JPEG 2000 files in a bucket that only answers paying requests
    return all(item["assets"][name]["href"].startswith("https://") for name in FILES)


def search(bbox, start, end, http, settings):
    """Scenes whose footprint touches bbox (west, south, east, north) between two times, oldest
    first, and how many were left out: "skipped" for being on another UTM zone's grid,
    "unreadable" for files that are not served over https."""
    stamp = "%Y-%m-%dT%H:%M:%SZ"
    query = {"collections": settings.collection, "bbox": ",".join(f"{v:g}" for v in bbox),
             "datetime": f"{start:{stamp}}/{end:{stamp}}", "limit": PAGE}  # fmt: skip
    url = f"{settings.stac_url}?{urlencode(query)}"
    found, left_out = [], {"skipped": 0, "unreadable": 0}
    while url:
        page = json.loads(http.get(url))
        for item in page["features"]:
            if item["properties"].get("proj:epsg") != EPSG:
                left_out["skipped"] += 1
            elif not _on_https(item):
                left_out["unreadable"] += 1
            else:
                found.append(_scene(item))
        url = next((link["href"] for link in page.get("links", []) if link.get("rel") == "next"), None)
    return sorted(found, key=lambda s: (s.when, s.id)), left_out
