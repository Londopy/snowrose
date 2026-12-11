import { dayOf, daysBefore } from "./time.js";

export const DATA_URL = "https://raw.githubusercontent.com/Londopy/snowrose/data/";
const TIMEOUT_MS = 15000;
const PAST_DAYS = 14;
const HOUR = 3600e3;

/** A published file that could not be had. reason is "missing", "timeout", "unreachable", "status" or "unreadable". */
export class DataError extends Error {
  constructor(file, reason) {
    super(`${file}: ${reason}`);
    this.name = "DataError";
    this.file = file;
    this.reason = reason;
  }
}

function defaultBase() {
  return import.meta.env?.VITE_DATA_URL || DATA_URL;
}

async function get(base, file) {
  let response;
  try {
    response = await fetch(base + file, { signal: AbortSignal.timeout(TIMEOUT_MS) });
  } catch (err) {
    throw new DataError(file, err.name === "TimeoutError" ? "timeout" : "unreachable");
  }
  if (response.status === 404) throw new DataError(file, "missing");
  if (!response.ok) throw new DataError(file, "status");
  try {
    return await response.json();
  } catch {
    throw new DataError(file, "unreadable");
  }
}

// a file the view can do without reads as null
function optional(promise) {
  return promise.catch((err) => {
    if (err instanceof DataError) return null;
    throw err;
  });
}

function pastDays(base, area, before, seasonStart) {
  // no day file exists from before the season, so none is asked for
  const first = seasonStart ? dayOf(seasonStart) : "";
  const days = daysBefore(before, PAST_DAYS);
  return Promise.all(days.map((day) => (day < first ? null : optional(get(base, `days/${area}/${day}.json`)))));
}

const stampPath = (time) => `${time.slice(0, 10)}/${time.slice(11, 13)}.json`;

/** A few numbers for every area at its newest hour. */
export const loadOverview = (base = defaultBase()) => get(base, "overview.json");

/** The newest hour, the newest outlook, the run status and the 14 days before the outlook's first. */
export async function load(area, base = defaultBase()) {
  const [status, hour, outlook] = await Promise.all([
    optional(get(base, "status.json")),
    get(base, `out/${area}/latest.json`),
    get(base, `outlook/${area}/latest.json`),
  ]);
  const days = await pastDays(base, area, outlook.days[0].day, outlook.season_start);
  return { status, hour, outlook, days };
}

/** What was published for the hour ending at `at` ("YYYY-MM-DDTHH:00Z"): its hour file, the newest
 *  outlook kept at or before it (null if none was), that local day's file and the 14 before it.
 *  latest is today's outlook, for the peak names and lines an old hour file does not carry. */
export async function loadAt(area, at, base = defaultBase()) {
  const [hour, latest, index] = await Promise.all([
    get(base, `out/${area}/${stampPath(at)}`),
    get(base, `outlook/${area}/latest.json`),
    optional(get(base, `outlook/${area}/index.json`)),
  ]);
  const kept = index?.issued.filter((issued) => issued <= at).at(-1);
  const day = dayOf(Date.parse(at) - HOUR);
  const [outlook, today, days] = await Promise.all([
    kept ? optional(get(base, `outlook/${area}/${stampPath(kept)}`)) : null,
    optional(get(base, `days/${area}/${day}.json`)),
    pastDays(base, area, day, latest.season_start),
  ]);
  return { hour, outlook, latest, today, days };
}
