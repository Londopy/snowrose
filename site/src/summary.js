import { fmt, home, LEVELS, PROBLEMS } from "./copy.js";
import { compass, fahrenheit, feet, inchesOfSnow, mph } from "./units.js";

/** The sentences for one area's entry in overview.json; peakNames maps a peak's slug to its name. */
export function summary(entry, peakNames) {
  const { new_snow_mm: snow, storm, low, wind, ice, concerns } = entry;
  return [
    snow > 0 ? home.newSnow(fmt.snow(inchesOfSnow(snow), snow)) : home.noNewSnow,
    storm ? home.storm(fmt.feet(Math.round(feet(storm.snow_level_m) / 100) * 100)) : home.noStorm,
    // an area with a few hours may have none from a night yet
    ...(low ? [home.low(fmt.temp(fahrenheit(low.t_c)))] : []),
    home.wind(fmt.speed(mph(wind.speed_ms)), compass(wind.from_deg)),
    home.ice(...ice),
    ...(concerns.length
      ? concerns.map(({ problem, level, peak }) => home.concern(PROBLEMS[problem], LEVELS[level], peakNames[peak]))
      : [home.noConcerns]),
  ];
}
