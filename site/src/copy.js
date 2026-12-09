// Every word the page shows is here, as a fixed line or a template with blanks for numbers and times.

export const NOTICE = "Experimental model run. Not validated against field observations. Not an avalanche forecast.";
export const CANNOT_SEE = "The model cannot see cornices, gully cross-loading, rockfall or when cloud arrives.";
export const CENTER_URL = "https://socalsnow.org";
export const CENTER_LINK = "So Cal Snow Avalanche Center";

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

// amounts as the page writes them; the arguments are already in the page's units
export const fmt = {
  snow: (inches, mmWater) => `${inches.toFixed(1)} in (${Math.round(mmWater)} mm of water)`,
  rain: (inches) => `${inches.toFixed(2)} in`,
  speed: (mph) => `${Math.round(mph)} mph`,
  temp: (f) => `${Math.round(f)}\u00b0F`,
  percent: (p) => `${Math.round(p)}%`,
  none: "none",
  feet: (ft) => ft.toLocaleString("en-US"),
};

export const PROBLEMS = { storm: "New snow", wind: "Wind-drifted snow", wet: "Wet snow", persistent: "Buried weak layer" };

export const page = {
  brand: "SoCal Snow",
  areas: { baldy: "Baldy area" },
  skip: "Skip to the model output",
  sections: "Sections",
  nav: { surface: "Surface", today: "Today", concerns: "Concerns" },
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
};

export const today = {
  heading: "Today by aspect",
  sub: (day, band) => `${day}, ${band}`,
  aspect: (name) => `${name} aspect`,
  key: "Hatched hours are forecast. The upright line is the time now.",
  slot: (from, to, state) => `${from} to ${to}: ${state}`,
  slotForecast: (from, to, state) => `${from} to ${to}: ${state}, forecast`,
  unreached: "The newest run does not reach today.",
  levels: "Highest concern of the day at this band",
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
  on: (aspects) => `on ${aspects}`,
};

export const why = {
  newSnow: "New snow at this band, last 3 days",
  began: "Snowfall began",
  strongest: "Strongest ridge wind, last 2 days",
  blewFrom: "It blew from",
  aspect: "This aspect",
  lee: "on the lee side",
  notLee: "not on the lee side",
  warmest: "Warmest today at this band",
  rain: "Rain today at this band",
  cloud: "Cloud today",
  atWatch: "At watch or above",
  since: (day) => `since ${day}`,
  atLeast: (days) => `for at least ${days} days`,
};
