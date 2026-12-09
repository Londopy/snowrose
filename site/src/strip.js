import { SURFACE, today as text } from "./copy.js";
import { h, s } from "./dom.js";
import { clock, slotStart } from "./time.js";
import { segments, sentence } from "./timeline.js";

const HOUR = 3600e3;
const SLOTS = 24;
const ORDER = ["E", "SE", "S", "SW", "W", "NW", "N", "NE"];
const TICKS = [0, 6, 12, 18];
const pct = (k) => `${(k / SLOTS) * 100}%`;

// the slots carry what each hour is; they are not painted
function slots(surface, firstValid, issued, steep) {
  const first = slotStart(0, firstValid).getTime();
  return [...surface].map((c, k) => {
    const known = c !== "-";
    const forecast = known && first + (k + 1) * HOUR > Date.parse(issued);
    const hours = [clock(first + k * HOUR), clock(first + (k + 1) * HOUR)];
    return s("rect", { class: "slot", x: pct(k), width: pct(1), height: "100%", "data-slot": k, "data-state": c, "data-forecast": forecast },
      known && steep ? s("title", {}, (forecast ? text.slotForecast : text.slot)(...hours, SURFACE[c])) : null);
  });
}

// the 24 hours of one zone's day: its states, the forecast hours hatched, and the time now
function bar(surface, firstValid, issued, now, steep) {
  const cells = slots(surface, firstValid, issued, steep);
  const hatched = cells.filter((cell) => cell.hasAttribute("data-forecast")).map((cell) => Number(cell.dataset.slot));
  const known = segments(surface).filter((run) => run.state !== "unknown");
  const runs = steep ? known : [];
  const at = (now - slotStart(0, firstValid)) / HOUR;
  // one face per run, so a state reads as one piece; the slots lie over them for their hover text
  const faces = known.map((run) => s("rect", {
    x: pct(run.from), width: pct(run.to - run.from), height: "100%", fill: steep ? `url(#p-s${run.state})` : "url(#p-flat)",
  }));
  return h("div", { class: "bar", "aria-hidden": "true" },
    s("svg", { width: "100%", height: "100%" },
      ...faces,
      hatched.length ? s("rect", { class: "hatch", x: pct(hatched[0]), width: pct(hatched.length), height: "100%", fill: "url(#p-fc)" }) : null,
      ...runs.slice(1).map((run) => s("line", { class: "cut", x1: pct(run.from), x2: pct(run.from), y1: 0, y2: "100%" })),
      s("rect", { class: "edge", width: "100%", height: "100%" }),
      ...cells),
    runs.map((run) => {
      // a run the marker falls in is named on the longer side of it, so the name is never cut
      const cut = at > run.from && at < run.to;
      const [from, to] = cut ? (at - run.from >= run.to - at ? [run.from, at] : [at, run.to]) : [run.from, run.to];
      return h("span", { class: `run s${run.state} n${SURFACE[run.state].length}`, style: `left:${pct(from)};width:${pct(to - from)}` },
        h("span", { class: "lab" }, SURFACE[run.state]));
    }),
    at >= 0 && at < SLOTS ? h("i", { class: "nowline", style: `left:${pct(at)}`, "data-now-slot": Math.floor(at) }) : null);
}

/**
 * One day on one band: a row per aspect, east first, each with its 24-hour bar and its sentence.
 * `day` is one peak's entry in a day summary; hours valid after `issued` are forecast.
 */
export function dayRows({ id, day, band, aspects, firstValid, issued, now, picked, onAspect }) {
  return h("ol", { class: "rows" }, ORDER.map((name) => {
    const a = aspects.indexOf(name);
    const z = band * aspects.length + a;
    const steep = day.has_terrain[z];
    return h("li", { class: "row" },
      h("button", {
        class: "aspect", type: "button", disabled: !steep, "aria-pressed": String(a === picked), "aria-label": text.aspect(name),
        "data-key": `${id}:${name}`, onclick: () => onAspect(a),
      }, name),
      bar(day.surface[z], firstValid, issued, now, steep),
      h("p", { class: "say" }, sentence(day.surface[z], firstValid, steep)));
  }));
}

/** Clock labels under a day's bars, from the instants themselves. */
export function axis(firstValid) {
  return h("div", { class: "axis", "aria-hidden": "true" }, h("span"),
    h("div", { class: "ticks" }, TICKS.map((k) => h("span", { style: `left:${pct(k)}` }, clock(slotStart(k, firstValid))))));
}
