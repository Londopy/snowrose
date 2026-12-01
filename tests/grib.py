"""Small GRIB2 messages and a fake HRRR bucket for tests."""

import dataclasses

import eccodes
import numpy as np

from socal_snow import config, hrrr

NJ, NI = 3, 4
N = NJ * NI
MISSING = 9999.0
BASE = "https://example.test"


def fake_config(grid=(NJ, NI)):
    """The packaged config pointed at the fake bucket, with the small test grid."""
    cfg = config.load_config()
    return dataclasses.replace(cfg, hrrr=dataclasses.replace(cfg.hrrr, base_url=BASE, grid=list(grid)))



def message(values, nj=NJ, ni=NI):
    """A GRIB2 message on a 0.1-degree grid from 34.0N 242.0E; rows run south to north."""
    h = eccodes.codes_grib_new_from_samples("regular_ll_sfc_grib2")
    for key, v in (
        ("Ni", ni),
        ("Nj", nj),
        ("jScansPositively", 1),
        ("latitudeOfFirstGridPointInDegrees", 34.0),
        ("latitudeOfLastGridPointInDegrees", 34.0 + 0.1 * (nj - 1)),
        ("longitudeOfFirstGridPointInDegrees", 242.0),
        ("longitudeOfLastGridPointInDegrees", 242.0 + 0.1 * (ni - 1)),
        ("iDirectionIncrementInDegrees", 0.1),
        ("jDirectionIncrementInDegrees", 0.1),
        ("bitmapPresent", 1),
        ("missingValue", MISSING),
    ):
        eccodes.codes_set(h, key, v)
    v = np.asarray(values, dtype=float)
    eccodes.codes_set_values(h, np.where(np.isnan(v), MISSING, v))
    msg = eccodes.codes_get_message(h)
    eccodes.codes_release(h)
    return msg


def hrrr_file(fields, date="2026120104"):
    """GRIB bytes and idx text for a list of (name, level, period, values)."""
    body, lines = b"", []
    for n, (name, level, period, values) in enumerate(fields, 1):
        lines.append(f"{n}:{len(body)}:d={date}:{name}:{level}:{period}:")
        body += message(values)
    return body, "\n".join(lines) + "\n"


class FakeHttp:
    """Serves whole files and byte ranges from a dict of url to bytes; anything else is not published."""

    def __init__(self):
        self.files = {}
        self.requests = []

    def add(self, url, fields):
        body, idx = hrrr_file(fields)
        self.files[url] = body
        self.files[url + ".idx"] = idx.encode()

    def get(self, url, start=None, end=None):
        self.requests.append((url, start, end))
        if url not in self.files:
            raise hrrr.NotPublished(url)
        body = self.files[url]
        return body if start is None else body[start : None if end is None else end + 1]
