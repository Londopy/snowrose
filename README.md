# snowrose

[![License](https://img.shields.io/github/license/Londopy/snowrose)](LICENSE) ![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white) ![Weather](https://img.shields.io/badge/weather-NOAA_HRRR-54668a) ![Not a forecast](https://img.shields.io/badge/not_an-avalanche_forecast-b23c25)

**What the snow on Southern California's touring peaks is probably doing right now, by aspect and elevation.**

snowrose runs the [socal-snowpack-sim](https://github.com/Londopy/socal-snowpack-sim) model every
hour on real weather from NOAA's HRRR model, for the 34 peaks in the San Gabriel, San Bernardino and
San Jacinto ranges. For each peak, aspect and elevation band it estimates whether the surface is
likely ice, soft or wet, how much new and wind-moved snow has landed recently, and what the next
48 hours do to both.

> **This is not an avalanche forecast.** It is an experimental model run that has not been validated
> against field observations. It cannot tell you whether a slope is safe. For real conditions, check
> the So Cal Snow Avalanche Center and recent observations.

## Status

Early work. The model runs every hour and the page that reads it, Snowrose, is at
[londo.me/snowrose](https://londo.me/snowrose/).

- [x] The snowpack model as a library with an hourly step ([socal-snowpack-sim#4](https://github.com/Londopy/socal-snowpack-sim/pull/4))
- [x] Hourly HRRR ingest and model runs for all seven areas
- [x] Ten past winters replayed and set beside documented avalanches and ice accidents ([report](docs/hindcast.md))
- [x] Modelled melt-out set beside ten winters of Sentinel-2 snow cover ([report](docs/snowcover.md))
- [ ] Modelled snow level checked against observations
- [x] A peak page with refreeze and softening times by aspect ([londo.me/snowrose](https://londo.me/snowrose/))
- [x] An overview of the seven areas and a page for each of the 34 peaks
- [x] An ensemble and confidence labels
- [x] A map of each area with the ground shaded by slope and by what the model says of it
- [ ] Field observations to check the model against, read from the conditions reports on
      [Kickstep Community](https://community.kickstep.londo.me/) in place of a form of its own.
      The reports are counted each hour ([data](docs/data.md#observations)); a season of them is still to come

Nothing will be presented as more than a model run until it has been checked against past winters,
a full season of field observations and a review by an avalanche professional.

## How it works

Every hour a GitHub Actions job (started by a self-hosted timer, with GitHub's own schedule as a
backup, because GitHub drops most scheduled runs of a quiet repository):

1. reads a dozen HRRR fields at the grid cell nearest each peak, straight from NOAA's files on AWS
   (one small range request per field);
2. archives those values. The archive is the record everything else can be rebuilt from;
3. turns them into forcing for each elevation band: temperature moved up and down the mountain
   along the lapse rate aloft, a snow level from the freezing level and the humidity there, ridge
   wind from 700 mb, and measured sunlight;
4. steps the snowpack model one hour for every peak, aspect and band, with each zone shaded by
   the terrain around it;
5. publishes the hour to the [`data` branch](https://github.com/Londopy/snowrose/tree/data).
   [docs/data.md](docs/data.md) describes the files;
6. steps 19 more runs with slightly different weather (snow level, precipitation, wind) and
   publishes how far they agree with the first.

The numbers that are judgement calls (how far below the freezing level snow survives, how
uncertain the snow level is) are named in [`src/socal_snow/config.toml`](src/socal_snow/config.toml).

## The page

Snowrose, in [`site/`](site), reads the published files from the `data` branch. It opens on an overview of
the seven areas: new snow, the last storm's snow level, the overnight low, ridge wind, ice and the
highest concerns for each, in fixed sentences, with a link to every peak. A peak's page
(`?peak=throop`) shows the surface on every aspect and band at the newest hour, today's freeze and
thaw by aspect, the concern levels and the numbers behind them, the next two days, the last 14,
and any past hour from the archive. Beside each concern level it says whether confidence is
high, medium or low: how many of the 20 runs land on that level, which is not a claim that the
model is right.

Both pages have a map over USGS shaded relief, with a link at every peak. Within 2 km of a summit
the ground is shaded by slope (25 to 30, 30 to 35, 35 to 45 and over 45 degrees), and on a peak's
page also by the surface or by any of the four concerns, with the fills the roses use. Tapping the
ground reads it in a sentence. Ground with no shading there is outside the model, not clear of
hazard. The map's code is only loaded when the map is wanted. The pictures it shades are built by
`socal-snow terrain-map` from the same terrain tiles as the zone tables. It is published to https://londo.me/snowrose/ from `main`
once its tests pass. It needs Node 24.

```sh
cd site
npm install
npm run dev
```

With `SOCAL_SNOW_DATA` set to a folder holding a local run (the same layout as the `data`
branch), `npm run dev` shows that run instead. `npm test` runs the unit tests and
`npm run e2e` the page tests, which answer from the files in `site/fixtures`.

## How it did on past winters

[docs/hindcast.md](docs/hindcast.md) replays ten winters and sets the model beside 24 documented
incidents, one by one. So far the model flags too often for its hits to mean much:

- Its avalanche flags covered all 7 avalanche incidents, but the same check on dates picked at
  random from those with snow would have covered about 6.
- A plain rule did better: flag the day a big storm total is reached and the two days after. It
  covered 6 of the 7, against about 2 by chance.
- Its ice mornings covered 14 of 17 falls on ice, which is what chance gives (about 14): ice
  somewhere on a peak is the normal state between storms, so the flag says little.

The counts are too small to settle anything. No setting was fitted to these incidents, though
the ice rule and one model rule were changed after the first results; the report says how.

[docs/snowcover.md](docs/snowcover.md) sets the model's snow cover beside what the Sentinel-2
satellites saw on the same slopes over the same winters. The model loses its snow too early:

- Counting snow by the classification that ships with each scene, its melt-out is within a week
  of the scenes on 28% of the zone-winters that could be compared, and a median of 16 days
  early. Counting by a snow index worked out from the scenes' bands, 44% and 8 days.
- It gets worse with height. Above 10,500 ft the median is 38 days early by the classification
  and 20 by the index.
- North, north-east, east, west and north-west slopes are early by both counts. South-east to
  south-west slopes are early by the classification and only just within about a week by the
  index (53 to 57% of zone-winters). For south-east and south-west that hangs on one counting
  rule, which sets aside snow a single scene saw between bare ones: with that snow kept, only
  south is within. No aspect is within a week by both.

The check cannot tell whether HRRR put too little snow up high or the model melted it too fast.
No setting was changed after seeing these results. The report says which of its counting rules
lean the model's way, and how far the numbers move without them.

[docs/index.md](docs/index.md) does the same for an index made from the 20 runs, which is
logged for the record and shown on no page. It reached 3 or more around all 7 avalanche
incidents, but it is at 3 or more on so many days (about 40% of peak-days) that random snowy
dates would score about 5.6. The storm-total rule is ahead of it: 6 of 7 against 1.8 by chance.

To rebuild the reports, check out the `hindcast` branch into a folder and run
`socal-snow report --data <that folder> --out docs`,
`socal-snow cover-report --data <that folder> --out docs` and
`socal-snow index-report --data <that folder> --out docs`. The first two take about ten minutes
each and the third about 35.

## Run it

```
pip install -e .[dev]
pytest -q                                           # offline
socal-snow run --data data-local/run --max-hours 3
```

The last line downloads about 80 MB from AWS and writes three modelled hours for every area,
starting at the season start in `config.toml`. Run it again and it carries on from where it
stopped. `--area baldy` keeps it to one area and can be repeated.

## Data

Weather: [NOAA HRRR](https://registry.opendata.aws/noaa-hrrr-pds/) from the AWS Open Data program.
NOAA does not endorse this project. Terrain: USGS 3DEP via AWS Terrain Tiles. Snow cover:
contains modified Copernicus Sentinel data 2016-2026, processed by ESA, read from the
[Sentinel-2 archive on AWS](https://registry.opendata.aws/sentinel-2-l2a-cogs/). Tree cover is
[ESA WorldCover 2021 v200](https://doi.org/10.5281/zenodo.7254221) (CC BY 4.0): © ESA WorldCover
project 2021 / Contains modified Copernicus Sentinel data (2021) processed by ESA WorldCover
consortium.

Norwegian danger ratings: Varsler fra Snøskredvarslingen i Norge og [www.varsom.no](https://www.varsom.no)
([NLOD](https://data.norge.no/nlod/)). The weather for them is the [Norwegian Meteorological
Institute's](https://www.met.no) NORA3 hindcast (CC BY 4.0), changed into daily values. The model
in `src/socal_snow/avy/data/norway-model/` was trained on both, with each region's rating assigned to
treeline bands; the ratings themselves are not in this repo.

## License

MIT. See [LICENSE](LICENSE).
