import { dayOf, daysAfter, daysBefore } from "./time.js";

const PAST = 14;
// 48 hours of forecast never reach past the second day after today
const NEXT = 2;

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
    next: daysAfter(day, NEXT).map((name) => ({ day: name, summary: outlook.days.find((d) => d.day === name) ?? null })),
    past: daysBefore(day, PAST).map((name) => ({ day: name, summary: known.get(name) ?? null })),
  };
}
