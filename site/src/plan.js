import { LEVELS, plan as text, short, timeline } from "./copy.js";
import { covered, frozen, ordered, SHADE, SUN, thawed } from "./short.js";
import { clock, slotStart } from "./time.js";
import { course, frozenSince } from "./timeline.js";

const SLOTS = 24;

// one zone's state at each hour as the timeline speaks it: blips skipped, a refreeze from its first frozen hour, null with no file
function hourly(hours) {
  const out = Array(SLOTS).fill(null);
  const runs = course(hours);
  runs.forEach((run, i) => {
    const next = runs[i + 1];
    out.fill(run.state, run.from, next?.from ?? run.to);
    if (!next || !thawed(run.state) || !frozen(next.state)) return;
    for (let k = frozenSince(hours, next.from); k < next.from; k += 1) out[k] = Number(hours[k]);
  });
  return out.map((state, k) => (hours[k] === "-" ? null : state));
}

// the thaw in words: which slopes go soft or wet, what the others are meanwhile, and whether the slopes keep the same hours
function thaw(slopes, steep, { first, last, lead, end, gaps }, at) {
  const hot = ({ row }) => row.some((state, k) => k >= first && k < last && thawed(state));
  const [warm, cold] = [slopes.filter(hot), slopes.filter((slope) => !hot(slope))];
  const is = (group) => warm.length === steep(group).length && warm.every(({ name }) => group.includes(name));
  const kinds = ordered(warm.flatMap(({ row }) => row.slice(first, last).filter(thawed)));
  const others = ordered(cold.flatMap(({ row }) => row.slice(first, last).filter((state) => state != null)));
  let where = text.facing(warm.map(({ name }) => name));
  let rest = text.others(others);
  if (!cold.length) where = text.everywhere;
  else if (is(SUN)) [where, rest] = [text.sunny, text.inShade(others)];
  else if (is(SHADE)) [where, rest] = [text.shady, text.inSun(others)];
  const hours = warm.map(({ row }) => row.map((state, k) => (thawed(state) ? k : -1)).filter((k) => k >= first && k < last));
  const [starts, ends] = [hours.map((list) => list[0]), hours.map((list) => list.at(-1) + 1)];
  const spread = (list, edge) => (Math.min(...list) < Math.max(...list) && !edge ? short.span(at(Math.min(...list)), at(Math.max(...list))) : null);
  const stops = gaps || hours.some((list) => list.length < list.at(-1) + 1 - list[0]);
  return text.held(kinds, stops, where, cold.length ? rest : null,
    spread(starts, lead > 0 && first === lead), spread(ends, end < SLOTS && last === end));
}

/**
 * A day on one band in at most three stretches: before the first slope softens, while any is soft or wet, and after.
 * The thaw names the slopes it is on. Hours with no file are named and not spoken for.
 */
export function stretches(day, band, aspects, firstValid) {
  const zone = (name) => band * aspects.length + aspects.indexOf(name);
  const steep = (group) => group.filter((name) => day.has_terrain[zone(name)]);
  const slopes = steep([...SUN, ...SHADE]).map((name) => ({ name, row: hourly(day.surface[zone(name)]) }));
  if (!slopes.length) return [text.noSteep];
  const known = [...Array(SLOTS).keys()].filter((k) => slopes.some(({ row }) => row[k] != null));
  if (!known.length) return [timeline.noHours];
  const [lead, end] = [known[0], known.at(-1) + 1];
  const at = (k) => clock(slotStart(k, firstValid));
  const over = (list, from, to) => ordered(list.flatMap(({ row }) => row.slice(from, to).filter((state) => state != null)));
  const any = known.filter((k) => slopes.some(({ row }) => thawed(row[k])));
  const lines = [];
  if (!any.length) lines.push(text.allDay(over(slopes, lead, end), covered(lead, SLOTS - end, at)));
  else {
    const [first, last] = [any[0], any.at(-1) + 1];
    let span = lead === 0 && end === SLOTS ? text.whole : text.known;
    if (first > lead && last < end) span = text.between(at(first), at(last));
    else if (last < end) span = text.until(at(last));
    else if (first > lead) span = text.from(at(first));
    if (first > lead) lines.push(text.before(at(first), over(slopes, lead, first)));
    lines.push(text.window(span, thaw(slopes, steep, { first, last, lead, end, gaps: any.length < last - first }, at)));
    if (last < end) {
      const then = over(slopes, last, end);
      lines.push(then.every(frozen) ? text.refrozen(at(last)) : text.after(at(last), then));
    }
  }
  if (lead > 0) lines.unshift(timeline.noHoursBefore(at(lead)));
  if (end < SLOTS) lines.push(timeline.noHoursAfter(at(end)));
  return lines;
}

/**
 * What the day's conditions on one band are, for someone who has not met them: a line for each surface on steep
 * ground as the timeline speaks it, the commonest first, then one for each raised concern. entries are the day's levels,
 * or null when they were not kept.
 */
export function meanings(day, band, aspects, entries) {
  const hours = new Map();
  aspects.forEach((_, a) => {
    const z = band * aspects.length + a;
    if (!day.has_terrain[z]) return;
    for (const mark of hourly(day.surface[z])) if (mark != null) hours.set(mark, (hours.get(mark) ?? 0) + 1);
  });
  const lines = [...hours].sort((a, b) => b[1] - a[1]).map(([state]) => ({ state, text: text.surface[state] }));
  if (!entries) return [...lines, { text: short.noDay }];
  const raised = entries.filter(({ word }) => word !== LEVELS[0]).map((entry) => ({
    text: text.problem[entry.key],
    level: text.level(entry.name, entry.word, entry.aspects?.length ? short.onSlopes(entry.aspects) : entry.where),
  }));
  return [...lines, ...raised];
}
