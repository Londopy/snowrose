// Every word on the avalanche level page. Nothing here is advice, and nothing is generated.
import { fmt } from "../src/copy.js";
import { clock, dayAt, dayLabel } from "../src/time.js";
import { feet, fahrenheit, inchesOfSnow, inches, mph } from "../src/units.js";

export { CANNOT_SEE, CENTER_LINK, CENTER_URL, NOTICE } from "../src/copy.js";

export const LABEL = "MODEL INDEX - simulated, not a forecast";
export const SCALE = { 1: "Low", 2: "Moderate", 3: "Considerable", 4: "High", 5: "Extreme" };
export const LOW_WARNING =
  "Low model index. The model cannot see cornices, gully cross-loading, a weak layer it missed, or rockfall, and it can be wrong. " +
  "Low does not mean safe. Ice and falls are a separate hazard: check the ice column.";

export const BANDS = { below: "Below treeline", near: "Near treeline", above: "Above treeline" };
export const WHY = { bare: "Too little snow", spread: "Too unsure", old: "Old weather", none: "Not there yet", missing: "Could not be read" };
export const PROBLEMS = { storm: "new snow", wind: "wind-drifted snow", wet: "wet snow" };

const list = (words) => (words.length < 2 ? words.join("") : `${words.slice(0, -1).join(", ")} and ${words.at(-1)}`);

export const page = {
  brand: "Snowrose Avy",
  heading: "Experimental avalanche levels",
  sub: "Seven Southern California areas, worked out from weather by a fixed rule. Nobody has looked at the snow.",
  skip: "Skip to the levels",
  days: "Day",
  today: (day) => `Today, ${dayLabel(day)}`,
  tomorrow: (day) => `Tomorrow, ${dayLabel(day)}`,
  loading: "Reading the newest levels.",
  noFiles: "The levels could not be read. Check the connection, then reload the page.",
  centerBefore: "For avalanche forecasts see the ",
  centerAfter: ".",
  newest: (instant) => `Newest weather: ${clock(instant)}, ${dayAt(instant)}`,
  old: (hours) => `The newest weather is ${Math.floor(hours)} hours old, so no level is shown.`,
  runs: ([start, end]) => `${dayAt(start)} ${clock(start)} to ${dayAt(end)} ${clock(end)}`,
};

export const board = {
  caption: "Level by area and height",
  area: "Area",
  ice: "Ice now",
  simulated: "simulated",
  label: LABEL,
  model: (level) => (level ? `Model says ${level}` : "Model: no level"),
  height: (m) => `about ${fmt.feet(Math.round(feet(m) / 100) * 100)} ft`,
  one: "No clear treeline here, so there is one level for the area.",
  unreached: "Not in this area",
  iceCount: (count, of) => `${count} of ${of}`,
  iceOf: "steep zones",
  noIce: "Not read",
  open: (area) => `What is behind ${area}`,
  // the rule has two answers and the page has to say what they are
  top: (level, areas, all, tomorrow, silent = []) => {
    const when = tomorrow ? "tomorrow" : "today";
    if (!level) return `No area has a level ${when}.`;
    const said = level < 3 ? `No big storm by the rule ${when}` : `The storm rule is at ${level} ${when} in ${all ? "every area" : list(areas)}`;
    return silent.length ? `${said}, and nothing is known for ${list(silent)}.` : `${said}.`;
  },
  topMeans: (r) =>
    `It only knows storms: 2 means less than ${Math.round(inchesOfSnow(r.storm_mm))} inches of new snow in ${r.storm_window_days} days, 3 means that much or more in at least ${r.members - Math.ceil((r.percentile * r.members) / 100) + 1} of the ${r.members} runs, that day and the next ${r.storm_flag_days}. It never goes above 3, however big the storm, and a 2 is not a check of the snow.`,
  notYet: "The forecast does not reach the end of tomorrow yet. It usually does by early afternoon.",
};

