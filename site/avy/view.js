// What the page shows, worked out from the published files. No DOM here.
import { hourOf } from "../src/time.js";

const HOUR = 3600e3;
const DAY = 24 * HOUR;
// days are cut at standard time all winter, as the files cut them
const STANDARD = 8;
export const BANDS = ["below", "near", "above"];

/** When a day begins and ends. Until it begins, today is the day about to start: that is the one people are planning for. */
export function span(day, startH) {
  const start = Date.parse(`${day}T00:00Z`) + (STANDARD + startH) * HOUR;
  return [new Date(start), new Date(start + DAY)];
}

export const after = (day, n) => new Date(Date.parse(`${day}T12:00Z`) + n * DAY).toISOString().slice(0, 10);

const none = (why) => ({ level: 0, low: 0, high: 0, why });

function cell(doc, day, band, old) {
  if (!(band in doc.heights_m)) return null;
  const found = doc.days.find((d) => d.day === day)?.bands[band];
  const why = old ? "old" : "none";
  if (!found) return { band, height: doc.heights_m[band], storm: none(why), model: none(why), problems: [], behind: null };
  return { band, height: doc.heights_m[band], ...found, ...(old ? { storm: none("old"), model: none("old"), problems: [] } : {}) };
}

/** Whether a file has the parts the page reads. */
export const whole = (doc) => Array.isArray(doc?.days) && Boolean(doc.heights_m) && !Number.isNaN(Date.parse(doc.newest));

/** One row per area. docs maps an area to its file, or null for one that could not be read. */
export function board(areas, docs, { now, tomorrow = false }) {
  const read = Object.values(docs).filter(Boolean);
  const newest = read.map((d) => d.newest).sort()[0];
  const age = newest ? (now - Date.parse(newest)) / HOUR : null;
  const today = hourOf(now).day;
  const day = after(today, tomorrow ? 1 : 0);
  const rows = areas.map(({ area, name }) => {
    const doc = docs[area];
    if (!doc) return { area, name, missing: true, cells: [] };
    // written so that a time that cannot be read counts as old
    const old = !((now - Date.parse(doc.newest)) / HOUR <= doc.stale_after_h);
    const at = doc.days.findIndex((d) => d.day === day);
    return {
      area,
      name,
      missing: false,
      old,
      cells: BANDS.map((band) => cell(doc, day, band, old)),
      forecastH: doc.days[at]?.forecast_h ?? null,
      week: doc.days.filter((d) => d.day < today).slice(-7),
    };
  });
  const cells = rows.flatMap((r) => r.cells.filter(Boolean));
  const top = Math.max(0, ...cells.map((c) => c.storm.level));
  const quiet = (r) => r.missing || r.cells.every((c) => !c || ["old", "none"].includes(c.storm.why));
  return {
    today,
    day,
    span: span(day, read[0]?.day_start_h ?? 7),
    newest,
    age,
    rows,
    old: rows.some((r) => !r.missing) && rows.every((r) => r.missing || r.old),
    notYet: tomorrow && cells.length > 0 && cells.every((c) => c.storm.why === "none"),
    top,
    silent: rows.filter(quiet).map((r) => r.name),
    topAreas: rows.filter((r) => r.cells.some((c) => c && c.storm.level === top)).map((r) => r.name),
    anyLow: cells.some((c) => c.storm.level === 1 || c.model.level === 1),
  };
}

/** The highest storm level of a day over an area's bands, 0 for none. */
export const dayTop = (day) => Math.max(0, ...Object.values(day.bands).map((b) => b.storm.level));

/** Steep zones of an area that are ice at Snowrose's newest hour, or null when that is old or unread. */
export function iceOf(overview, area, now) {
  const found = overview?.areas?.[area];
  if (!found?.valid || !Array.isArray(found.ice) || (now - Date.parse(found.valid)) / HOUR > 6) return null;
  return { count: found.ice[0], of: found.ice[1] };
}

/** The numbers the summary is written from: where most snow fell, the wind there, the warmth, and where the two methods differ. */
export function facts(b) {
  const cells = b.rows.flatMap((r) => (r.old ? [] : r.cells).filter((c) => c?.behind).map((c) => ({ ...c, name: r.name })));
  if (!cells.length || b.old) return null;
  const most = (key) => cells.reduce((top, c) => (c.behind[key] > top.behind[key] ? c : top));
  const rated = cells.filter((c) => c.storm.level && c.model.level);
  const snow = most("snow_3d_mm");
  const wind = most("wind_max_ms");
  return {
    snow: { name: snow.name, mm: snow.behind.snow_3d_mm },
    wind: { name: wind.name, ms: wind.behind.wind_max_ms },
    rain: [...new Set(cells.filter((c) => c.behind.rain_mm >= 1).map((c) => c.name))],
    warm: [...new Set(cells.filter((c) => c.storm.level && c.behind.t_min_c > 0).map((c) => c.name))],
    differ: [...new Set(rated.filter((c) => c.storm.level !== c.model.level).map((c) => c.name))],
    rated: rated.length,
    bare: cells.filter((c) => c.storm.why === "bare").length,
    of: cells.length,
  };
}
