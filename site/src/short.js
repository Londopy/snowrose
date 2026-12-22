import { LEVELS, short as text, timeline } from "./copy.js";
import { clock, slotStart } from "./time.js";
import { course, frozenSince } from "./timeline.js";

export const SUN = ["E", "SE", "S", "SW"];
export const SHADE = ["W", "NW", "N", "NE"];

const SLOTS = 24;
// how states are listed: the frozen ones first, bare ground last
const ORDER = [4, 3, 2, 1, 5, 6, 0];
export const thawed = (state) => state === 5 || state === 6;
export const frozen = (state) => state === 3 || state === 4;
export const ordered = (list) => [...new Set(list)].sort((a, b) => ORDER.indexOf(a) - ORDER.indexOf(b));

/** The newest hour on one band: the commonest surface and its aspects, then the others. */
export function nowCard(surface, hasTerrain, band, aspects) {
  const zone = (a) => band * aspects.length + a;
  const steep = aspects.filter((_, a) => hasTerrain[zone(a)]);
  const flat = aspects.filter((_, a) => !hasTerrain[zone(a)]);
  const groups = ordered(steep.map((name) => surface[zone(aspects.indexOf(name))]))
    .map((state) => ({ state, names: steep.filter((name) => surface[zone(aspects.indexOf(name))] === state) }))
    .sort((a, b) => b.names.length - a.names.length);
  const [top, ...rest] = groups;
  const all = top.names.length === steep.length;
  return {
    head: all ? text.onAll(top.state, steep.length) : text.on(top.state, top.names.length, steep.length),
    what: text.what(top.state),
    lines: [
      ...(all ? [] : [{ state: top.state, text: text.names(top.names) }]),
      ...rest.map(({ state, names }) => ({ state, text: text.also(state, names) })),
      ...(flat.length ? [{ state: null, text: text.noSteepOn(flat) }] : []),
    ],
  };
}

// one time, or the earliest and latest of several
function when(slots, at) {
  const [first, last] = [Math.min(...slots), Math.max(...slots)];
  return first === last ? text.about(at(first)) : text.span(at(first), at(last));
}

// what follows each aspect's last thaw: a refreeze, another state, or the end of the day
function after(goes) {
  const ends = goes.map(({ name, hours, runs }) => {
    const last = runs.findLastIndex((run) => thawed(run.state));
    const next = runs[last + 1];
    return { name, state: runs[last].state, to: runs[last].to, next, since: next && frozenSince(hours, next.from) };
  });
  return {
    back: ends.filter(({ next }) => next && frozen(next.state)),
    other: ends.filter(({ next }) => next && !frozen(next.state)),
    open: ends.filter(({ next, to }) => !next && to === SLOTS),
  };
}

// a thaw starts where a soft or wet run follows a known run that was neither; a day that begins thawed has none
function thawLines(goes, at, total) {
  const names = (list) => list.map(({ name }) => name);
  const early = goes.filter(({ runs }) => thawed(runs[0].state));
  const turning = goes.map(({ runs }) => runs.filter((run, i) => i > 0 && thawed(run.state) && !thawed(runs[i - 1].state)))
    .filter((turns) => turns.length);
  const lines = [];
  if (early.length) {
    const kinds = ordered(early.map(({ runs }) => runs[0].state));
    const first = Math.min(...early.map(({ runs }) => runs[0].from));
    lines.push({ state: kinds.at(-1), text: text.already(kinds, at(first), early.length < goes.length ? names(early) : null) });
  }
  if (turning.length) {
    const starts = turning.map((turns) => turns[0].from);
    const first = Math.min(...starts);
    const before = ordered(goes.flatMap(({ runs }) => runs.filter((run) => run.from < first && !thawed(run.state)).map((run) => run.state)));
    const kinds = ordered(goes.flatMap(({ runs }) => runs.filter((run, i) => i > 0 && thawed(run.state)).map((run) => run.state)));
    if (before.length) lines.push({ state: before[0], text: text.before(at(first), before) });
    lines.push({ state: kinds.at(-1), text: text.turns(when(starts, at), kinds) });
  }
  const { back, other, open } = after(goes);
  if (back.length) {
    const state = ordered(back.map(({ next }) => next.state))[0];
    lines.push({ state, text: text.refreezes(when(back.map(({ since }) => since), at), back.length < total ? names(back) : null) });
  }
  for (const state of ordered(other.map(({ next }) => next.state))) {
    const same = other.filter(({ next }) => next.state === state);
    const [from, to] = [Math.min(...same.map(({ next }) => next.from)), Math.max(...same.map(({ next }) => next.from))];
    lines.push({ state, text: from === to ? text.becomes(names(same), state, at(from)) : text.becomesBetween(names(same), state, at(from), at(to)) });
  }
  if (open.length) lines.push({ state: open[0].state, text: text.still(ordered(open.map(({ state }) => state)), names(open)) });
  return lines;
}

