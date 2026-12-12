import { LEVELS, plan as text, short, timeline } from "./copy.js";
import { covered, frozen, ordered, SHADE, SUN, thawed } from "./short.js";
import { clock, slotStart } from "./time.js";
import { course, frozenSince } from "./timeline.js";

const SLOTS = 24;

// one zone's state at each hour as the timeline speaks it: blips skipped, a refreeze from its first frozen hour, null with no file
function hourly(hours) {
  const out = Array(SLOTS).fill(null);
  const runs = course(hours);
  for (const run of runs) out.fill(run.state, run.from, run.to);
  runs.forEach((run, i) => {
    const next = runs[i + 1];
    if (!next || !thawed(run.state) || !frozen(next.state)) return;
    for (let k = frozenSince(hours, next.from); k < next.from; k += 1) out[k] = Number(hours[k]);
  });
  return out.map((state, k) => (hours[k] === "-" ? null : state));
}

/**
 * A day on one band in at most three stretches: before the first slope softens, while any is soft or wet, and after.
 * Sun-facing and shaded slopes are told apart inside the thaw. Hours with no file are named and not spoken for.
 */
export function stretches(day, band, aspects, firstValid) {
  const zone = (name) => band * aspects.length + aspects.indexOf(name);
  const side = (group) => group.filter((name) => day.has_terrain[zone(name)]).map((name) => hourly(day.surface[zone(name)]));
  const [sun, shade] = [side(SUN), side(SHADE)];
  const all = [...sun, ...shade];
  if (!all.length) return [text.noSteep];
  const known = [...Array(SLOTS).keys()].filter((k) => all.some((row) => row[k] != null));
  if (!known.length) return [timeline.noHours];
  const [lead, end] = [known[0], known.at(-1) + 1];
  const at = (k) => clock(slotStart(k, firstValid));
  const over = (rows, from, to, keep = () => true) => ordered(rows.flatMap((row) => row.slice(from, to).filter((state) => state != null && keep(state))));
  const hot = (rows) => known.filter((k) => rows.some((row) => thawed(row[k])));
  const any = hot(all);
  const lines = [];
  if (!any.length) lines.push(text.allDay(over(all, lead, end), covered(lead, SLOTS - end, at)));
  else {
    const [first, last] = [any[0], any.at(-1) + 1];
    const [sunHot, shadeHot] = [hot(sun), hot(shade)];
    const kinds = (rows) => over(rows, first, last, thawed);
    const rest = (rows) => over(rows, first, last, (state) => !thawed(state));
    let held;
    if (!shadeHot.length) held = text.sun(kinds(sun), rest(shade));
    else if (!sunHot.length) held = text.shade(kinds(shade), rest(sun));
    else if (shadeHot[0] === first && shadeHot.at(-1) + 1 === last) held = text.both(kinds(all));
    else held = text.shadePart(kinds(all), at(shadeHot[0]), at(shadeHot.at(-1) + 1));
    if (any.length < last - first) held = text.onOff(held);
    let span = lead === 0 && end === SLOTS ? text.whole : text.known;
    if (first > lead && last < end) span = text.between(at(first), at(last));
    else if (last < end) span = text.until(at(last));
    else if (first > lead) span = text.from(at(first));
    if (first > lead) lines.push(text.before(at(first), over(all, lead, first)));
    lines.push(text.window(span, held));
    if (last < end) {
      const then = over(all, last, end);
      lines.push(then.every(frozen) ? text.refrozen(at(last)) : text.after(at(last), then));
    }
  }
  if (lead > 0) lines.unshift(timeline.noHoursBefore(at(lead)));
  if (end < SLOTS) lines.push(timeline.noHoursAfter(at(end)));
  return lines;
}

/**
 * What the day's conditions on one band are, for someone who has not met them: a line for each surface on steep
 * ground at any known hour, the commonest first, then one for each raised concern. entries are the day's levels,
 * or null when they were not kept.
 */
export function meanings(day, band, aspects, entries) {
  const hours = new Map();
  aspects.forEach((_, a) => {
    const z = band * aspects.length + a;
    if (!day.has_terrain[z]) return;
    for (const mark of day.surface[z]) if (mark !== "-") hours.set(Number(mark), (hours.get(Number(mark)) ?? 0) + 1);
  });
  const lines = [...hours].sort((a, b) => b[1] - a[1]).map(([state]) => ({ state, text: text.surface[state] }));
  if (!entries) return [...lines, { state: null, text: short.noDay }];
  const raised = entries.filter(({ word }) => word !== LEVELS[0]).map((entry) => ({
    state: null, text: text.problem[entry.key],
    level: text.level(entry.name, entry.word, entry.aspects?.length ? short.onSlopes(entry.aspects) : entry.where),
  }));
  return [...lines, ...raised];
}
