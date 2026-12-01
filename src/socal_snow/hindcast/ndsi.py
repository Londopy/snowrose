"""A second opinion on the scene classification's snow: the normalised difference snow index.

Snow is bright in green light and dark in the short-wave infrared; cloud is bright in both.
This is only used to check the classification on a sample of scenes.
"""

import numpy as np

from . import cog

NDSI_TENTHS = 4  # snow at an index of 0.4 or more
GREEN_MIN = 1000  # and a green reflectance of 0.1 or more
# from this processing baseline on, ESA adds 1000 to every reflectance value
OFFSET_FROM, OFFSET = "04.00", -1000


def offset_for(properties):
    """What to add to a scene's band values before dividing by 10000."""
    if properties.get("earthsearch:boa_offset_applied"):
        return 0
    return OFFSET if properties["s2:processing_baseline"] >= OFFSET_FROM else 0


def snow_by_ndsi(green, swir, offset):
    """Band values (reflectance times 10000, less the offset) to snow or not. Kept in whole
    numbers so a pixel exactly on a threshold falls the same way everywhere."""
    g, s = np.rint(green).astype(np.int64) + offset, np.rint(swir).astype(np.int64) + offset
    return ((g - s) * 10 >= NDSI_TENTHS * (g + s)) & (g + s > 0) & (g >= GREEN_MIN)


def _window(http, asset, rows, cols):
    return cog.read_window(http, asset["href"], cog.read_layout(http, asset["href"]), rows, cols)


def compare(item, cells, http, settings):
    """Over the cells the classification calls snow or clear ground, how many each test calls snow."""
    scl, swir, green = (item["assets"][k] for k in ("scl", "swir16", "green"))
    pixel, east, north = scl["proj:transform"][0], scl["proj:transform"][2], scl["proj:transform"][5]
    col = np.floor((cells.easting - east) / pixel).astype(int)
    row = np.floor((north - cells.northing) / pixel).astype(int)
    on = (row >= 0) & (row < scl["proj:shape"][0]) & (col >= 0) & (col < scl["proj:shape"][1])
    row, col = row[on], col[on]
    rows, cols = (row.min(), row.max() + 1), (col.min(), col.max() + 1)
    classes = _window(http, scl, rows, cols)
    infrared = _window(http, swir, rows, cols)
    fine = _window(http, green, (2 * rows[0], 2 * rows[1]), (2 * cols[0], 2 * cols[1])).astype(float)
    green20 = fine.reshape(fine.shape[0] // 2, 2, fine.shape[1] // 2, 2).mean(axis=(1, 3))
    by_index = snow_by_ndsi(green20, infrared, offset_for(item["properties"]))
    at = (row - rows[0], col - cols[0])
    seen, index = classes[at], by_index[at]
    by_class = np.isin(seen, settings.snow_classes)
    judged = by_class | np.isin(seen, settings.clear_classes)
    return {
        "both": int((judged & by_class & index).sum()),
        "classification_only": int((judged & by_class & ~index).sum()),
        "index_only": int((judged & ~by_class & index).sum()),
        "neither": int((judged & ~by_class & ~index).sum()),
    }
