import { fmt, next as text, page } from "./copy.js";
import { h, s } from "./dom.js";
import { clock, dayAt } from "./time.js";
import { compass, fahrenheit, feet, inches, inchesOfSnow, mph } from "./units.js";

const HOUR = 3600e3;
// the chart is always this wide, so a short outlook shows as a gap and not as a stretched one
const SPAN = 48;
// the files round to a tenth of a millimetre, so precipitation less snow can leave that much behind
const ROUNDING_MM = 0.1;

/** The forecast for one peak and band in the page's units, an entry per hour. */
export function hours(outlook, slug, band) {
  const f = outlook.forecast;
  const peak = f.peaks[slug];
  return f.valid.map((valid, i) => {
    const snowMm = peak.snow_mm[i][band];
    const left = peak.precip_mm[i] - snowMm;
    return {
      valid,
      lead: f.lead_h[i],
      tempF: fahrenheit(peak.t_c[i][band]),
      windMph: mph(peak.wind_ms[i]),
      from: compass(peak.wind_from_deg[i]),
      cloud: peak.cloud_pct[i],
      snowLevelFt: feet(peak.snow_level_m[i]),
      snowMm,
      rainMm: left > ROUNDING_MM + 1e-9 ? Number(left.toFixed(1)) : 0,
    };
  });
}

function sentence(hour) {
  const end = Date.parse(hour.valid);
  const wet = [];
  if (hour.snowMm > 0) wet.push(text.snow(fmt.snow(inchesOfSnow(hour.snowMm), hour.snowMm)));
  if (hour.rainMm > 0) wet.push(text.rain(fmt.rain(inches(hour.rainMm))));
  if (wet.length) wet.push(text.level(page.feet(fmt.feet(Math.round(hour.snowLevelFt / 100) * 100))));
  const facts = [text.air(fmt.temp(hour.tempF)), text.windFrom(fmt.speed(hour.windMph), hour.from), text.cloud(fmt.percent(hour.cloud)),
    ...(wet.length ? wet : [text.noPrecip])];
  return text.readout(text.hour(dayAt(end - HOUR), clock(end - HOUR), clock(end)), facts, text.lead(hour.lead));
}

function bounds(values) {
  const lo = Math.floor(Math.min(...values) - 1);
  return [lo, Math.max(Math.ceil(Math.max(...values) + 1), lo + 2)];
}

const points = (values, [lo, hi]) => values.map((v, i) => `${i + 0.5},${(100 - ((v - lo) / (hi - lo)) * 100).toFixed(1)}`).join(" ");

function panel(name, top, bottom, count, marks, gap) {
  return h("div", { class: "panel" },
    h("div", { class: "scale" }, h("b", {}, name), h("span", {}, top), h("span", {}, bottom)),
    h("div", { class: "plot" },
      s("svg", { viewBox: `0 0 ${SPAN} 100`, preserveAspectRatio: "none", width: "100%", height: "100%", "aria-hidden": "true" }, ...marks),
      count < SPAN ? h("div", { class: "beyond", style: `left:${(count / SPAN) * 100}%` }, gap ? h("span", {}, gap) : null) : null,
      h("i", { class: "at" })));
}

function tempPanel(list) {
  const range = bounds(list.map((hour) => hour.tempF));
  const freezing = 100 - ((32 - range[0]) / (range[1] - range[0])) * 100;
  const inRange = freezing > 0 && freezing < 100;
  const root = panel(text.temp, fmt.temp(range[1]), fmt.temp(range[0]), list.length, [
    inRange ? s("line", { class: "freezing", x1: 0, x2: SPAN, y1: freezing, y2: freezing }) : null,
    s("polyline", { class: "trace", points: points(list.map((hour) => hour.tempF), range) }),
  ], text.none);
  // the label sits above its line unless the line is near the top of the plot
  if (inRange) root.querySelector(".plot").append(h("span", { class: freezing < 30 ? "mark under" : "mark", style: `top:${freezing}%` }, text.freezing));
  return root;
}

