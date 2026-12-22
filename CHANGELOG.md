# Changelog

All notable changes to socal-snow are listed here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- Hourly HRRR ingest for the Baldy area: weather at each peak is archived, turned into forcing
  for the socal-snowpack-sim hourly model, and the model's output is written as labelled JSON.
- All seven areas configured, with their zone and HRRR cell tables.
- The hourly run covers every area from one download of each HRRR hour. An area that fails is
  reported and the others carry on.
- `overview.json` on the `data` branch: new snow, the last storm's snow level, the overnight low,
  ridge wind, ice and the highest concerns for each area.
- An archive of HRRR values at every peak for the ten winters from 2016-17, on the `hindcast` branch.
- A hindcast report that replays those winters and sets the model's flags beside documented
  avalanches and falls on ice, with a storm-total rule as the baseline to beat.
- An archive of what Sentinel-2 saw on every zone over those winters, on the `hindcast` branch:
  snow and clear cells per scene, by the scene classification and by a snow index.
- A snow-cover report that sets the model's melt-out by aspect beside those scenes.
- An outlook from each caught-up run: the model stepped on through HRRR's forecast, up to 48
  hours, and a summary of each local day.
- Snowrose, a peak page in `site/` that reads those files: surface by aspect and band, today's freeze and
  thaw, concern levels with the numbers behind them, the next two days, the last 14, and an
  archive of past hours, published to https://londo.me/snowrose/ once its tests pass.
- Snowrose opens on an overview of the seven areas and has a page for each of the 34 peaks.
  Links to a Baldy-area peak or to a past hour open as before.
- An ensemble beside each hourly run: 19 more runs with slightly different weather, and files on
  the `data` branch saying how far they agree with the published one.
- Snowrose says how far the runs agree, in words, beside each concern level and each day ahead.
- A model index from the ensemble, logged each hour on the `data` branch for the record and shown
  on no page, and a report that sets it beside ten winters of documented avalanches.
- Each peak's page opens on a short version: the surface now, when sun-facing and shaded slopes
  soften and refreeze, and the model's concerns. The full output sits in panels below it, the
  last 14 days are drawn as bars with the table on request, and the overview lists areas as cards.
- A "Plan with this" section under the short version: the day in up to three stretches by time
  of day, what each surface means underfoot, what to check before leaving, and the signs on the
  trail that the model is wrong for the day. The short version says directions and elevation
  bands in words, and the notice can be moved to the foot of the page.
- The short version opens on how much snow there is: an approximate depth for sun-facing and
  shaded slopes at the picked height, worked out from the model's snow water.
- A map on the overview and on each peak's page: USGS shaded relief, a link at every peak, and
  the ground near each summit shaded by slope, surface or concern. Tapping the ground reads it.
- Each peak's page says how much of the ground near its summit is 30 to 45 degrees and how much
  is steeper.
- The hourly job sets field reports from Kickstep Community beside the model at the same peak,
  zone and time of day, and publishes counts of how often they agree as `observations/` on the
  `data` branch. Only the tapped answers are read, nothing about a single report is kept, and a
  report taken down there is out of the next count.

[Unreleased]: https://github.com/Londopy/snowrose/commits/main
