import { fmt, why as text } from "./copy.js";
import { zone } from "./concern.js";
import { dayLabel } from "./time.js";
import { compass, fahrenheit, inches, inchesOfSnow, mph } from "./units.js";

const LOADED_DAYS = 14;

const weather = (day, slug) => day.peaks[slug].weather;

function storm(slug, band, past, today) {
  const fell = [...past.slice(-2), today].filter((d) => d && weather(d, slug).snow_mm[band] > 0);
  if (!fell.length) return [{ label: text.newSnow, value: fmt.none }];
  const mm = fell.reduce((sum, d) => sum + weather(d, slug).snow_mm[band], 0);
  return [
    { label: text.newSnow, value: fmt.snow(inchesOfSnow(mm), mm) },
    { label: text.began, value: dayLabel(fell[0].day) },
  ];
}

function wind(slug, aspect, past, today) {
  const days = [past.at(-1), today].filter(Boolean);
  const top = days.reduce((a, b) => (weather(b, slug).wind_max_ms > weather(a, slug).wind_max_ms ? b : a));
  const { wind_max_ms: speed, wind_from_deg: from } = weather(top, slug);
  const turn = (((aspect * 45 - from - 180) % 360) + 360) % 360;
  // wind drops its snow on slopes facing within a quarter turn of downwind
  const lee = Math.min(turn, 360 - turn) <= 90;
  return [
    { label: text.strongest, value: fmt.speed(mph(speed)) },
    { label: text.blewFrom, value: compass(from) },
    { label: text.aspect, value: lee ? text.lee : text.notLee },
  ];
}

function wet(slug, band, today) {
  const w = weather(today, slug);
  return [
    { label: text.warmest, value: fmt.temp(fahrenheit(w.t_max_c[band])) },
    { label: text.rain, value: w.rain_mm[band] > 0 ? fmt.rain(inches(w.rain_mm[band])) : fmt.none },
    { label: text.cloud, value: fmt.percent(w.cloud_pct) },
  ];
}

function persistent(slug, z, past, today, lines) {
  let since = today.day;
  let i = past.length - 1;
  while (i >= 0 && past[i] && past[i].peaks[slug].persistent[z] >= lines.watch) {
    since = past[i].day;
    i -= 1;
  }
  const whole = i < 0 && past.length >= LOADED_DAYS;
  return [{ label: text.atWatch, value: whole ? text.atLeast(past.length) : text.since(dayLabel(since)) }];
}

/** The numbers behind one problem on one zone: past is the days before today, oldest first, with
 *  null where a day has no file; lines are the outlook's levels. */
export function why(problem, slug, band, aspect, past, today, lines) {
  if (problem === "storm") return storm(slug, band, past, today);
  if (problem === "wind") return wind(slug, aspect, past, today);
  if (problem === "wet") return wet(slug, band, today);
  return persistent(slug, zone(band, aspect), past, today, lines);
}
