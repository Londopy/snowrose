import { dayOf, daysAfter, daysBefore } from "./time.js";

const PAST = 14;
// 48 hours of forecast never reach past the second day after today
const NEXT = 2;
const SLOTS = 24;
const HOUR = 3600e3;

const sameModel = (a, b) => Object.keys(a).length === Object.keys(b).length && Object.keys(a).every((key) => a[key] === b[key]);

// the ensemble's files are written after the run's and can be an hour behind, or missing; then they say nothing here
const forHour = (agree, hour) => (agree && agree.valid === hour.valid && sameModel(agree.model, hour.model) ? agree : null);

function forOutlook(agree, outlook) {
  const same = agree && agree.issued === outlook.issued && agree.hours === outlook.hours && sameModel(agree.model, outlook.model);
  return same ? agree : null;
}

/** What the page shows for the newest run, at the viewer's time. */
export function liveView({ status, hour, outlook, agree, agreeDays, days }, now) {
  const files = daysBefore(outlook.days[0].day, PAST).map((day, i) => [day, days[i]]);
  const known = new Map([...files, ...outlook.days.map((d) => [d.day, d])]);
  const day = dayOf(now);
  return {
    now,
    at: null,
    dayWhole: true,
    status,
    hour,
    outlook,
    agree: forHour(agree, hour),
    agreeDays: forOutlook(agreeDays, outlook),
    head: outlook,
    issued: outlook.issued,
    day,
    today: known.get(day) ?? null,
    next: daysAfter(day, NEXT).map((name) => ({ day: name, summary: outlook.days.find((d) => d.day === name) ?? null })),
    past: daysBefore(day, PAST).map((name) => ({ day: name, summary: known.get(name) ?? null })),
    ...behind(hour, (name) => known.get(name) ?? null),
  };
}

// the levels on the page are the newest hour's, so what lies behind them is that hour's day and the days before it
function behind(hour, find) {
  const day = dayOf(Date.parse(hour.valid) - HOUR);
  return { whyDay: find(day), whyPast: daysBefore(day, PAST).map(find) };
}

// A day as it stood at an hour: the hours run by then from its file, the rest from the outlook kept
// before that hour, or blank. The day-wide numbers are the kept outlook's, since the file's were
// written once the day was over.
function dayAsOf(file, kept, at) {
  const base = file ?? kept;
  if (!base) return null;
  const run = Math.max(0, Math.min(SLOTS, (Date.parse(at) - Date.parse(base.first_valid)) / HOUR + 1));
  const peaks = Object.fromEntries(Object.entries(base.peaks).map(([slug, peak]) => {
    const later = (z) => kept?.peaks[slug].surface[z].slice(run) ?? "-".repeat(SLOTS - run);
    return [slug, { ...(kept?.peaks[slug] ?? peak), surface: peak.surface.map((hours, z) => hours.slice(0, run) + later(z)) }];
  }));
  return { ...base, peaks };
}

/** What the page shows for a past hour, from loadAt's files: only what had been published by then. */
export function archiveView({ hour, outlook, latest, agree, today, days }, at) {
  const day = dayOf(Date.parse(at) - HOUR);
  const kept = outlook?.days.find((d) => d.day === day) ?? null;
  return {
    now: new Date(at),
    at,
    dayWhole: Boolean(kept),
    status: null,
    hour,
    outlook,
    agree: forHour(agree, hour),
    // only the newest outlook's agreement is published
    agreeDays: null,
    head: latest,
    issued: at,
    day,
    today: dayAsOf(today, kept, at),
    next: daysAfter(day, NEXT).map((name) => ({ day: name, summary: outlook?.days.find((d) => d.day === name) ?? null })),
    past: daysBefore(day, PAST).map((name, i) => ({ day: name, summary: days[i] })),
    whyDay: kept,
    whyPast: days,
  };
}