// the summary: one sentence a number, left out when there is nothing to say
export const summary = {
  heading: "In short",
  lines: (f) => [
    f.snow.mm < 1
      ? "Almost no new snow in three days anywhere."
      : `Most new snow in three days: ${fmt.snow(inchesOfSnow(f.snow.mm), f.snow.mm)}, in ${f.snow.name}.`,
    `Strongest ridge wind in any hour: ${fmt.speed(mph(f.wind.ms))}, over ${f.wind.name}.`,
    f.rain.length ? `Rain at some heights in ${list(f.rain)}.` : null,
    f.warm.length ? `Above freezing all day, night included, at some heights in ${list(f.warm)}.` : null,
    !f.rated ? null : f.differ.length ? `The model gives a different level from the storm rule in ${list(f.differ)}.` : "The model gives the same levels as the storm rule.",
    f.bare ? `${f.bare} of the ${f.of} area heights ${f.bare === 1 ? "has" : "have"} too little snow on the ground for a level. That is not the same as no snow.` : null,
  ].filter(Boolean),
};

export const behind = {
  heading: (area, day) => `${area}, ${day}`,
  rows: {
    snow_mm: "New snow that day",
    snow_3d_mm: "New snow in 3 days",
    rain_mm: "Rain",
    t: "Air, lowest to highest",
    wind: "Ridge wind, average and strongest hour",
    on_ground_mm: "Snow on the ground",
    problems: "The model names",
    range: "Most of the 20 runs",
  },
  snow: (mm) => (mm < 0.05 ? fmt.none : fmt.snow(inchesOfSnow(mm), mm)),
  rain: (mm) => (mm < 0.05 ? fmt.none : fmt.rain(inches(mm))),
  water: (mm) => `${inches(mm).toFixed(1)} in of water`,
  temps: (lo, hi) => `${fmt.temp(fahrenheit(lo))} to ${fmt.temp(fahrenheit(hi))}`,
  wind: (mean, max) => `${fmt.speed(mph(mean))}, ${fmt.speed(mph(max))}`,
  problems: (names) => (names.length ? list(names.map((n) => PROBLEMS[n])) : "nothing"),
  range: (low, high) => (low === high ? `all at ${low}` : `${low} to ${high}`),
  forecast: (hours) => (hours >= 24 ? "All of this day is forecast." : hours > 0 ? `${hours} of this day's 24 hours are forecast.` : "This day is over."),
  week: "The last seven days, storm rule, simulated",
};

export const record = {
  heading: "How it has done",
  score: (storm, model, events) =>
    `On the ${events} avalanches on record that can be tested, over ten winters, the storm rule was at 3 or more within a day of ${storm.hits} and the model of ${model.hits}. ` +
    `Looks on random winter days with snow would have found about ${storm.expected.toFixed(0)} and ${model.expected.toFixed(0)}. ` +
    "Those levels were worked out afterwards, from weather that had happened. A level made ahead of the day, as here, knows less.",
  few: "That is too few to say either is good. Most avalanches here are never recorded, and nobody rates these mountains, so an ordinary day's level has never been checked against anything.",
  model: "The model learned from Norway's published danger ratings and Norway's weather. It did worse here than the storm rule, so the storm rule is the one in front.",
};

export const limits = {
  heading: "What it cannot see",
  lines: [
    "A weak layer buried by earlier storms. Neither method knows what is under the new snow.",
    "Where the wind put the snow. A level covers a whole area and height, every aspect together.",
    "A warm spell loosening old snow. The storm rule has no answer for wet avalanches without a storm.",
  ],
};

export const how = {
  heading: "How a level is made",
  lines: (r) => [
    `Hourly HRRR weather is turned into daily snow, rain and temperature at each height and one ridge wind, ${r.members} times over with slightly different weather. The level shown is the one ${r.percentile}% of the way up, so doubt raises it.`,
    `With less than ${r.bare_mm} mm of snow water on the ground there is no level. That is told by adding up the season's snow and melting it with the day's warmth, set against ten winters of satellite pictures. It can be wrong, and no level does not mean no snow.`,
    "The storm rule only ever says 2 or 3. The model beside it could say more, but on ten past winters it never went above 3.",
  ],
};

export const credits = {
  heading: "Sources",
  weather: "Weather: NOAA's HRRR model.",
  norway: "The model learned from Varsler fra Snøskredvarslingen i Norge og www.varsom.no (NLOD) and the Norwegian Meteorological Institute's NORA3 (CC BY 4.0).",
  snow: "Snow cover: contains modified Copernicus Sentinel data 2016-2026, processed by ESA.",
  report: "The full ten-winter report",
  reportUrl: "https://github.com/Londopy/snowrose/blob/snowrose-avy/docs/avy-socal.md",
  sister: "Snowrose, the hourly snow surface model",
  sisterUrl: "https://londo.me/snowrose/",
};
