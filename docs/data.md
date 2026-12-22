# The data branch

The hourly job writes everything it produces to the `data` branch of this repository.
Every file is an unvalidated model run, not a forecast, and every JSON file says so in its
`notice` field. All times are UTC. Model hours are written `YYYY-MM-DDTHH:00Z`; `ran_at` in
the status file has the same form with minutes.

```
status.json                         last run per area
overview.json                       a few numbers for each area at its newest hour
points/<area>/<YYYY-MM-DD>.json     what HRRR said at each peak, one line per hour
out/<area>/<YYYY-MM-DD>/<HH>.json   the published record for one hour
out/<area>/latest.json              a copy of the newest hour record
days/<area>/<YYYY-MM-DD>.json       one local day of hour records, summed up
outlook/<area>/latest.json          the newest outlook: forecast hours and the days they fall in
outlook/<area>/<YYYY-MM-DD>/<HH>.json   outlooks kept for the record, by issue time
outlook/<area>/index.json           the issue times of the kept outlooks
ensemble/<area>/<YYYY-MM-DD>/<HH>.json   how far 20 runs with different weather agree at one hour
ensemble/<area>/latest.json         a copy of the newest of those
ensemble/<area>/outlook.json        the same for each day of the newest outlook
index/<area>/<YYYY-MM-DD>/<HH>.json     a model index from those 20 runs, kept for the record
index/<area>/latest.json            a copy of the newest of those
observations/summary.json           counts of field reports set beside the model
observations/report.md              the same counts as a page
state/<area>/<YYYY-MM-DD>.npz       model state at that day's 00:00Z
state/<area>/latest.json            which snapshot is newest, and which model made it
```

## points

The source of truth. Model state and hour records can be rebuilt from these files alone.

```json
{"schema": 1, "notice": "...", "area": "baldy", "peaks": ["baldy", "harwood"], "hours": {
"2026-11-01T03:00Z": {"cycle": "2026-11-01T02:00Z", "lead_h": 1, "t2m_c": [3.9, 5.1], "...": []}
}}
```

Each hour holds one value per peak, in `peaks` order, taken from the HRRR grid cell nearest
the peak (`src/socal_snow/data/hrrr_cells.json`). `cycle` and `lead_h` say which forecast it
came from; `lead_h` is 1 unless that cycle was missing or broken, in which case the next
older forecast that covers the hour is used. `lead_h` 0 marks an hour no forecast covered,
filled by interpolating between its neighbours with no precipitation. Only the hindcast
archive (the `hindcast` branch) has those.

| Field | Meaning |
| --- | --- |
| `t2m_c` | 2 m temperature at the cell, C |
| `z0c_m`, `rh0c_pct` | height of the freezing level (m above sea level) and humidity there. In cold air HRRR gives a height below the cell's own ground; the forcing then works the level out from the temperature instead |
| `t700_c`, `z700_m`, `t500_c`, `z500_m` | temperature and height at 700 and 500 mb |
| `u700_ms`, `v700_ms` | wind at 700 mb toward the east and toward the north, m/s. HRRR stores wind relative to its own grid, which is turned about 12.5 degrees here; these are already turned to true directions |
| `precip_mm` | precipitation in the hour ending at this time |
| `cloud_pct` | total cloud cover |
| `sw_wm2` | sunlight reaching flat ground, W/m2 |

Everything except `precip_mm` is the value at the hour itself.

## out

One record per area per hour, for the hour ending at `valid`. Records are never rewritten:
what was published stays as it was published, even if the model changes later.

| Key | Meaning |
| --- | --- |
| `schema` | 1 |
| `notice` | the not-a-forecast sentence |
| `area`, `valid` | which area, and the end of the hour |
| `model` | `socal_snowpack` commit, `socal_snow` version, `params` (a hash of the model's parameter file) and `ingest` (a hash of this package's code, config and tables). When any of them changes, the model state is rebuilt from the points archive |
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

## days

