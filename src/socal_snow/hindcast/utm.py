"""Latitude and longitude (WGS84) to UTM metres, by the Krueger series."""

import numpy as np

A = 6378137.0
F = 1 / 298.257223563
K0 = 0.9996
N = F / (2 - F)
RADIUS = A / (1 + N) * (1 + N**2 / 4 + N**4 / 64)
ALPHA = (N / 2 - 2 * N**2 / 3 + 5 * N**3 / 16, 13 * N**2 / 48 - 3 * N**3 / 5, 61 * N**3 / 240)


def to_utm(lat, lon, zone):
    """Easting and northing in a UTM zone of the northern hemisphere."""
    phi = np.radians(lat)
    lam = np.radians(np.asarray(lon) - (6 * zone - 183))
    c = 2 * np.sqrt(N) / (1 + N)
    t = np.sinh(np.arctanh(np.sin(phi)) - c * np.arctanh(c * np.sin(phi)))
    xi = np.arctan2(t, np.cos(lam))
    eta = np.arctanh(np.sin(lam) / np.sqrt(1 + t**2))
    east, north = eta, xi
    for j, a in enumerate(ALPHA, start=1):
        east = east + a * np.cos(2 * j * xi) * np.sinh(2 * j * eta)
        north = north + a * np.sin(2 * j * xi) * np.cosh(2 * j * eta)
    return 500000.0 + K0 * RADIUS * east, K0 * RADIUS * north
