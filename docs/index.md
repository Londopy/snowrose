# The danger index on ten winters

> **Experimental model run. Not validated against field observations. Not an avalanche forecast.**
>
> **MODEL INDEX - simulated, not a forecast**

On 7 avalanche incidents the index is behind the storm baseline: 7 hits with skill +0.20, against 6 with +0.59. That is too few to rely on either way. The index is not shown on any page.

## What the index is

- The model is run 20 times with slightly different weather. In each run a zone's level is 1 to 5, from its highest problem index against the lines 0.2, 0.45, 0.75, 1.0.
- The index is the level of the run 80% of the way up, so runs that disagree push it up and never down.
- It may not read 1 with 15 mm of new snow water at the band in the last 48 hours, with 3 or more hours of ridge wind at 15 m/s on dry snow in that time, during rain on snow, or in the 24 hours from the first hour above freezing after such a snowfall. It reads 2 then.
- When the runs a fifth of the way in from each end are 2 or more levels apart there is no index, written 0.
- Here a day is flagged on a peak when any steep zone reaches 3 in any hour of the local day. Hits, chance and skill are worked out as in the [hindcast report](hindcast.md): an incident is a hit when its peak is flagged within 1 day of its date, and skill is hits less the hits random snowy dates would score, per incident.
- The storm baseline flags a peak and band when 30 mm of snow water falls within 2 days, that day and the next 2.
- No setting was changed after seeing these results. Model: socal_snowpack 204ff71372ec, socal_snow 0.1.0, params b92c093f9cfb, ingest 73e8900b090e.

## Skill against the baseline

| method | incidents | hits | expected by chance | skill |
|---|---|---|---|---|
| index | 7 | 7 | 5.6 | +0.20 |
| storm baseline | 7 | 6 | 1.8 | +0.59 |

## Incidents

| incident | date | index | highest index around it | chance | baseline |
|---|---|---|---|---|---|
| 2017-01-26-baldy-bowl | 2017-01-26 | hit | 5 | 78% | hit |
| 2020-04-24-san-jacinto-north-face | 2020-04-24 | hit | 3 | 73% | miss |
| 2021-03-13-baldy-bowl | 2021-03-13 | hit | 4 | 78% | hit |
| 2023-02-26-san-jacinto-north-face | 2023-02-26 | hit | 5 | 73% | hit |
| 2023-03-01-baldy-road-movie-slope | 2023-03-01 | hit | 5 | 84% | hit |
| 2023-03-02-baldy-road-bowling-alley | 2023-03-02 | hit | 5 | 84% | hit |
| 2024-02-06-baldy-area-avalanche-reports | 2024-02-06 | hit | 5 | 92% | hit |

## Misses

The index flagged every incident it was tested on.

## Each winter

Flagged peak-days, and the share of zone-days on steep ground whose highest index that day was each level. A zone-day counts as no index only when every hour of it had none.

| winter | peak-days | index flagged | baseline flagged | no index all day | 1 | 2 | 3 | 4 | 5 | problems |
|---|---|---|---|---|---|---|---|---|---|---|
| 2016-17 | 6120 | 3457 | 867 | 0% | 47% | 29% | 14% | 4% | 7% | - |
| 2017-18 | 6120 | 769 | 223 | 0% | 81% | 16% | 1% | 1% | 1% | - |
| 2018-19 | 6120 | 3263 | 1052 | 0% | 47% | 28% | 13% | 4% | 7% | - |
| 2019-20 | 6154 | 3416 | 1057 | 0% | 48% | 27% | 13% | 5% | 7% | - |
| 2020-21 | 6120 | 1582 | 578 | 0% | 73% | 15% | 6% | 4% | 2% | - |
| 2021-22 | 6120 | 2520 | 549 | 0% | 63% | 23% | 7% | 3% | 5% | - |
| 2022-23 | 6120 | 3273 | 1547 | 0% | 33% | 33% | 12% | 6% | 15% | - |
| 2023-24 | 6154 | 2402 | 692 | 0% | 54% | 28% | 9% | 4% | 5% | - |
| 2024-25 | 6120 | 1322 | 375 | 0% | 74% | 17% | 4% | 2% | 3% | - |
| 2025-26 | 6120 | 2844 | 719 | 0% | 60% | 23% | 9% | 3% | 5% | - |

## Not tested

- 2005-02-baldy-bowl-slab (2005-02-26): before November 2016, when usable HRRR weather starts. A large slab avalanche in Baldy Bowl in February 2005, known from a photo dated 26 February; the day it released is not recorded.
- 2008-01-25-mountain-high (2008-01-25): before November 2016, when usable HRRR weather starts. Fatal avalanches in Sawmill Canyon and Government Canyon outside the Mountain High ski area, after a cold storm on a hard melt-freeze crust.
- Ice falls are not an avalanche index's to catch; the [hindcast report](hindcast.md) scores them on the surface.
- The model cannot see cornices, gully cross-loading, rockfall, or a weak layer it failed to form. A hit does not mean it understood why a slope failed.
