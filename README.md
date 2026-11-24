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

Early work. Nothing here is usable yet.

- [x] The snowpack model as a library with an hourly step ([socal-snowpack-sim#4](https://github.com/Londopy/socal-snowpack-sim/pull/4))
- [ ] Hourly HRRR ingest and model runs for the Baldy area
- [ ] Hindcasts of past winters, checked against documented avalanches and ice accidents
- [ ] A private peak page with refreeze and softening times by aspect
- [ ] All seven areas, an ensemble and confidence labels
- [ ] An observation form

Nothing will be presented as more than a model run until it has been checked against past winters,
a full season of field observations and a review by an avalanche professional.

## Data

Weather: [NOAA HRRR](https://registry.opendata.aws/noaa-hrrr-pds/) from the AWS Open Data program.
NOAA does not endorse this project. Terrain: USGS 3DEP via AWS Terrain Tiles.

## License

MIT. See [LICENSE](LICENSE).
