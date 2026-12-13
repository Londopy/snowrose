// Every word the page shows is here, as a fixed line or a template with blanks for numbers and times.

export const NOTICE = "Experimental model run. Not validated against field observations. Not an avalanche forecast.";
export const CANNOT_SEE = "The model cannot see cornices, gully cross-loading, rockfall or when cloud arrives.";
export const CENTER_URL = "https://socalsnow.org";
export const CENTER_LINK = "So Cal Snow Avalanche Center";
export const REPORTS = {
  hindcast: "https://github.com/Londopy/snowrose/blob/main/docs/hindcast.md",
  snowcover: "https://github.com/Londopy/snowrose/blob/main/docs/snowcover.md",
};

export const LEVELS = ["none noted", "watch", "elevated", "strong signal"];

// indexed by the surface class in the data files
export const SURFACE = ["No snow", "Powder", "Wind-affected", "Firm", "Ice", "Soft", "Wet"];
const STAYS = ["No snow in the model.", "Stays dry.", "Stays dry and wind-affected.", "Stays firm.", "Stays frozen.", "Soft all day.", "Wet all day."];

export const timeline = {
  noSteep: "No steep ground in this zone.",
  noHours: "No model hours for this day.",
  stays: (state) => STAYS[state],
  until: (state, time) => `${SURFACE[state]} until about ${time}.`,
  from: (state, time) => `${SURFACE[state]} from ${time}.`,
  refreezes: (time) => `Refreezes about ${time}.`,
  noHoursBefore: (time) => `No model hours before ${time}.`,
  noHoursAfter: (time) => `No model hours after ${time}.`,
};

const lower = (words) => words[0].toLowerCase() + words.slice(1);
const upper = (words) => words[0].toUpperCase() + words.slice(1);
const joined = (items, last) => (items.length < 2 ? items.join("") : `${items.slice(0, -1).join(", ")} ${last} ${items.at(-1)}`);
const and = (items) => joined(items, "and");
const states = (list) => joined(list.map((state) => lower(SURFACE[state])), "or");

const COMPASS = { N: "north", NE: "northeast", E: "east", SE: "southeast", S: "south", SW: "southwest", W: "west", NW: "northwest" };
const points = (aspects) => and(aspects.map((name) => COMPASS[name]));

/** Aspects for someone who does not read compass letters: the words, then the letters. Six or seven are said by what is left out. */
export function facing(aspects) {
  const rest = Object.keys(COMPASS).filter((name) => !aspects.includes(name));
  if (!rest.length) return "every direction";
  if (aspects.length > 5) return `every direction but ${points(rest)} (all but ${rest.join(", ")})`;
  return `${points(aspects)} (${aspects.join(", ")})`;
}

/** Where a band sits among a peak's steep bands, lowest first; a peak with one band has nothing to place. */
export function bandWord(place, count) {
  if (count < 2) return null;
  if (place === 0) return "Lower slopes";
  return place === count - 1 ? "Upper slopes" : "Middle slopes";
}

