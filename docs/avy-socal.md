# An avalanche level for Southern California, tried on ten winters

> **Experimental model run. Not validated against field observations. Not an avalanche forecast.**

On 7 avalanches the model trained in Norway is behind the storm rule: 4 caught with skill +0.28, against 6 with +0.60. That is too few to rank them by.

Nobody publishes avalanche danger ratings for these mountains, so there is nothing to check an ordinary day's level against. Only the days with a recorded avalanche can be checked, and most avalanches here are never recorded.

## How a level is made

- The storm rule comes first, because nothing tried so far has done better here. 30 mm of snow water in 2 days flags that day and the next 2. A quiet day and a flagged one get the pair of levels that fits Norway's published above treeline ratings best: below treeline 2 and 3; near treeline 2 and 3; above treeline 2 and 3. It never says 1.
- A first run fitted a pair to each band, and showed 4 below treeline when it showed 3 above. Norway's lower ratings only exist on days the danger reached that low, so they run high. The change to one pair came after seeing that run; it caught the same avalanches.
- The model beside it learned from Norway's published ratings and weather, not from here. See the credits in the README.
- Each is worked out 20 times with slightly different weather. The level shown is the one 80% of the way up, so doubt raises it. When the levels a fifth of the way in from each end are 2 or more apart there is none.
- It may not read 1 with 15 mm of new snow water in 48 hours, with rain, with wind of 15 m/s and snow in the last week, or on the first day above freezing after such a snowfall.
- Bare ground has no level. Snow on the ground is what fell less 1.2 mm for each degree of the day's mean above freezing; under 10 mm is bare. The melt was set on satellite pictures, as the fastest that keeps snow on at least 95% of the looks where shaded slopes had it, so it errs toward showing a level on bare ground.
- Levels are for a whole area and treeline band. Areas that are forested to the top have only the lowest band.
- The model's misses had been looked at before the rules on this page were written. Nothing was changed to turn them into hits.

## Against the avalanches on record

An avalanche is caught when any band in its area shows 3 or more within 1 day of its date. Skill is the share caught less the share the same looks would catch on other dates.

| method | avalanches | caught | expected, dates with snow | skill | expected, any date | skill |
|---|---|---|---|---|---|---|
| storm rule, the weather as archived | 7 | 6 | 1.7 | +0.61 | 1.4 | +0.66 |
| storm rule, as shown | 7 | 6 | 1.8 | +0.60 | 1.5 | +0.65 |
| model, the weather as archived | 7 | 4 | 1.8 | +0.31 | 1.5 | +0.36 |
| model, as shown | 7 | 4 | 2.0 | +0.28 | 1.6 | +0.34 |

| avalanche | storm rule | model | the storm rule showed | the model showed |
|---|---|---|---|---|
| 2017-01-26-baldy-bowl | hit | miss | below treeline 3, 3, 2; near treeline 3, 3, 2; above treeline 3, 3, 2 | below treeline 2, 2, 2; near treeline 2, 2, 2; above treeline 2, 2, 2 |
| 2020-04-24-san-jacinto-north-face | miss | miss | below treeline 2, 2, 2 | below treeline 2, 2, 2 |
| 2021-03-13-baldy-bowl | hit | miss | below treeline 3, 3, 2; near treeline 3, 3, 2; above treeline 3, 3, 2 | below treeline 2, 2, 2; near treeline 2, 2, 2; above treeline 2, 2, 2 |
| 2023-02-26-san-jacinto-north-face | hit | hit | below treeline 3, 3, 3 | below treeline 3, 3, 2 |
| 2023-03-01-baldy-road-movie-slope | hit | hit | below treeline 3, 3, 3; near treeline 3, 3, 3; above treeline 3, 3, 3 | below treeline 3, 3, 2; near treeline 3, 3, 2; above treeline 3, 3, 2 |
| 2023-03-02-baldy-road-bowling-alley | hit | hit | below treeline 3, 3, 3; near treeline 3, 3, 3; above treeline 3, 3, 3 | below treeline 3, 2, 2; near treeline 3, 2, 2; above treeline 3, 2, 2 |
| 2024-02-06-baldy-area-avalanche-reports | hit | hit | below treeline 3, 3, 3, 3, 3, 3, 3; near treeline 3, 3, 3, 3, 3, 3, 3; above treeline 3, 3, 3, 3, 3, 3, 3 | below treeline 2, 3, 3, 3, 3, 3, 2; near treeline 2, 3, 3, 3, 3, 3, 2; above treeline 2, 3, 3, 3, 3, 3, 2 |

Levels run over the days each avalanche was looked for on, a day either side of its date and more where the date is loose.

