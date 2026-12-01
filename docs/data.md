# The data branch

The hourly job writes everything it produces to the `data` branch of this repository.
Every file is an unvalidated model run, not a forecast, and each published record says so
in its `notice` field. All times are UTC, written `YYYY-MM-DDTHH:00Z`.

```
status.json                         last run per area
points/<area>/<YYYY-MM-DD>.json     what HRRR said at each peak, one line per hour
out/<area>/<YYYY-MM-DD>/<HH>.json   the published record for one hour
out/<area>/latest.json              a copy of the newest hour record
state/<area>/<YYYY-MM-DD>.npz       model state at that day's 00:00Z
state/<area>/latest.json            which snapshot is newest, and which model made it
```

## points

The source of truth. Model state and hour records can be rebuilt from these files alone.

```json
{"schema": 1, "area": "baldy", "peaks": ["baldy", "harwood"], "hours": {
"2026-11-01T03:00Z": {"cycle": "2026-11-01T02:00Z", "lead_h": 1, "t2m_c": [3.9, 5.1], "...": []}
}}
```

Each hour holds one value per peak, in `peaks` order, taken from the HRRR grid cell nearest
the peak (`src/socal_snow/data/hrrr_cells.json`). `cycle` and `lead_h` say which forecast it
came from; `lead_h` is 1 unless that cycle was missing.

| Field | Meaning |
| --- | --- |
| `t2m_c` | 2 m temperature at the cell, C |
| `z0c_m`, `rh0c_pct` | height of the freezing level (m above sea level) and humidity there; null when there is no freezing level above the model's ground |
| `t700_c`, `z700_m`, `t500_c`, `z500_m` | temperature and height at 700 and 500 mb |
| `u700_ms`, `v700_ms` | wind at 700 mb, m/s |
| `precip_mm` | precipitation in the hour ending at this time |
| `cloud_pct` | total cloud cover |
| `sw_wm2` | sunlight reaching flat ground, W/m2 |

The first five and the last three are instantaneous values at the hour.

## out

One record per area per hour, for the hour ending at `valid`. Records are never rewritten:
what was published stays as it was published, even if the model changes later.

| Key | Meaning |
| --- | --- |
| `schema` | 1 |
| `notice` | the not-a-forecast sentence |
| `area`, `valid` | which area, and the end of the hour |
| `model` | `socal_snowpack` commit, `socal_snow` version, and a hash of the model parameters |
| `source` | `model` ("HRRR"), `cycle`, `lead_h` |
| `aspects` | the 8 aspect names, N first, clockwise |
| `band_edges_m` | the 6 edges of the 5 elevation bands |
| `index_scale` | 100: problem indices are stored times 100 |
| `surface_names` | names for the `surface` class numbers |
| `peaks` | one entry per peak slug |

Each peak has:

- `weather`: what the model was given for the hour. `t_c` has one value per band, lowest first.
  Then `precip_mm`, `snow_level_m`, `wind_ms`, `wind_from_deg`, `cloud_pct`, `sw_wm2`.
- Zone lists of 40 values, band by band from the lowest, 8 aspects each (index = band * 8 + aspect):
  - `has_terrain`: 1 where the peak has steep ground (30 degrees or more) in that zone. Ignore the
    other lists where this is 0.
  - `storm`, `wind`, `wet`, `persistent`: the model's problem indices times 100. 45 is the model
    author's "elevated" line and 75 "high". They are not danger ratings.
  - `surface`: the surface class, an index into `surface_names`.
  - `swe_mm`: snow water on the ground. `snow_mm`: snowfall in the hour, in mm of water.

## status.json

Per area: `ran_at`, `last_valid`, `lag_h` (hours between the two), `stale` (true when the
newest modelled hour is more than 6 hours old, or there is none), `hours_added` by the last
run, and `model`.