// the short version: what the timeline and the levels say, a band at a time
export const short = {
  heading: "The short version",
  sub: (word, band) => `${word ? `${word} (${band})` : `For ${band}`}. Change the height above.`,
  now: (time) => `The snow surface now, ${time}`,
  old: (time, day) => `Newest model hour, ${time} on ${day}`,
  at: (time) => `The snow surface at ${time}`,
  depth: {
    now: (time) => `How much snow now, ${time}`,
    old: (time, day) => `How much snow at the newest model hour, ${time} on ${day}`,
    at: (time) => `How much snow at ${time}`,
    sun: "Slopes the sun reaches",
    shade: "Slopes in shade",
    amount(found) {
      if (!found) return "no steep ground";
      const { low, high, bare } = found;
      if (high === 0) return "none";
      if (high < 1) return "a trace at most";
      const feet = high >= 24;
      const far = feet ? `${Math.round(high / 6) / 2} ft` : `${Math.round(high)} in`;
      if (bare) return `none to about ${far}`;
      const near = feet && low >= 9 ? String(Math.max(0.5, Math.round(low / 6) / 2)) : `${Math.max(1, Math.round(low))}${feet ? " in" : ""}`;
      return near === far.split(" ")[0] ? `about ${far}` : `about ${near} to ${far}`;
    },
    note: "A rough range worked out from the snow water in the model. Snow under about 4 in is often patchy on the ground. Drifts and gullies can hold more than this, and the model cannot see them.",
  },
  sun: "Slopes the sun reaches, today",
  shade: "Slopes in shade, today",
  concerns: "What the model flags today",
  sunOn: (day) => `Slopes the sun reaches, on ${day}`,
  shadeOn: (day) => `Slopes in shade, on ${day}`,
  concernsOn: (day) => `What the model flagged on ${day}`,
  names: (aspects) => `Slopes facing ${facing(aspects)}.`,
  what: (state) => `${SURFACE[state]}: ${lower(short.words[state])}`,
  on: (state, n, m) => `${SURFACE[state]} on ${n} of ${m} slope directions`,
  onAll: (state, m) => `${SURFACE[state]} on all ${m} slope directions`,
  also: (state, aspects) => `${SURFACE[state]} on slopes facing ${facing(aspects)}.`,
  noSteepOn: (aspects) => `No steep ground facing ${facing(aspects)}.`,
  noSteep: "No steep ground facing these directions",
  thaws: (n, m) => `Soft or wet on ${n} of ${m} slope directions`,
  noThaw: (part) => ["No soft or wet hours", part].filter(Boolean).join(" "),
  upTo: (time) => `up to ${time}`,
  since: (time) => `from ${time}`,
  between: (from, to) => `from ${from} to ${to}`,
  already: (list, time, aspects) => `Already ${states(list)} at ${time}${aspects ? ` on slopes facing ${facing(aspects)}` : ""}.`,
  noneRaised: "Concerns: none noted",
  allDay: (list, part = "all day") => `${upper(states(list))} ${part}.`,
  about: (time) => `about ${time}`,
  span: (from, to) => `between ${from} and ${to}`,
  before: (time, list) => `${upper(states(list))} until about ${time}.`,
  turns: (when, list) => `${upper(states(list))} from ${when}.`,
  refreezes: (when, aspects) => `Freezes again from ${when}${aspects ? ` on slopes facing ${facing(aspects)}` : ""}.`,
  becomes: (aspects, state, time) => `Slopes facing ${facing(aspects)}: ${lower(SURFACE[state])} from ${time}.`,
  becomesBetween: (aspects, state, from, to) => `Slopes facing ${facing(aspects)}: ${lower(SURFACE[state])} from between ${from} and ${to}.`,
  still: (list, aspects) => `Still ${states(list)} at midnight on slopes facing ${facing(aspects)}.`,
  stays: (aspects, list, part = "all day") => `Slopes facing ${facing(aspects)}: ${states(list)} ${part}.`,
  onSlopes: (aspects) => `on slopes facing ${facing(aspects)}`,
  raised: (name, word) => `${name}: ${word}`,
  where: (where, sure) => [upper(where), sure].filter(Boolean).map((said) => `${said}.`).join(" "),
  other: (name, word, where, sure) => [`${name}: ${word} ${where}`, sure].filter(Boolean).map((said) => `${said}.`).join(" "),
  quiet: (names) => `${upper(and(names.map(lower)))}: ${LEVELS[0]}.`,
  noDay: "Levels for the whole day were not kept for this hour.",
  glossary: "What the surface words mean",
  full: "Full model output",
  fullSub: "Open a section for the detail behind the short version.",
  openAll: "Open all",
  closeAll: "Close all",
  patterns: "Patterns",
  // indexed by the surface class
  words: [
    "No snow, or almost none, in the model.", "Dry new snow from a recent snowfall.", "Dry snow the wind has packed or scoured.",
    "Dry older snow that is none of the other kinds.", "A refrozen melt crust with little or no new snow on it.",
    "Some meltwater at the surface.", "Wet through from melt or rain.",
  ],
};

// amounts as the page writes them; the arguments are already in the page's units
export const fmt = {
  snow: (inches, mmWater) => {
    const water = mmWater < 1 ? String(Number(mmWater.toFixed(2))) : String(Math.round(mmWater));
    return `${inches < 0.05 ? "a trace" : `${inches.toFixed(1)} in`} (${water} mm of water)`;
  },
  rain: (inches) => (inches < 0.005 ? "a trace" : `${inches.toFixed(2)} in`),
  speed: (mph) => `${Math.round(mph)} mph`,
  temp: (f) => `${Math.round(f)}\u00b0F`,
  percent: (p) => `${Math.round(p)}%`,
  none: "none",
  feet: (ft) => ft.toLocaleString("en-US"),
};

