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
FLOOR_PIXELS, FLOOR_CLEAR = 1000, 0.5


def catalogue_offset(properties):
    """0 where the catalogue can be believed that band values are plain reflectance times 10000,
    None where only the pixels can say."""
    old = properties["s2:processing_baseline"] < OFFSET_FROM
    return 0 if old or properties.get("earthsearch:boa_offset_applied") else None


def dark_floor(green, swir, classes):
    """The darkest hundredth of the ground in a window, how many of its pixels are ground, and
    how many hold data at all. No floor on too little ground."""
    live = (green > 0) & (swir > 0)
    ground = live & ~np.isin(classes, CLOUD)
    seen = int(ground.sum())
    floor = float(np.percentile(np.minimum(green, swir)[ground], 1)) if seen >= FLOOR_PIXELS else None
    return floor, seen, int(live.sum())


def offset_from(views):
    """What to add to a scene's band values before they are reflectance times 10000, told from
    the dark floor of each window looked at. Shadow and snow are near zero in one band or the
    other, so the floor sits near 0 on plain values and near 1000 on values that carry the
    offset. Dark ground in any one window settles it, since the offset leaves none anywhere. A
    floor near 1000 only counts if every window has it and half of what was looked at is clear:
    fresh snow under broken cloud has no dark ground either. None when it cannot be told."""
    floors = [floor for floor, _, _ in views if floor is not None]
    if any(floor < FLOOR_PLAIN for floor in floors):
        return 0
    ground, live = sum(v[1] for v in views), sum(v[2] for v in views)
    if floors and min(floors) >= FLOOR_OFFSET and ground >= FLOOR_CLEAR * live:
        return OFFSET
    return None


def snow_by_ndsi(green, swir, offset):
    """Band values (reflectance times 10000, less the offset) to snow or not. Kept in whole
    numbers so a pixel exactly on a threshold falls the same way everywhere."""
    g, s = np.rint(green).astype(np.int64) + offset, np.rint(swir).astype(np.int64) + offset
    return ((g - s) * 10 >= NDSI_TENTHS * (g + s)) & (g + s > 0) & (g >= GREEN_MIN)
