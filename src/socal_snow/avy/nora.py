"""MET Norway's NORA3 hindcast at the points of Norway's regions, kept as one file per region and month."""

import calendar
import os
import time
from dataclasses import dataclass, fields
from datetime import datetime, timezone

import numpy as np

from ..files import replacing
from . import dap

HOUR_S = 3600
AIR = (
    "air_temperature_2m",
    "relative_humidity_2m",
    "precipitation_amount_hourly",
    "low_type_cloud_area_fraction",
    "medium_type_cloud_area_fraction",
    "high_type_cloud_area_fraction",
)
WIND = ("wind_speed", "wind_direction")


@dataclass(frozen=True)
class Weather:
    """Hourly values, (hours, points). The precipitation is of the hour ending at time."""

    time: np.ndarray  # seconds since 1970, UTC
    t2m_c: np.ndarray
    rh_pct: np.ndarray
    precip_mm: np.ndarray
    cloud: np.ndarray  # 0 to 1
    wind_ms: np.ndarray  # at wind_height_m above the model's ground
    wind_from_deg: np.ndarray


def month_times(year, month):
    start = datetime(year, month, 1, tzinfo=timezone.utc).timestamp()
    return start + HOUR_S * np.arange(24 * calendar.monthrange(year, month)[1])


def _url(template, year, month):
    return template.format(month=f"{year}{month:02d}")


def _columns(http, url, names, level, cells, times, pause, extra=None):
    """Each variable at each cell for the whole month, unpacked, as (hours, points)."""
    packing = dap.packing(http, url, names)
    hours = (0, len(times) - 1)
    columns = {name: [] for name in names}
    for row, column in cells:
        windows = {"time": (hours,), **(extra or {}), **{name: (hours, level, row, column) for name in names}}
        got = dap.read(http, url, windows, plain=("time", *(extra or {})))
        if not np.array_equal(got["time"], times):
            raise OSError(f"{url}: its hours are not the month's")
        for name in names:
            columns[name].append(dap.unpack(got[name][:, 0, 0, 0], *packing[name]))
        pause()
    return got, {name: np.stack(c, axis=1) for name, c in columns.items()}


def fetch_month(http, year, month, cells, cfg, sleep=time.sleep):
    """A month of weather at (row, column) cells."""
    n = cfg.norway
    times = month_times(year, month)

    def pause():
        sleep(n.pause_s)

    _, air = _columns(http, _url(n.air_url, year, month), AIR, 0, cells, times, pause)
    url = _url(n.wind_url, year, month)
    got, wind = _columns(http, url, WIND, n.wind_level, cells, times, pause, extra={"height": (n.wind_level,)})
    if got["height"][0] != n.wind_height_m:
        raise OSError(f"{url}: level {n.wind_level} is {got['height'][0]:.0f} m up, not {n.wind_height_m:.0f}")
    low, middle, high = (np.clip(air[name], 0, 1) for name in AIR[3:])
    return Weather(
        time=times,
        t2m_c=air["air_temperature_2m"] - 273.15,
        rh_pct=np.clip(100 * air["relative_humidity_2m"], 0, 100),
        precip_mm=np.maximum(air["precipitation_amount_hourly"], 0),
        cloud=1 - (1 - low) * (1 - middle) * (1 - high),
        wind_ms=wind["wind_speed"],
        wind_from_deg=wind["wind_direction"] % 360,
    )


def month_path(folder, slug, year, month):
    return os.path.join(str(folder), slug, f"{year}{month:02d}.npz")


def save(path, weather, cells):
    with replacing(path, "wb") as f:
        np.savez_compressed(f, cells=np.array(cells), **{k.name: getattr(weather, k.name) for k in fields(Weather)})


def load(path, cells):
    with np.load(path, allow_pickle=False) as f:
        if not np.array_equal(f["cells"], np.array(cells)):
            raise ValueError(f"{path} was made for other points; delete it and archive the month again")
        return Weather(**{k.name: f[k.name] for k in fields(Weather)})


def winter_months(winter):
    return [(winter, 11), (winter, 12), *((winter + 1, m) for m in (1, 2, 3, 4))]