// the part of the day the rows cover, when it is not all of it: nothing is said about hours with no file
export function covered(leading, trailing, at) {
  if (leading > 0 && trailing > 0) return text.between(at(leading), at(SLOTS - trailing));
  if (leading > 0) return text.since(at(leading));
  return trailing > 0 ? text.upTo(at(SLOTS - trailing)) : undefined;
}

/**
 * One day on one band for a group of aspects, from the same runs the timeline speaks: how many thaw,
 * the earliest and latest hour they do, and the same for the refreeze. `day` is one peak's entry in a day summary.
 */
export function slopeCard(day, band, aspects, group, firstValid) {
  const zone = (name) => band * aspects.length + aspects.indexOf(name);
  const steep = group.filter((name) => day.has_terrain[zone(name)]);
  if (!steep.length) return { head: text.noSteep, names: null, lines: [] };
  const rows = steep.map((name) => ({ name, hours: day.surface[zone(name)], runs: course(day.surface[zone(name)]) }));
  if (rows.every(({ runs }) => !runs.length)) return { head: timeline.noHours, names: null, lines: [] };
  const at = (k) => clock(slotStart(k, firstValid));
  const unknown = (edge) => Math.max(...rows.map(({ hours }) => edge(hours)));
  const leading = unknown((hours) => hours.search(/[^-]/));
  const trailing = unknown((hours) => SLOTS - hours.replace(/-+$/, "").length);
  const part = covered(leading, trailing, at);
  const goes = rows.filter(({ runs }) => runs.some((run) => thawed(run.state)));
  const whole = goes.filter(({ runs }) => runs.every((run) => thawed(run.state)));
  const turns = goes.filter((row) => !whole.includes(row));
  const stays = rows.filter((row) => !goes.includes(row));
  const all = (list) => ordered(list.flatMap(({ runs }) => runs.map((run) => run.state)));
  const named = (list) => ({ state: all(list).at(-1), text: text.stays(list.map(({ name }) => name), all(list), part) });
  const lines = [];
  if (goes.length) {
    if (turns.length) lines.push(...thawLines(turns, at, goes.length));
    if (whole.length) lines.push(named(whole));
    if (stays.length) lines.push({ ...named(stays), state: all(stays)[0] });
  } else {
    const list = all(rows);
    lines.push({ state: list[0], text: list.length === 1 && !part ? timeline.stays(list[0]) : text.allDay(list, part) });
  }
  if (leading > 0) lines.unshift({ state: null, text: timeline.noHoursBefore(at(leading)) });
  if (trailing > 0) lines.push({ state: null, text: timeline.noHoursAfter(at(SLOTS - trailing)) });
  return {
    head: goes.length ? text.thaws(goes.length, rows.length) : text.noThaw(part),
    names: goes.length ? text.names(goes.map(({ name }) => name)) : null,
    lines,
  };
}

/** The day's levels on one band: the highest raised one first, the rest after it. entries are levelList's. */
export function concernCard(entries) {
  const raised = entries.filter(({ word }) => word !== LEVELS[0]).sort((a, b) => LEVELS.indexOf(b.word) - LEVELS.indexOf(a.word));
  const quiet = entries.filter(({ word }) => word === LEVELS[0]).map(({ name }) => name);
  if (!raised.length) return { head: text.noneRaised, lines: [text.quiet(quiet)] };
  const [top, ...rest] = raised;
  // the card names directions in words; the panels' own "on N, NE" is kept for entries that carry no list
  const where = (entry) => (entry.aspects?.length ? text.onSlopes(entry.aspects) : entry.where);
  return {
    head: text.raised(top.name, top.word),
    lines: [
      text.where(where(top), top.sure),
      ...rest.map((entry) => text.other(entry.name, entry.word, where(entry), entry.sure)),
      ...(quiet.length ? [text.quiet(quiet)] : []),
    ],
  };
}