export const PROBLEMS = { storm: "New snow", wind: "Wind-drifted snow", wet: "Wet snow", persistent: "Buried weak layer" };

// the overview's sentences for one area
export const home = {
  stats: { snow: "New snow, last 3 days", storm: "Last storm snow level", low: "Coldest last night, 9,000 ft", wind: "Ridge wind" },
  amount: (amount) => `${amount[0].toUpperCase()}${amount.slice(1)}`,
  none: "None",
  feet: (ft) => `about ${ft} ft`,
  noStorm: "No storm in 14 days",
  wind: (speed, from) => `${speed} from ${from}`,
  ice: (count, of) => `Ice on ${count} of ${of} steep zones`,
  concern: (name, word, peak) => `${name}: ${word} on ${peak}`,
  noConcerns: "Concerns: none noted",
  heading: "Model runs by area",
  intro: (peaks) => `Hourly model output for ${peaks} Southern California peaks. Pick a peak for its snow surface by aspect and elevation.`,
  old: "Read these as old.",
  unreadable: "This area's numbers could not be read.",
  peaksOf: (area) => `Peaks in ${area}`,
};

export const page = {
  brand: "Snowrose",
  allAreas: "All areas",
  gotIt: "Got it",
  skip: "Skip to the model output",
  sections: "Sections",
  nav: { short: "Short version", plan: "Plan", surface: "Surface", today: "Today", concerns: "Concerns", next: "Next days", past: "Last 14 days", map: "Map", record: "Record", archive: "Archive" },
  hourEnded: (time, date) => `Model hour ended ${time} on ${date}.`,
  centerBefore: "For avalanche forecasts see the ",
  centerAfter: ".",
  peaks: "Peak",
  bands: "Elevation band",
  to: " to ",
  feet: (ft) => `${ft} ft`,
  band: (lo, hi) => `${lo}${page.to}${page.feet(hi)}`,
  summit: (ft) => `Summit ${ft} ft.`,
  newest: (time, date, age) => `Newest model hour ended ${time} on ${date}, ${age}.`,
  zone: (aspect, band) => `${aspect}, ${band}`,
  zoneLine: (zone, reading) => `${zone}: ${reading}`,
  noSteep: "no steep ground",
};

const count = (n, unit) => `${n} ${unit}${n === 1 ? "" : "s"} ago`;

/** How long ago, from an age in hours. */
export function ago(hours) {
  const minutes = Math.round(hours * 60);
  if (minutes < 1) return "less than a minute ago";
  if (minutes < 60) return count(minutes, "minute");
  if (hours < 48) return count(Math.floor(hours), "hour");
  return count(Math.floor(hours / 24), "day");
}

export const weather = {
  label: (time) => `Weather in the hour ending ${time}`,
  air: "Air at this band",
  wind: "Ridge wind",
  windFrom: (speed, point) => `${speed} from ${point}`,
  cloud: "Cloud",
  snowLevel: "Snow level",
};

export const surface = {
  heading: (time) => `Surface at ${time}`,
  rose: "Surface by aspect and elevation band",
  count: (n, m) => `${SURFACE[4]} on ${n} of ${m} zones with steep ground.`,
  hint: "The middle is the highest band. Each ring out is about 1,000 ft lower. The outlined ring is the band picked above.",
  flat: "No steep ground",
  zone: (zone, surfaceState, onGround) => `${zone}. Surface: ${surfaceState}. Snow on the ground: ${onGround}.`,
  levels: "Its levels are under Concerns.",
};