- 2005-02-baldy-bowl-slab was not tested: before November 2016, when usable HRRR weather starts.
- 2008-01-25-mountain-high was not tested: before November 2016, when usable HRRR weather starts.

## The storm rule, day by day

| | band-days | 1 | 2 | 3 | 4 | 5 | bare ground | too far apart |
|---|---|---|---|---|---|---|---|---|
| all | 23036 | 0% | 57% | 13% | 0% | 0% | 30% | 0% |
| baldy | 5316 | 0% | 61% | 14% | 0% | 0% | 25% | 0% |
| cucamonga | 5316 | 0% | 51% | 13% | 0% | 0% | 35% | 0% |
| wrightwood | 1772 | 0% | 52% | 12% | 0% | 0% | 36% | 0% |
| crest | 1772 | 0% | 52% | 14% | 0% | 0% | 34% | 0% |
| gorgonio | 5316 | 0% | 64% | 14% | 0% | 0% | 22% | 0% |
| bigbear | 1772 | 0% | 47% | 7% | 0% | 0% | 46% | 0% |
| jacinto | 1772 | 0% | 56% | 13% | 0% | 0% | 30% | 0% |
| 2016-17 | 2301 | 0% | 65% | 14% | 0% | 0% | 21% | 0% |
| 2017-18 | 2301 | 0% | 27% | 3% | 0% | 0% | 70% | 0% |
| 2018-19 | 2301 | 0% | 66% | 17% | 0% | 0% | 17% | 0% |
| 2019-20 | 2314 | 0% | 68% | 19% | 0% | 0% | 12% | 0% |
| 2020-21 | 2301 | 0% | 54% | 10% | 0% | 0% | 36% | 0% |
| 2021-22 | 2301 | 0% | 65% | 10% | 0% | 0% | 25% | 0% |
| 2022-23 | 2301 | 0% | 71% | 27% | 0% | 0% | 3% | 0% |
| 2023-24 | 2314 | 0% | 56% | 12% | 0% | 0% | 31% | 0% |
| 2024-25 | 2301 | 0% | 39% | 7% | 0% | 0% | 53% | 0% |
| 2025-26 | 2301 | 0% | 56% | 12% | 0% | 0% | 32% | 0% |

## The model, day by day

| | band-days | 1 | 2 | 3 | 4 | 5 | bare ground | too far apart |
|---|---|---|---|---|---|---|---|---|
| all | 23036 | 5% | 55% | 10% | 0% | 0% | 30% | 0% |
| baldy | 5316 | 6% | 58% | 11% | 0% | 0% | 25% | 0% |
| cucamonga | 5316 | 3% | 51% | 10% | 0% | 0% | 35% | 0% |
| wrightwood | 1772 | 3% | 52% | 9% | 0% | 0% | 36% | 0% |
| crest | 1772 | 3% | 53% | 10% | 0% | 0% | 34% | 0% |
| gorgonio | 5316 | 8% | 59% | 11% | 0% | 0% | 22% | 0% |
| bigbear | 1772 | 3% | 44% | 7% | 0% | 0% | 46% | 0% |
| jacinto | 1772 | 6% | 54% | 10% | 0% | 0% | 30% | 0% |
| 2016-17 | 2301 | 2% | 65% | 11% | 0% | 0% | 21% | 0% |
| 2017-18 | 2301 | 2% | 25% | 3% | 0% | 0% | 70% | 0% |
| 2018-19 | 2301 | 4% | 64% | 14% | 0% | 0% | 17% | 0% |
| 2019-20 | 2314 | 7% | 69% | 12% | 0% | 0% | 12% | 0% |
| 2020-21 | 2301 | 7% | 50% | 7% | 0% | 0% | 36% | 0% |
| 2021-22 | 2301 | 11% | 52% | 11% | 0% | 0% | 25% | 0% |
| 2022-23 | 2301 | 10% | 69% | 18% | 0% | 0% | 3% | 0% |
| 2023-24 | 2314 | 1% | 57% | 11% | 0% | 0% | 31% | 0% |
| 2024-25 | 2301 | 2% | 38% | 6% | 0% | 0% | 53% | 0% |
| 2025-26 | 2301 | 3% | 55% | 10% | 0% | 0% | 32% | 0% |

## Snow on the ground against the satellite

| way of telling snow | looks with snow | had snow here too | bare looks | bare here too |
|---|---|---|---|---|
| classification | 3513 | 96% | 363 | 99% |
| index | 3273 | 98% | 317 | 99% |

Contains modified Copernicus Sentinel data 2016-2026, processed by ESA.