function precipPanel(list) {
  const top = Math.max(...list.map((hour) => hour.snowMm + hour.rainMm));
  if (top <= 0) return h("div", { class: "panel" }, h("div", { class: "scale" }, h("b", {}, text.precip)), h("p", { class: "dry" }, text.dry));
  const tall = (mm) => (mm / top) * 100;
  const bars = list.flatMap((hour, i) => (hour.snowMm + hour.rainMm > 0 ? [
    s("rect", { class: "snowfall", "data-hour": i, x: i + 0.1, width: 0.8, y: 100 - tall(hour.snowMm), height: tall(hour.snowMm) }),
    s("rect", { class: "rainfall", x: i + 0.1, width: 0.8, y: 100 - tall(hour.snowMm + hour.rainMm), height: tall(hour.rainMm) }),
  ] : []));
  return panel(text.precip, text.perHour(fmt.rain(inches(top))), "", list.length, bars, null);
}

function windPanel(list) {
  const range = [0, bounds(list.map((hour) => hour.windMph))[1]];
  return panel(text.wind, fmt.speed(range[1]), fmt.speed(0), list.length,
    [s("polyline", { class: "trace", points: points(list.map((hour) => hour.windMph), range) })], null);
}

function ticks(list) {
  const first = Date.parse(list[0].valid) - HOUR;
  const marks = [];
  for (let i = 0; i < SPAN; i += 1) {
    const time = clock(first + i * HOUR);
    if (time === "midnight") marks.push([i, dayAt(first + i * HOUR), null]);
    else if (time === "noon") marks.push([i, text.noon, "minor"]);
  }
  return h("div", { class: "panel hours", "aria-hidden": "true" }, h("span"),
    h("div", { class: "ticks" }, marks.map(([i, label, rank]) => h("span", { class: rank, style: `left:${(i / SPAN) * 100}%` }, label))));
}

/**
 * The hourly forecast as three small panels over one time axis, read with a slider.
 * list is from hours(); at is the hour shown first; onAt hears each move.
 */
export function chart(list, at, onAt) {
  const readout = h("p", { class: "readout" });
  // the thumb's centre runs from the first hour's middle to the last's, as the cursor does
  const slider = h("input", {
    type: "range", min: 0, max: list.length - 1, step: 1, "aria-label": text.slider, "data-key": "chart:hour",
    style: `width:calc(${((list.length - 1) / SPAN) * 100}% + var(--thumb));margin-left:calc(${(0.5 / SPAN) * 100}% - var(--thumb) / 2)`,
  });
  const plots = h("div", { class: "plots" }, tempPanel(list), precipPanel(list), windPanel(list), ticks(list));
  const end = Date.parse(list.at(-1).valid);
  const root = h("div", { class: "chart" }, h("h3", {}, text.chart), plots,
    h("div", { class: "panel" }, h("span"), slider), readout,
    list.length < SPAN ? h("p", { class: "stops hint" }, text.stops(clock(end), dayAt(end - HOUR))) : null);
  const show = (i) => {
    slider.value = i;
    slider.setAttribute("aria-valuetext", sentence(list[i]));
    readout.textContent = sentence(list[i]);
    root.style.setProperty("--at", i);
    onAt(i);
  };
  slider.addEventListener("input", () => show(Number(slider.value)));
  const point = (event) => {
    if (event.pointerType !== "mouse" && event.type === "pointermove") return;
    const box = plots.querySelector(".plot").getBoundingClientRect();
    const i = Math.floor(((event.clientX - box.left) / box.width) * SPAN);
    if (i >= 0 && i < list.length) show(i);
  };
  plots.addEventListener("pointermove", point);
  plots.addEventListener("pointerdown", point);
  show(Math.min(at, list.length - 1));
  return root;
}
