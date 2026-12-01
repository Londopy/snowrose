"""Find the Sentinel-2 scenes over a place in the Earth Search catalogue."""

import json
from dataclasses import dataclass
from datetime import datetime
from urllib.parse import urlencode

from .ndsi import offset_for

EPSG = 32611  # UTM zone 11 north, the grid every modelled peak is on
PAGE = 100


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
    offset: int  # what to add to band values before they are reflectance times 10000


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
        offset=offset_for(item["properties"]),
    )


def search(bbox, start, end, http, settings):
    """Scenes whose footprint touches bbox (west, south, east, north) between two times, oldest
    first, and how many were left out for being on another UTM zone's grid."""
    stamp = "%Y-%m-%dT%H:%M:%SZ"
    query = {"collections": settings.collection, "bbox": ",".join(f"{v:g}" for v in bbox),
             "datetime": f"{start:{stamp}}/{end:{stamp}}", "limit": PAGE}  # fmt: skip
    url = f"{settings.stac_url}?{urlencode(query)}"
    found, skipped = [], 0
    while url:
        page = json.loads(http.get(url))
        for item in page["features"]:
            if item["properties"].get("proj:epsg") == EPSG:
                found.append(_scene(item))
            else:
                skipped += 1
        url = next((link["href"] for link in page.get("links", []) if link.get("rel") == "next"), None)
    return sorted(found, key=lambda s: (s.when, s.id)), skipped
