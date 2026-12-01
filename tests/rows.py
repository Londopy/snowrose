"""Archive rows with plain default weather, for tests."""
from datetime import timedelta

import numpy as np

from socal_snow.points import SOURCES, Row

# 6.5 C/km between 700 and 500 mb
DEFAULTS = dict(
    t2m_c=0.0,
    z0c_m=2600.0,
    rh0c_pct=100.0,
    t700_c=-2.0,
    z700_m=3100.0,
    t500_c=-18.9,
    z500_m=5700.0,
    u700_ms=0.0,
    v700_ms=0.0,
    precip_mm=0.0,
    cloud_pct=0.0,
    sw_wm2=0.0,
)


def row(valid, n=1, **kw):
    values = {**DEFAULTS, **kw}
    assert set(values) == set(SOURCES)
    return Row(valid, valid - timedelta(hours=1), 1, **{k: np.full(n, float(v)) for k, v in values.items()})
