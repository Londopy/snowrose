"""Turn two consecutive HRRR rows into the snowpack model's forcing for the hour between them.

Every number here that is a judgement call is in config.toml under [forcing].
"""

import math
from datetime import timedelta

import numpy as np
from socal_snowpack.forcing import Forcing
from socal_snowpack.grid import BANDS_M


def pressure_hpa(z_m):
    """Standard-atmosphere pressure at a height."""
    return 1013.25 * (1 - 2.25577e-5 * z_m) ** 5.25588


def _vapour_hpa(t_c):
    return 6.112 * np.exp(17.67 * t_c / (t_c + 243.5))


def wet_bulb_c(t_c, rh_pct, p_hpa, cfg):
    """Wet-bulb temperature from the psychrometric equation, by bisection."""
    t_c, rh_pct, p_hpa = np.broadcast_arrays(np.asarray(t_c, float), rh_pct, p_hpa)
    vapour = rh_pct / 100.0 * _vapour_hpa(t_c)
    lo, hi = t_c - 30.0, t_c.copy()
    for _ in range(40):
        mid = (lo + hi) / 2
        too_warm = _vapour_hpa(mid) - cfg.forcing.psychrometer_per_c * p_hpa * (t_c - mid) > vapour
        hi = np.where(too_warm, mid, hi)
        lo = np.where(too_warm, lo, mid)
    return (lo + hi) / 2


def equation_of_time_min(doy):
    """Minutes the real sun runs ahead of mean solar time on a day of the year, to about a minute."""
    b = 2 * math.pi * (doy - 81) / 364
    return 9.87 * math.sin(2 * b) - 7.53 * math.cos(b) - 1.5 * math.sin(b)


def _mean(a, b):
    """Mean of two arrays; where one is NaN the other stands alone."""
    return np.where(np.isnan(a), b, np.where(np.isnan(b), a, (a + b) / 2))


def snow_level_m(z0c, rh0c, t2m, ground_m, gamma, cfg):
    """Height where falling snow turns to rain: the wet-bulb zero level less a melting depth."""
    usable = np.isfinite(z0c) & (z0c > ground_m)
    # with no freezing level above the model's ground, take it from the temperature line through the 2 m value
    z0 = np.where(usable, z0c, ground_m + t2m / gamma)
    rh = np.where(np.isfinite(rh0c) & usable, rh0c, 100.0)
    tw0 = wet_bulb_c(0.0, rh, pressure_hpa(z0), cfg)
    return z0 + tw0 / (cfg.forcing.wet_bulb_lapse_c_per_km / 1000.0) - cfg.forcing.melt_depth_m


def air(prev, cur, ground_m, cfg):
    """The hour between two rows at each point: 2 m temperature, lapse rate in C per m, snow
    level and the 700 mb wind's u and v."""
    f = cfg.forcing
    t2m = _mean(prev.t2m_c, cur.t2m_c)
    gamma = (_mean(prev.t700_c, cur.t700_c) - _mean(prev.t500_c, cur.t500_c)) / (
        _mean(prev.z500_m, cur.z500_m) - _mean(prev.z700_m, cur.z700_m)
    )
    gamma = np.clip(gamma, f.lapse_min_c_per_km / 1000.0, f.lapse_max_c_per_km / 1000.0)
    snow_level = snow_level_m(
        _mean(prev.z0c_m, cur.z0c_m), _mean(prev.rh0c_pct, cur.rh0c_pct), t2m, ground_m, gamma, cfg
    )
    return t2m, gamma, snow_level, _mean(prev.u700_ms, cur.u700_ms), _mean(prev.v700_ms, cur.v700_ms)


def build_forcing(prev, cur, ground_m, lon_deg, cfg):
    """Forcing for the hour from prev.valid to cur.valid at each peak (first axis) and band."""
    f = cfg.forcing
    t2m, gamma, snow_level, u, v = air(prev, cur, ground_m, cfg)
    t_band = t2m[:, None] + gamma[:, None] * (ground_m[:, None] - BANDS_M[None, :])
    mean_solar = prev.valid + timedelta(hours=lon_deg / 15.0)
    solar = mean_solar + timedelta(minutes=equation_of_time_min(mean_solar.timetuple().tm_yday))

    def per_peak(a):
        return np.asarray(a, float)[:, None, None]

    return Forcing(
        t_c=t_band[:, :, None],
        precip_mm=per_peak(cur.precip_mm),
        snow_level_m=per_peak(snow_level),
        snow_level_sd_m=np.asarray(f.snow_level_sd_m),
        wind_ms=per_peak(np.hypot(u, v)),
        wind_from_deg=per_peak(np.degrees(np.arctan2(-u, -v)) % 360.0),
        cloud=per_peak(np.clip(_mean(prev.cloud_pct, cur.cloud_pct) / 100.0, 0, 1)),
        doy=solar.timetuple().tm_yday,
        hour=solar.hour + solar.minute / 60.0 + solar.second / 3600.0,
        sw_down=per_peak(np.maximum(_mean(prev.sw_wm2, cur.sw_wm2), 0)),
    )
