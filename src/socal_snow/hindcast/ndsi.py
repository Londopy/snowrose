"""A second opinion on the scene classification's snow: the normalised difference snow index.

Snow is bright in green light and dark in the short-wave infrared; cloud is bright in both.
It is counted beside the classification, because the two disagree where snow is patchy.
"""

import numpy as np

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
