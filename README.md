# socal-snow

[![License](https://img.shields.io/github/license/Londopy/socal-snow)](LICENSE) ![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white) ![Weather](https://img.shields.io/badge/weather-NOAA_HRRR-54668a) ![Not a forecast](https://img.shields.io/badge/not_an-avalanche_forecast-b23c25)

**What the snow on Southern California's touring peaks is probably doing right now, by aspect and elevation.**

socal-snow runs the [socal-snowpack-sim](https://github.com/Londopy/socal-snowpack-sim) model every
hour on real weather from NOAA's HRRR model, for the 34 peaks in the San Gabriel, San Bernardino and
San Jacinto ranges. For each peak, aspect and elevation band it estimates whether the surface is
likely ice, soft or wet, how much new and wind-moved snow has landed recently, and what the next
48 hours do to both.

> **This is not an avalanche forecast.** It is an experimental model run that has not been validated
> against field observations. It cannot tell you whether a slope is safe. For real conditions, check
> the So Cal Snow Avalanche Center and recent observations.

## Status

Early work. There is no site yet, only the hourly model run behind it.

- [x] The snowpack model as a library with an hourly step ([socal-snowpack-sim#4](https://github.com/Londopy/socal-snowpack-sim/pull/4))
- [x] Hourly HRRR ingest and model runs for the Baldy area
- [x] Ten past winters replayed and set beside documented avalanches and ice accidents ([report](docs/hindcast.md))
- [ ] Modelled snow cover and snow level checked against satellite images and stations
- [ ] A private peak page with refreeze and softening times by aspect
- [ ] All seven areas, an ensemble and confidence labels
- [ ] An observation form

Nothing will be presented as more than a model run until it has been checked against past winters,
a full season of field observations and a review by an avalanche professional.

## How it works

Every hour a GitHub Actions job:

1. reads a dozen HRRR fields at the grid cell nearest each peak, straight from NOAA's files on AWS
   (one small range request per field);
2. archives those values. The archive is the record everything else can be rebuilt from;
3. turns them into forcing for each elevation band: temperature moved up and down the mountain
   along the lapse rate aloft, a snow level from the freezing level and the humidity there, ridge
   wind from 700 mb, and measured sunlight;
4. steps the snowpack model one hour for every peak, aspect and band, with each zone shaded by
   the terrain around it;
5. publishes the hour to the [`data` branch](https://github.com/Londopy/socal-snow/tree/data).
   [docs/data.md](docs/data.md) describes the files.

The numbers that are judgement calls (how far below the freezing level snow survives, how
uncertain the snow level is) are named in [`src/socal_snow/config.toml`](src/socal_snow/config.toml).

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

To rebuild the report, check out the `hindcast` branch into a folder and run
`socal-snow report --data <that folder> --out docs`. It takes about ten minutes.

## Run it

```
pip install -e .[dev]
pytest -q                                           # offline
socal-snow run --area baldy --data data-local/run --max-hours 3
```

The last line downloads about 50 MB from AWS and writes three modelled hours, starting at the
season start in `config.toml`. Run it again and it carries on from where it stopped.

## Data

Weather: [NOAA HRRR](https://registry.opendata.aws/noaa-hrrr-pds/) from the AWS Open Data program.
NOAA does not endorse this project. Terrain: USGS 3DEP via AWS Terrain Tiles.

## License

MIT. See [LICENSE](LICENSE).
