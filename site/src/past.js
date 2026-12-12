import { fmt, past as text } from "./copy.js";
import { h } from "./dom.js";
import { dayLabel } from "./time.js";
import { compass, fahrenheit, feet, inches, inchesOfSnow, mph } from "./units.js";

const ASPECTS = 8;
const FROZEN = /[34]/;
const THAWED = /[56]/;
const hundredFeet = (m) => fmt.feet(Math.round(feet(m) / 100) * 100);

/** How many of a band's steep aspects were both frozen and soft or wet in a day, and how many there are. */
export function turned(peakDay, band) {
  const steep = Array.from({ length: ASPECTS }, (_, a) => band * ASPECTS + a).filter((z) => peakDay.has_terrain[z]);
  return [steep.filter((z) => FROZEN.test(peakDay.surface[z]) && THAWED.test(peakDay.surface[z])).length, steep.length];
}

/** One day of the 14-day table for a peak and band, as the page writes it. */
export function column(summary, slug, band) {
  const peakDay = summary.peaks[slug];
  const w = peakDay.weather;
  return {
    snow: w.snow_mm[band] > 0 ? fmt.snow(inchesOfSnow(w.snow_mm[band]), w.snow_mm[band]) : fmt.none,
    rain: w.rain_mm[band] > 0 ? fmt.rain(inches(w.rain_mm[band])) : fmt.none,
    snowLevel: w.snow_level_m ? text.range(...w.snow_level_m.map(hundredFeet)) : text.dry,
    coldest: fmt.temp(fahrenheit(w.t_min_c[band])),
    warmest: fmt.temp(fahrenheit(w.t_max_c[band])),
    wind: fmt.speed(mph(w.wind_mean_ms)),
    top: text.windFrom(fmt.speed(mph(w.wind_max_ms)), compass(w.wind_from_deg)),
    turned: text.turned(...turned(peakDay, band)),
  };
}

/** The 14-day table: a column per day, oldest first; days are { day, summary } with a null summary for no file. */
export function pastTable(days, slug, band) {
  const rows = Object.keys(text.rows);
  const columns = days.map(({ day, summary }) => ({ day, cells: summary && column(summary, slug, band), part: summary?.forecast > 0 }));
  const cell = (row, i, { day, cells }) => {
    if (cells) return h("td", { "data-day": day, "data-row": row }, cells[row]);
    return i === 0 ? h("td", { class: "missing", rowspan: rows.length, "data-day": day }, h("span", {}, text.missing)) : null;
  };
  const table = h("table", { class: "past" },
    h("thead", {}, h("tr", {}, h("td"), columns.map(({ day, part }) => h("th", { scope: "col" },
      dayLabel(day), part ? h("small", {}, text.partForecast) : null)))),
    h("tbody", {}, rows.map((row, i) => h("tr", {}, h("th", { scope: "row" }, text.rows[row]), columns.map((col) => cell(row, i, col))))));
  return h("div", { class: "scroll", tabindex: 0, role: "region", "aria-label": text.region }, table);
}

const SNOW_BAR = 3.75;

/**
 * The 14 days as bars: each day's short words, its snow as a share of the snowiest day, and its air range
 * as percentages down one scale that also places the freezing line.
 */
export function chart(days, slug, band) {
  const known = days.filter(({ summary }) => summary).map(({ summary }) => summary.peaks[slug].weather);
  const most = Math.max(0, ...known.map((w) => w.snow_mm[band]));
  const pad = 3;
  const hi = Math.max(32, ...known.map((w) => fahrenheit(w.t_max_c[band]))) + pad;
  const lo = Math.min(32, ...known.map((w) => fahrenheit(w.t_min_c[band]))) - pad;
  const down = (f) => ((hi - f) / (hi - lo)) * 100;
  const cells = (summary) => {
    const w = summary.peaks[slug].weather;
    const [warm, cold] = [fahrenheit(w.t_max_c[band]), fahrenheit(w.t_min_c[band])];
    return {
      snow: w.snow_mm[band] > 0 ? text.chart.snow(inchesOfSnow(w.snow_mm[band])) : fmt.none,
      snowShare: most > 0 ? w.snow_mm[band] / most : 0,
      air: { top: down(warm), height: down(cold) - down(warm) },
      range: text.chart.range(warm, cold),
      wind: text.chart.wind(Math.round(mph(w.wind_max_ms)), compass(w.wind_from_deg)),
      turned: text.chart.turned(...turned(summary.peaks[slug], band)),
    };
  };
  return {
    freezing: down(32),
    days: days.map(({ day, summary }) => ({ day, part: summary?.forecast > 0, cells: summary ? cells(summary) : null })),
  };
}

const said = (label, value) => [h("span", { class: "vh" }, label, ": "), value];

function dayColumn({ day, part, cells }, freezing) {
  const [weekday, ...date] = dayLabel(day).split(" ");
  const head = h("p", { class: "when" }, h("strong", {}, weekday), " ", date.join(" "), part ? h("small", {}, text.partForecast) : null);
  if (!cells) return h("li", { class: "dcol gap", "data-day": day }, head, h("p", { class: "nofile" }, text.missing));
  return h("li", { class: "dcol", "data-day": day }, head,
    h("p", { class: "snow" }, h("span", {}, said(text.chart.rows.snow, cells.snow)),
      h("i", { style: `height:${(cells.snowShare * SNOW_BAR).toFixed(2)}rem` })),
    h("div", { class: "air", "aria-hidden": "true" }, h("i", { class: "zero", style: `top:${freezing.toFixed(1)}%` }),
      h("i", { class: "span", style: `top:${cells.air.top.toFixed(1)}%;height:${cells.air.height.toFixed(1)}%` })),
    h("p", {}, said(text.chart.rows.range, cells.range)),
    h("p", {}, said(text.chart.rows.wind, cells.wind)),
    h("p", {}, said(text.chart.rows.turned, cells.turned)));
}

/** The 14 days as a strip of bars, a column a day, oldest first. */
export function pastChart(days, slug, band) {
  const made = chart(days, slug, band);
  const rows = text.chart.rows;
  return h("div", { class: "scroll", tabindex: 0, role: "region", "aria-label": text.chart.region },
    h("div", { class: "days" },
      h("div", { class: "dcol names", "aria-hidden": "true" }, h("p", { class: "when" }), h("p", { class: "snow" }, rows.snow),
        h("div", { class: "air" }, rows.air), h("p", {}, rows.range), h("p", {}, rows.wind), h("p", {}, rows.turned)),
      h("ol", {}, made.days.map((day) => dayColumn(day, made.freezing)))));
}

/** The 14 days in a line: the day with the most new snow, and the coldest. */
export function pastTake(days, slug, band) {
  const known = days.filter(({ summary }) => summary).map(({ day, summary }) => ({ day, w: summary.peaks[slug].weather }));
  if (!known.length) return "";
  const most = known.reduce((a, b) => (b.w.snow_mm[band] > a.w.snow_mm[band] ? b : a));
  const coldest = known.reduce((a, b) => (b.w.t_min_c[band] < a.w.t_min_c[band] ? b : a));
  const snow = most.w.snow_mm[band];
  return [
    snow > 0 ? text.mostSnow(fmt.snow(inchesOfSnow(snow), snow), dayLabel(most.day)) : text.noSnow,
    text.coldestOn(fmt.temp(fahrenheit(coldest.w.t_min_c[band])), dayLabel(coldest.day)),
  ].join(" ");
}
