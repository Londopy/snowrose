"""A second opinion on the scene classification's snow: the normalised difference snow index.

Snow is bright in green light and dark in the short-wave infrared; cloud is bright in both.
It is counted beside the classification, because the two disagree where snow is patchy.
"""

import numpy as np

NDSI_TENTHS = 4  # snow at an index of 0.4 or more
GREEN_MIN = 1000  # and a green reflectance of 0.1 or more
# From this processing baseline on, ESA adds 1000 to every band value. The catalogue's copies
# have it taken off again wherever the catalogue says so, and sometimes where it does not.
OFFSET_FROM, OFFSET = "04.00", -1000
CLOUD = (0, 1, 8, 9, 10)  # classes that hide the ground: nothing, saturated, cloud
# The darkest hundredth of 223 scenes' ground: under 700 on every scene without the offset that
# was mostly clear, bar one at 896, and 986 or more on every scene with it.
FLOOR_PLAIN, FLOOR_OFFSET = 850, 950
FLOOR_PIXELS, FLOOR_CLEAR = 1000, 0.25


def catalogue_offset(properties):
    """0 where the catalogue can be believed that band values are plain reflectance times 10000,
    None where only the pixels can say."""
    old = properties["s2:processing_baseline"] < OFFSET_FROM
    return 0 if old or properties.get("earthsearch:boa_offset_applied") else None


def offset_from(green, swir, classes):
    """What to add to band values before they are reflectance times 10000, told from the darkest
    ground in view. Shadow and snow are near zero in one band or the other, so the darkest
    hundredth sits near 0 on plain values and near 1000 on values that carry the offset. Dark
    ground settles it however little shows; a floor near 1000 only counts on a mostly clear
    window, because cloud gaps are bright. None when it cannot be told."""
    live = (green > 0) & (swir > 0)
    ground = live & ~np.isin(classes, CLOUD)
    if ground.sum() < FLOOR_PIXELS:
        return None
    floor = np.percentile(np.minimum(green, swir)[ground], 1)
    if floor < FLOOR_PLAIN:
        return 0
    if floor >= FLOOR_OFFSET and ground.sum() >= FLOOR_CLEAR * live.sum():
        return OFFSET
    return None


def snow_by_ndsi(green, swir, offset):
    """Band values (reflectance times 10000, less the offset) to snow or not. Kept in whole
    numbers so a pixel exactly on a threshold falls the same way everywhere."""
    g, s = np.rint(green).astype(np.int64) + offset, np.rint(swir).astype(np.int64) + offset
    return ((g - s) * 10 >= NDSI_TENTHS * (g + s)) & (g + s > 0) & (g >= GREEN_MIN)