One file per area per local day, made from that day's hour records and nothing else. Local
days are cut at UTC-8 all winter, daylight time or not, so a day runs from 08:00Z to 08:00Z.
A day has 24 slots; slot 0 is the hour that starts at local midnight. `first_valid` is the
end of slot 0.

| Key | Meaning |
| --- | --- |
| `schema`, `notice`, `area`, `model` | as in an hour record; `model` is that of the day's last hour |
| `aspects`, `band_edges_m`, `index_scale`, `surface_names` | as in an hour record |
| `day`, `first_valid` | the local date, and the end of its first hour |
| `analysed`, `forecast` | how many slots hold a modelled hour, and how many a forecast one (0 in these files) |
| `complete` | true once the model has passed the day's last hour. A complete file is never rewritten |
| `peaks` | one entry per peak slug |

Each peak has:

- `surface`: 40 strings of 24 characters, one per zone: the surface class of each slot as a
  digit, or `-` where no hour was published.
- `storm`, `wind`, `wet`, `persistent`: per zone, the highest value of the day.
- `swe_mm`: per zone, at the day's last hour in the file. `has_terrain`: as in an hour record.
- `weather`: `precip_mm` (the day's total); `snow_mm` (five values, by band: the hours' snowfall
  added up); `rain_mm` (by band: each hour's precipitation split at its snow level, as the model
  splits it at the middle of the band, so the two do not add up to `precip_mm` to the last
  tenth); `snow_level_m` (`[lowest, highest]` over the hours with precipitation, null on a dry
  day); `t_min_c` and `t_max_c` (by band); `wind_mean_ms`, `wind_max_ms`; `wind_from_deg` (the
  mean direction, weighted by speed); `cloud_pct` (mean).

## outlook

After catching up, a run steps a copy of the model on through HRRR's forecast, as far as it
reaches: 48 hours from the 00, 06, 12 and 18Z cycles, 18 from the others, so an outlook holds
up to 48 hours and usually between 37 and 48. Those hours are not archived and do not touch
the model's state; the next run starts again from what was analysed. A forecast hour that
turns out as forecast is stepped exactly as the analysed hour will be.

`latest.json` is replaced by a run that is caught up and has a new modelled hour. A run still
working through a backlog makes none, and one whose forecast download fails leaves the old one
in place and says so in `status.json`, so `issued` can be older than the newest hour record.
The first outlook of at least 17 forecast hours issued in each 12 hours (00 to 12Z, 12 to 24Z)
is also kept under its issue time, and `index.json` lists those. Seventeen is what the newest
hourly cycle gives on its own; a shorter outlook had hours missing, and the next run makes it
again. `index.json` has no `model` of its own, since each kept outlook carries the one that
made it.

| Key | Meaning |
| --- | --- |
| `schema`, `notice`, `area`, `model` | as in an hour record |
| `issued` | the newest modelled hour; the forecast starts an hour after it |
| `season_start` | the hour the model's season began; there is no hour or day file from before it |
| `ran_at` | when the run was made |
| `hours` | how many forecast hours it holds; 0 when no forecast could be read |
| `aspects`, `band_edges_m`, `index_scale`, `surface_names` | as in an hour record |
| `levels` | the lines a page draws on the problem indices: `watch` (20, hand-set here), `elevated` (45) and `strong` (75), the model author's two. They are not danger ratings |
| `peaks` | per peak slug: `name`, `summit_ft` (the listed height) and `cells`, the number of steep terrain cells in each zone |
| `forecast` | `valid`, `cycle` and `lead_h`, one entry per forecast hour, and under `peaks` the weather the model was given: `t_c` and `snow_mm` (five values an hour, by band), `precip_mm`, `snow_level_m`, `wind_ms`, `wind_from_deg`, `cloud_pct`, `sw_wm2` |
| `days` | a summary like a day file's, without the heading keys, for each local day from that of `issued` to that of the last forecast hour. Modelled and forecast hours are mixed: `analysed` and `forecast` say how many of each, and the modelled ones come first |

## ensemble

