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