// what the day's model output means for someone planning a trip: facts and things to check, never what to do
export const plan = {
  heading: "Plan with this",
  lead: "This page does not tell you whether to go. That call is yours.",
  expect: "What to expect, by time of day",
  means: "What that means",
  check: "Check before you leave",
  trail: "On the trail, the model is wrong for today if",
  estimate: "The model is an estimate. What you see on the mountain outranks it.",
  noSteep: "No steep ground in this band.",
  before: (time, list) => `Before ${time}: ${states(list)} on every steep slope.`,
  after: (time, list) => `After ${time}: ${states(list)} on every steep slope.`,
  refrozen: (time) => `After ${time}: freezes again.`,
  allDay: (list, part = "all day") => `${upper(states(list))} ${part} on every steep slope.`,
  window: (span, held) => `${span}: ${held}.`,
  between: (from, to) => `${upper(from)} to ${to}`,
  until: (time) => `Until ${time}`,
  from: (time) => `From ${time}`,
  whole: "All day",
  known: "In the hours the model has",
  held: (kinds, stops, where, rest, starts, ends) => {
    const differ = [starts && `starts ${starts}`, ends && `ends ${ends}`].filter(Boolean).join(" and ");
    return `${states(kinds)}${stops ? " on and off" : ""} ${where}${rest ? `, ${rest}` : ""}${differ ? `. Slopes differ: it ${differ}` : ""}`;
  },
  everywhere: "on every steep slope",
  sunny: "where the sun reaches",
  shady: "in shade",
  facing: (aspects) => `on slopes facing ${facing(aspects)}`,
  inShade: (list) => `${states(list)} in shade`,
  inSun: (list) => `${states(list)} where the sun reaches`,
  others: (list) => `${states(list)} on the other steep slopes`,
  named: (state) => `${SURFACE[state]}.`,
  weather: (cold, warm, wind, snow, rain) => `Air at this height: ${cold} to ${warm}. Strongest ridge wind: ${wind}. New snow: ${snow}. Rain: ${rain}.`,
  // indexed by the surface class
  surface: [
    "Bare ground or rock, or almost no snow, in the model.",
    "New dry snow. The model does not say how well it has stuck to the snow under it.",
    "Wind-packed snow can be soft or hard, and scoured in places.",
    "Older dry snow that is not new, wind-packed or a refrozen crust. The model does not say how hard it is.",
    "A slip on ice is hard to stop.",
    "Soft snow has meltwater at the surface. Steps sink in.",
    "Wet snow is heavy. It is wet through from melt or rain.",
  ],
  problem: {
    storm: "New snow can break away where it sits on the old surface.",
    wind: "Wind has moved snow onto some slopes. Drifted snow forms slabs that can break away.",
    wet: "Meltwater or rain is weakening the snow. Wet slides are most common in long or strong warm spells and when rain falls on snow.",
    persistent: "A weak layer is buried in the snow. It can be triggered long after the storm that buried it.",
  },
  level: (name, word, where) => `${name}: ${word}${where ? ` ${where}` : ""}.`,
  forecast: ["Read today's forecast from the ", ". This page is not one."],
  summit: "Check the mountain weather for the summit, not the trailhead.",
  age: (time, ago) => `This page's newest hour ended ${time}, ${ago}.`,
  old: (ago) => `This page's newest hour ended ${ago}. Read all of it as old.`,
  signs: [
    "the snow underfoot is harder or softer than this page shows for the hour",
    "there is new snow it does not show, or wind is moving snow",
    "cracks shoot out from your steps, the snow settles with a whumpf, or there are recent avalanches",
    "cloud, rain or warmth arrives that it does not show",
  ],
};

export const today = {
  heading: "Today by aspect",
  sub: (day, band) => `${day}, ${band}`,
  aspect: (name) => `${name} aspect`,
  key: "Hatched hours are forecast. The upright line is the time now.",
  slot: (from, to, state) => `${from} to ${to}: ${state}`,
  slotForecast: (from, to, state) => `${from} to ${to}: ${state}, forecast`,
  unreached: "The newest run does not reach today.",
  noFile: "Nothing was kept for this day.",
  keyArchive: "Hatched hours are forecast. The upright line is the archive hour.",
  made: (time, date) => `Forecast hours are from the outlook made at ${time} on ${date}.`,
  levels: "Highest concern of the day at this band",
  take: "Hour by hour for each aspect.",
};

export const concerns = {
  heading: (time) => `Concerns at ${time}`,
  rose: (problem) => `${problem} by aspect and elevation band`,
  water: "Snow on the ground",
  waterBins: ["None", "Under 1 in of water", "1 to 4 in", "4 to 10 in", "Over 10 in"],
  waterValue: (inches) => `${inches.toFixed(1)} in of water`,
  pick: "Pick a zone on any rose, or an aspect letter beside the timeline, to read its levels.",
  surface: (state) => `Surface: ${state}`,
  onGround: (amount) => `Snow on the ground: ${amount}`,
  clear: "Clear the zone",
  whyFor: (day, time) => `Numbers behind a raised level are for ${day}${time ? `, including its forecast hours after ${time}` : ""}.`,
  on: (aspects) => `on ${aspects}`,
  take: (name, word) => `${name}: ${word}.`,
};