Beside the published run the job steps 19 more, each given slightly different weather, and
writes how far they agree with it. The published run is member 0 of 20. A member's weather
differs in three ways, each the same at every peak, since a forecast that has the snow level
wrong has it wrong across the range:

- the snow level is moved by a draw with a spread of 150 m, and the air temperature with it
  at 6.5 C per km;
- the precipitation is multiplied by a factor whose log has a spread of 0.3, with a mean of 1;
- the wind speed is multiplied by a factor whose log has a spread of 0.2.

The draws depend on the hour alone and change slowly through a UTC day, so a run made again
gives the same members. In the forecast every spread is wider by `1 + lead / 48`, with the
lead in hours past `issued`. These numbers are judgement calls and are in `config.toml`
under `[ensemble]`. The agreement says how much the outputs move when the weather is wrong by
about that much. It does not say the model is right.

An hour file has `schema`, `notice`, `area`, `valid` and `model` as an hour record does, then
`since` (the first hour there is a file for), `members` (20), `confidence` (the percentages a page calls high and medium: 80 and 60) and,
per peak slug, five lists of 40 whole percentages, band-major like an hour record's zone lists:
`storm`, `wind`, `wet` and `persistent` give the share of members on the same concern level as
the published run, read from the index as it is published, and `surface` the share with the
same surface class. An hour file is never rewritten. The first run to publish these wrote
only its newest hour; there is none for the hours before it.

