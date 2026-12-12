import { timeline as text } from "./copy.js";
import { clock, slotStart } from "./time.js";

const FIRM = 3;
const ICE = 4;
const SOFT = 5;

/** Runs of one surface state over a day's slots. A "-" (no hour published) is the state "unknown". */
export function segments(surface) {
  const runs = [];
  for (let k = 0; k < surface.length; k += 1) {
    const state = surface[k] === "-" ? "unknown" : Number(surface[k]);
    const last = runs.at(-1);
    if (last && last.state === state) last.to = k + 1;
    else runs.push({ from: k, to: k + 1, state });
  }
  return runs;
}

const frozen = (state) => state === FIRM || state === ICE;

// The sentence skips a state that lasts one hour between two others, unless that would leave one state alone.
function spoken(known) {
  const said = [];
  known.forEach((run, i) => {
    const blip = i > 0 && i < known.length - 1 && run.to - run.from === 1;
    if (blip) return;
    if (said.length && said.at(-1).state === run.state) said.at(-1).to = run.to;
    else said.push({ ...run });
  });
  return said.length > 1 ? said : known;
}

/** A day's runs as the sentence speaks them: the hours with no file left out, and one-hour blips skipped. */
export const course = (surface) => spoken(segments(surface).filter((run) => run.state !== "unknown"));

/** The first hour of the frozen stretch that slot k is in. */
export function frozenSince(surface, k) {
  let start = k;
  while (start > 0 && frozen(Number(surface[start - 1]))) start -= 1;
  return start;
}

/** A day's surface on one zone, in words. */
export function sentence(surface, firstValid, hasTerrain) {
  if (!hasTerrain) return text.noSteep;
  const runs = segments(surface);
  const known = runs.filter((r) => r.state !== "unknown");
  if (!known.length) return text.noHours;
  const at = (k) => clock(slotStart(k, firstValid));
  const out = [];
  if (runs[0].state === "unknown") out.push(text.noHoursBefore(at(known[0].from)));
  if (known.length === 1) out.push(text.stays(known[0].state));
  else {
    const said = spoken(known);
    said.forEach((run, i) => {
      if (i === 0) out.push(text.until(run.state, at(run.to)));
      else if (frozen(run.state) && said[i - 1].state >= SOFT) out.push(text.refreezes(at(frozenSince(surface, run.from))));
      else out.push(text.from(run.state, at(run.from)));
    });
  }
  if (runs.at(-1).state === "unknown") out.push(text.noHoursAfter(at(runs.at(-1).from)));
  return out.join(" ");
}
