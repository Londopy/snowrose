import { dayOf, daysBefore } from "./time.js";

const PAST = 14;

/** What the page shows for the newest run, at the viewer's time. */
export function liveView({ status, hour, outlook, days }, now) {
  const files = daysBefore(outlook.days[0].day, PAST).map((day, i) => [day, days[i]]);
  const known = new Map([...files, ...outlook.days.map((d) => [d.day, d])]);
  const day = dayOf(now);
  return {
    now,
    status,
    hour,
    outlook,
    head: outlook,
    issued: outlook.issued,
    day,
    today: known.get(day) ?? null,
    next: outlook.days.filter((d) => d.day > day),
    past: daysBefore(day, PAST).map((name) => ({ day: name, summary: known.get(name) ?? null })),
  };
}