export const confidence = {
  label: (word) => `Confidence: ${word}`,
  words: { high: "high", medium: "medium", low: "low" },
  explain: "Confidence is how many of 20 runs with slightly different weather give the same level. It does not say the model is right.",
  unavailable: "Confidence is not available for this hour.",
};

export const why = {
  newSnow: "New snow at this band, last 3 days",
  began: "Snowfall began",
  strongest: "Strongest ridge wind, last 2 days",
  blewFrom: "It blew from",
  aspect: "This aspect",
  lee: "on the lee side",
  notLee: "not on the lee side",
  warmest: "Warmest that day at this band",
  rain: "Rain that day at this band",
  cloud: "Cloud that day",
  atWatch: "At watch or above",
  since: (day) => `since ${day}`,
  atLeast: (days) => `for at least ${days} days`,
};

export const next = {
  heading: "Next days by aspect",
  none: "No outlook this far ahead.",
  notKept: "No outlook was kept for this hour.",
  take: (day, said, until) => `${day}${until ? ` to ${until}` : ""}: ${said}.`,
  made: (time, date) => `From the outlook made at ${time} on ${date}.`,
  stops: (time, day) => `The outlook stops at ${time} on ${day}.`,
  chart: "Hour by hour at this band",
  temp: "Air",
  freezing: "freezing",
  precip: "Snow and rain",
  perHour: (amount) => `${amount} of water an hour`,
  dry: "No precipitation in this outlook.",
  wind: "Ridge wind",
  slider: "Forecast hour",
  noon: "noon",
  hour: (day, from, to) => `${day}, ${from} to ${to}`,
  air: (temp) => `${temp} at this band`,
  windFrom: (speed, point) => `ridge wind ${speed} from ${point}`,
  cloud: (percent) => `cloud ${percent}`,
  noPrecip: "no precipitation",
  snow: (amount) => `snow ${amount}`,
  rain: (amount) => `rain ${amount}`,
  level: (ft) => `snow level ${ft}`,
  lead: (hours) => `Made ${hours} hour${hours === 1 ? "" : "s"} ahead.`,
  readout: (hour, facts, lead) => `${hour}: ${facts.join(", ")}. ${lead}`,
};

export const past = {
  heading: "Last 14 days",
  region: "Last 14 days at this band",
  rows: {
    snow: "New snow", rain: "Rain", snowLevel: "Snow level", coldest: "Coldest", warmest: "Warmest",
    wind: "Ridge wind, mean", top: "Ridge wind, strongest", turned: "Froze and thawed",
  },
  missing: "no file for this day",
  mostSnow: (amount, day) => `${upper(amount)} of new snow on ${day}.`,
  noSnow: "No new snow in these days.",
  coldestOn: (temp, day) => `Coldest ${temp} on ${day}.`,
  dry: "dry",
  range: (lo, hi) => (lo === hi ? page.feet(lo) : `${lo}${page.to}${page.feet(hi)}`),
  windFrom: (speed, point) => `${speed} from ${point}`,
  turned: (n, m) => `${n} of ${m} aspects`,
  partForecast: "part forecast",
  chart: {
    region: "Last 14 days at this band, as bars",
    rows: { snow: "New snow", air: "Air, freezing dashed", range: "Warmest / coldest, \u00b0F", wind: "Strongest ridge wind, mph from", turned: "Froze and thawed" },
    snow: (inches) => (inches < 0.05 ? "a trace" : `${inches.toFixed(1)} in`),
    range: (warm, cold) => `${Math.round(warm)}\u00b0 / ${Math.round(cold)}\u00b0`,
    wind: (speed, point) => `${speed} ${point}`,
    turned: (n, m) => `${n} of ${m}`,
    table: "Show as table",
  },
  earlier: "Earlier days are to the left.",
  hint: "New snow is its water times ten. Froze and thawed counts the band's steep aspects that were frozen at one hour and soft or wet at another.",
};