`outlook.json` goes with `outlook/<area>/latest.json` when its `issued`, `model` and `hours`
are the same. It has `members` and `confidence` as an hour file does. Under `days` it has, for each local day of that outlook, `day`, `lead_h` (how
far ahead the day's last hour is) and per peak the share of members whose highest level that
day, for each of the four problems, is the published run's.

The members themselves are not on this branch. The job keeps them in an Actions cache from
one run to the next; when that is lost, the next run steps the whole season again from
`points/` and publishes the same files.

## index

Each hour that gets an ensemble file also gets one of these. It is a record for checking the
model against, and no page reads it. Its `label` is "MODEL INDEX - simulated, not a forecast":
it is one number from a model nobody has checked in the field, and the 1 to 5 it uses is not
an avalanche centre's danger scale.

A file has `schema`, `notice`, `label`, `area`, `valid`, `model` and `members`, then per peak
slug one list of 40 whole numbers, band-major like an hour record's zone lists:

- In each of the 20 runs a zone's level is 1 plus the number of the lines 0.20, 0.45, 0.75 and
  1.00 its highest problem index has reached.
- The index is the level of the 16th run when the 20 are put in order, so disagreement between
  the runs moves it up.
- It does not read 1 where the published run has 15 mm or more of new snow water in the last
  48 hours, three or more hours of ridge wind at 15 m/s on dry snow in that time, rain on snow
  this hour, or a first hour above freezing within the last 24 after such a snowfall. It reads
  2 there.
- It is 0, meaning no index, where the runs a fifth of the way in from each end are two or
  more levels apart.

The settings are in `config.toml` under `[index]`. [index.md](index.md) sets this index beside
ten past winters' documented avalanches.

## observations

Counts only. The reports are the tapped answers of conditions reports on
[Kickstep Community](https://community.kickstep.londo.me/): the day, time of day, route, snow
line, surface, aspect, elevation and signs of instability. No name, note or photo is read, and
nothing about a single report is written anywhere. Every hourly run counts afresh from the
reports that are up, so one taken down there is out of the next count. Counts already published
stay in this branch's history.

A report belongs to the nearest peak within 2 km of its route's point, and is set beside the
hours published for the time of day it gives. Snow on the ground is any surface class but
`none`, on steep ground of the aspects the report gives.

| Field | Meaning |
| --- | --- |
| `reports`, `paired` | reports in the export, and those that could be placed on a peak with model hours |
| `unpaired` | reports not placed, by reason |
| `by_peak` | paired reports per peak |
| `surface` | reports naming a surface with an aspect and an elevation: how many, how many named a class the model showed in that zone, and the same per reported word |
| `snow_line` | `by_1000_ft`: the lower edge of the model's lowest band with snow on the ground less the reported line, counted in steps of 1,000 ft (the key is the step's lower end); `scored` is their total. `model_at_or_below`: reports where the model had snow down to the lowest ground it judges. `model_no_snow`: a line was reported and the model had no snow. `no_snow`: reports of no snow that gave an elevation, how many times the model had none at or below it, and `no_elevation` for those that gave none |
| `signs` | reports where a sign of instability was seen, and where none was, by the model's highest concern level in the zones named |
| `unknown_words` | surface words the comparison has no class for |
| `made` | when the counts last changed |

## status.json

Per area: `ran_at`, `last_valid`, `lag_h` (hours between the two), `stale` (true when the
newest modelled hour is more than 6 hours old, or the season has started and there is none),
`hours_added` by the last run, `outlook_h` (the forecast hours in the outlook that run
published or kept, null if it did neither), `model`, and `error` (null, or what stopped the
last run).

One run covers every area, from one download of each HRRR hour. An area that fails writes its
status first and the others carry on; one whose packaged tables cannot be read is skipped, and
its status is left as the last run that reached it wrote it. The run exits non-zero when any area failed, or is stale
and added nothing, so the scheduled job shows red instead of falling behind unnoticed.

## overview.json

Written at the end of every run from the hour records already published, for a page that lists
the areas. It has `ran_at`, `levels` as in the outlook, and under `areas` one entry per
configured area, in the order of `config.toml`. An area with no hours yet has `"valid": null`
and nothing else. An area whose run failed keeps the entry of its newest published hour, so
`valid` says how old it is.

```json
{"valid": "2026-12-11T02:00Z",
 "new_snow_mm": 12.4,
 "storm": {"ended": "2026-12-09T11:00Z", "snow_level_m": 1830},
 "low": {"night_of": "2026-12-09", "t_c": -4.1},
 "wind": {"speed_ms": 11.2, "from_deg": 250},
 "ice": [12, 160],
 "concerns": [{"problem": "wind", "level": 2, "peak": "throop"}],
 "peaks": {"throop": {"level": 2, "ice": [3, 24]}}}
```

Only zones with steep terrain are counted.

| Key | What it holds |
| --- | --- |
| `new_snow_mm` | snow water over the 72 hours to `valid` at each peak's highest steep band; the largest of the peaks |
| `storm` | the newest storm in the last 14 days, or null: hours with at least 0.1 mm at one peak, joined across fewer than 12 dry hours, adding up to 5 mm or more. Of the peaks' storms it is the one that ended last. `ended` is its last wet hour and `snow_level_m` the mean snow level at that peak, weighted by precipitation, to 10 m |
| `low` | the lowest temperature at the 2,600 to 2,900 m band over the peaks, from 18:00 to 09:00 local standard time, and the local day that night began. Tonight is used once `valid` is past 04:00; before that, the last finished night. Null when none of that night's hours are published |
| `wind` | the newest hour at the peak where it is strongest |
| `ice` | zones whose surface reads ice at `valid`, and the zones counted |
| `concerns` | up to two problems at "watch" or above at `valid`, highest index first, each with the peak it is highest on. `level` is 0 to 3: none noted, watch, elevated, strong signal |
| `peaks` | per peak, its highest `level` over the four problems and its own `ice` pair |

## The hindcast-avy branch

The `hindcast-avy` branch holds `points/` files in the same format for forecast zones outside
Southern California, the ones whose published danger ratings the experimental danger model on the
`snowrose-avy` branch learns from. There the "area" is a forecast zone and the "peaks" are the points
listed for it in `src/socal_snow/avy/zones.toml`. The ratings themselves are not in this repository.

## The hindcast branch's snow cover

The `hindcast` branch holds the same `points/` files for ten past winters, and beside them what
the Sentinel-2 satellites saw on each zone:

```
snowcover/<area>/<winter>.json      one file per area and winter; the winter is the year it starts in
```

```json
{"notice": "...", "source": "Contains modified Copernicus Sentinel data 2022-2023, processed by ESA.",
 "area": "baldy", "winter": 2022, "slugs": ["baldy"], "cells": [[[0, 12, 40]]],
 "scenes": [{"id": "S2A_11SMT_20230222_0_L2A", "time": "2023-02-22T18:44Z", "tile": "11SMT",
             "valid": [[[0, 9, 31]]], "snow": [[[0, 9, 30]]], "index": [[[0, 8, 27]]], "offset": 0}]}
```

`cells`, `valid`, `snow` and `index` are indexed peak, elevation band, aspect, in the order of
`slugs`, the model's five bands and N, NE, E, SE, S, SW, W, NW; the arrays above are cut short.
`cells` is how many steep terrain cells the zone has. For each scene, `valid` is how many of them
the scene's classification called snow or clear ground; the rest were cloud, shadow, missing or
unclassified. An array of nothing but zeros is stored as `null`. Scenes run from 1 November to
30 June.

A day can be there more than once. A peak near the edge of a tile is on two tiles, and scenes
ESA has processed again are listed again, under an id ending `_1_L2A`, `_2_L2A` and so on.

Snow is counted two ways among the valid cells, because the two disagree where snow is thin or
patchy:

- `snow`: cells the scene classification calls snow or ice. It usually sees more snow than the
  index does, most of all on patchy slopes in spring; on shaded slopes in early winter it can
  see less.
- `index`: cells where the normalised difference snow index, (green - infrared) / (green +
  infrared) from bands 3 and 11 at 20 m, is 0.4 or more and green reflectance is 0.1 or more.
  That is the usual test for a pixel at least about half covered.

`offset` is what was added to the band values before the index was worked out. Since January
2022 ESA adds 1000 to every band value. The catalogue's copies mostly have it taken off again,
but its flag for that is wrong on some scenes. A scene older than the change, or one the
catalogue says is corrected, is used as it is. For the rest the ground around every area the
scene reaches is looked at, and the darkest hundredth of each decides: shadow and snow are near
zero in one band or the other, so that floor sits near 0 without the offset and near 1000 with
it. A floor under 850 around any one area means the values are used as they are. A floor of 950
or more around every area, with at least half the ground clear, means 1000 is taken off.

A scene with no index says why in `no_index`: `"bands"` when its band files were not in the
bucket, `"offset"` when the floors fell between the two or too little ground showed.

These are observations, not model output, but neither test is ground truth: snow under trees
reads as vegetation, and bright cloud and snow are sometimes confused.

## level

Written by `socal-snow avy-run` into a folder of its own, not to the `data` branch.

```
level/<area>/latest.json       the newest level for the last seven days, today and tomorrow
level/<area>/<YYYY-MM-DD>.json the first one written on that day, kept as it was
level/<area>/<YYYY-MM-DD>-ahead.json   the first one to reach the end of that day, written the day before
```

A day here runs from `day_start_h` (07:00) local standard time to the same hour the next day, and
is named for the date it starts on. Tomorrow is there only when the forecast holds all of it.

| Key | Meaning |
| --- | --- |
| `issued`, `newest` | when it was worked out, and the newest hour HRRR itself had news of |
| `today` | the day under way when it was issued |
| `heights_m` | the height each treeline band stands for |
| `model` | what the model learned from, a hash of what it was trained on, and of this package |
| `days[].forecast_h` | how many of the day's 24 hours are forecast |

Each day has an entry per band with `storm` (the storm rule) and `model`, each a `level` from 1 to
5, or 0 with `why`: `bare` for under 10 mm of snow water on the ground, a `spread` too wide to name one, or `old` weather. `low` and
`high` are the levels a fifth of the way in from each end of the members. `problems` are the kinds
the model names (`storm`, `wind`, `wet`), and `behind` the totals it read, for that day unless the
name says two or three, in mm of water, degrees C and m/s. How levels are made and how they did on
ten winters is in [avy-socal.md](avy-socal.md).
