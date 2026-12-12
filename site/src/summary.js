import { fmt, home, LEVELS, PROBLEMS } from "./copy.js";
import { compass, fahrenheit, feet, inchesOfSnow, mph } from "./units.js";

/**
 * One area's entry in overview.json as a card: its concern tags, its numbers as [name, value] and its ice count
 * with the share of steep zones it covers. peakNames maps a peak's slug to its name.
 */
export function card(entry, peakNames) {
  const { new_snow_mm: snow, storm, low, wind, ice, concerns } = entry;
  return {
    tags: concerns.length
      ? concerns.map(({ problem, level, peak }) => ({ level, text: home.concern(PROBLEMS[problem], LEVELS[level], peakNames[peak]) }))
      : [{ level: 0, text: home.noConcerns }],
    stats: [
      [home.stats.snow, snow > 0 ? home.amount(fmt.snow(inchesOfSnow(snow), snow)) : home.none],
      [home.stats.storm, storm ? home.feet(fmt.feet(Math.round(feet(storm.snow_level_m) / 100) * 100)) : home.noStorm],
      // an area with a few hours may have none from a night yet
      ...(low ? [[home.stats.low, fmt.temp(fahrenheit(low.t_c))]] : []),
      [home.stats.wind, home.wind(fmt.speed(mph(wind.speed_ms)), compass(wind.from_deg))],
    ],
    ice: { text: home.ice(...ice), share: ice[1] > 0 ? ice[0] / ice[1] : 0 },
  };
}