export const map = {
  heading: "Map",
  take: "The ground around this peak, shaded by slope, surface, snow depth or a concern.",
  loading: "Loading the map.",
  failed: "The map could not be loaded.",
  again: "Try again",
  label: (name) => `Map of the ground around ${name}`,
  labelAll: "Map of the seven areas",
  shade: "Shade by",
  modes: { slope: "Slope", surface: "Surface", depth: "Snow depth", ...PROBLEMS },
  // by the middle of each zone's estimated range
  depthBins: ["None", "Under 6 in", "6 to 12 in", "1 to 2 ft", "Over 2 ft"],
  depth: (amount) => `snow depth ${amount}`,
  slopeBins: ["25 to 30 degrees", "30 to 35 degrees", "35 to 45 degrees", "Over 45 degrees"],
  gentle: "Only ground within 2 km of a summit is shaded. There, no shading means under 25 degrees.",
  of: (peak, said) => `${peak}: ${said}`,
  outside: "Ground with no shading is outside the model, not clear of hazard.",
  far: "Zoom in on an area to see how steep its ground is.",
  tap: "Tap the ground near a peak to read it.",
  away: "No slope picture here. Tap nearer a peak.",
  degrees: (n) => `${n} degrees`,
  read: (where, degrees, what) => (what ? `${where}, ${degrees}: ${what}.` : `${where}, ${degrees}.`),
  notJudged: (degrees) => `${degrees}. The model does not judge this ground.`,
  noWebgl: "This browser cannot draw the map.",
  noRelief: "The shaded relief under the map could not be loaded.",
  noPicture: (names) => `The slope ${names.length > 1 ? "pictures" : "picture"} for ${[names.slice(0, -1).join(", "), names.at(-1)].filter(Boolean).join(" and ")} could not be loaded.`,
  gestures: {
    "CooperativeGesturesHandler.MacHelpText": "Use Cmd + scroll to zoom the map",
  },
  credit: "Shaded relief: USGS The National Map",
};

export const steep = {
  heading: "Steep ground on this peak",
  rose: "Share of this peak's steep ground by aspect and elevation band",
  facts: (steep, steeper) => `${steep}% of the ground near this summit is 30 to 45 degrees; ${steeper}% is steeper.`,
  share: (percent) => `${percent < 1 ? "under 1" : Math.round(percent)}% of this peak's steep ground`,
  bins: ["None", "Under 2%", "2 to 5%", "5 to 10%", "Over 10%"],
  most: (zone) => `The largest share faces ${zone}.`,
  hint: "Steep means 30 degrees or more. Everything on this page is read on that ground only.",
};

export const record = {
  heading: "How it has done",
  hindcast: "Replayed over ten winters, the avalanche flags were up in the same area within a day or two of each of the seven documented avalanches, but they are up so often that chance alone would have caught about six, and a plain new-snow rule did better. Its ice mornings matched 14 of 17 falls on ice, which is what chance gives. These are too few incidents to rely on either way.",
  hindcastLink: "Read the hindcast report",
  snowcover: "Set beside ten winters of satellite scenes, the model's snow leaves too early: by one to three weeks on most aspects, and by three to five weeks above 9,500 ft, depending on how snow is told in a scene. No aspect is within a week by both ways.",
  snowcoverLink: "Read the snow cover report",
  status: "The last run",
  lastRun: (time, date) => `Last run ${time} on ${date}.`,
  newest: (time, date) => `Newest hour ended ${time} on ${date}.`,
  outlook: (hours) => `Outlook ${hours} hours.`,
  noOutlook: "The outlook was not updated.",
  error: (message) => `The last run stopped with an error: ${message}`,
  model: (stamp) => `Model: ${stamp}.`,
  noStatus: "The run status could not be read.",
};

export const archive = {
  heading: "Archive",
  intro: "Any hour the model has published this season, shown as it stood then.",
  date: "Date",
  hour: "Hour ending",
  show: "Show that hour",
  banner: (time, date) => `Archive: what the model said at ${time} on ${date}.`,
  back: "Back to the newest run",
};

export const state = {
  loading: "Loading the newest model run.",
  loadingHour: "Loading that hour.",
  stale: (age) => `The newest model hour ended ${age}. The run may have stopped; read everything below as old.`,
  noRun: "No model run yet.",
  partial: "Part of the newest run has not been published yet.",
  failed: "The model run could not be loaded.",
  nothing: "Nothing was published for that hour.",
  noHour: (time, date) => `There is no file for the hour ending ${time} on ${date}.`,
  retry: "Try again",
  reasons: {
    missing: (file) => `${file} has not been published.`,
    timeout: (file) => `${file} did not arrive within 15 seconds.`,
    unreachable: (file) => `${file} could not be reached. Check the connection.`,
    status: (file) => `The server would not give ${file}.`,
    unreadable: (file) => `${file} arrived but could not be read.`,
  },
};
