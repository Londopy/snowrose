"""Daily tables with plain default weather, for tests."""
from datetime import date, timedelta

COLUMNS = (
    "date,band,height_m,hours,filled_h,snow_mm,rain_mm,t_min_c,t_max_c,t_mean_c,thaw_h,"
    "wind_mean_ms,wind_max_ms,wind_u_ms,wind_v_ms,cloud,sw_wm2"
).split(",")
DEFAULTS = dict(
    height_m=2500, hours=24, filled_h=0, snow_mm=0.0, rain_mm=0.0, t_min_c=-5.0, t_max_c=-1.0, t_mean_c=-3.0,
    thaw_h=0, wind_mean_ms=8.0, wind_max_ms=12.0, wind_u_ms=6.0, wind_v_ms=2.0, cloud=0.5, sw_wm2=100.0,
)


def table(start, days, bands=("below",)):
    """CSV text of consecutive days from start; days is a list of {column: value} over the defaults, or None to leave one out."""
    lines = [",".join(COLUMNS)]
    for k, kw in enumerate(days):
        if kw is None:
            continue
        assert set(kw) <= set(DEFAULTS)
        day = (date.fromisoformat(start) + timedelta(days=k)).isoformat()
        for band in bands:
            values = {"date": day, "band": band, **DEFAULTS, **kw}
            lines.append(",".join(str(values[c]) for c in COLUMNS))
    return "\n".join(lines) + "\n"


def snow(*mm):
    return [{"snow_mm": float(v)} for v in mm]
