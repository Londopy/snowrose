import "@fontsource/atkinson-hyperlegible-next/latin-400.css";
import "@fontsource/atkinson-hyperlegible-next/latin-600.css";
import "@fontsource/atkinson-hyperlegible-next/latin-700.css";
import "@fontsource/national-park/latin-700.css";
import "@fontsource/national-park/latin-800.css";
import "../src/style.css";
import "./avy.css";

import report from "../../docs/avy-socal.json" with { type: "json" };
import areas from "../src/areas.json" with { type: "json" };
import { getJson, loadOverview } from "../src/data.js";
import { h, s } from "../src/dom.js";
import { chevron, roseMark } from "../src/icons.js";
import { dayLabel } from "../src/time.js";
import * as copy from "./copy.js";
import * as view from "./view.js";

const MINUTE_MS = 60e3;
const REFRESH_MS = 10 * MINUTE_MS;
const LEVELS_URL = import.meta.env.VITE_AVY_DATA_URL || "./data/";

const app = document.getElementById("app");
// outside the part that is redrawn, or a reader would never be told it changed
const status = h("div", { class: "vh", role: "status" });
let docs = null;
let overview = null;
let tomorrow = false;
const opened = new Set();

/** Ink patterns for levels 1 to 5: open, dots, hatch, cross hatch, solid. */
function patterns() {
  const tile = (id, ...marks) => s("pattern", { id, width: 8, height: 8, patternUnits: "userSpaceOnUse" }, marks);
  const line = (d) => s("path", { d, stroke: "currentColor", "stroke-width": 1.6, fill: "none" });
  return s("svg", { class: "defs", width: 0, height: 0, "aria-hidden": "true" }, s("defs", {},
    tile("lv2", s("circle", { cx: 4, cy: 4, r: 1.3, fill: "currentColor" })),
    tile("lv3", line("M-2 2l4-4M0 8l8-8M6 10l4-4")),
    tile("lv4", line("M-2 2l4-4M0 8l8-8M6 10l4-4M-2 6l4 4M0 0l8 8M6-2l4 4"))));
}

function badge(level, small) {
  const size = small ? 28 : 56;
  const fill = level === 1 ? "none" : level === 5 ? "currentColor" : `url(#lv${level})`;
  return s("svg", { class: "av-badge", width: size, height: size, viewBox: "0 0 56 56", "aria-hidden": "true" },
    s("rect", { x: 1.5, y: 1.5, width: 53, height: 53, rx: 9, fill, stroke: "currentColor", "stroke-width": 2.5, "stroke-dasharray": "6 4" }),
    s("rect", { class: "av-chip-back", x: 14, y: 12, width: 28, height: 32, rx: 5 }),
    s("text", { x: 28, y: 37, "text-anchor": "middle" }, String(level)));
}

function levelBlock({ level, why }) {
  if (!level) return h("p", { class: "av-nolevel" }, copy.WHY[why]);
  return h("p", { class: "av-level" }, badge(level), h("span", {}, h("strong", {}, copy.SCALE[level]), h("small", {}, copy.board.simulated)));
}

function bandCell(cell) {
  if (!cell) return h("td", { class: "av-off" }, copy.board.unreached);
  const { band, height, storm, model } = cell;
  return h("td", {},
    h("span", { class: "av-bandname" }, copy.BANDS[band]),
    levelBlock(storm),
    storm.level || model.level ? h("p", { class: "av-second" }, copy.board.model(model.level)) : null,
    h("p", { class: "av-height" }, copy.board.height(height)));
}

/** An area's heights, or its one height and a word on why there are no others. */
function bandCells([below, near, above]) {
  if (below && !near && !above) return [bandCell(below), h("td", { class: "av-off av-one", colspan: 2 }, copy.board.one)];
  return [below, near, above].map(bandCell);
}

function iceCell(area, now) {
  const ice = view.iceOf(overview, area, now);
  return h("td", { class: "av-ice" }, h("span", { class: "av-bandname" }, copy.board.ice),
    ice ? h("p", { class: "av-icecount" }, h("strong", {}, copy.board.iceCount(ice.count, ice.of)), h("small", {}, copy.board.iceOf))
      : h("p", { class: "av-nolevel" }, copy.board.noIce));
}

function behindTable(row) {
  const { rows, ...say } = copy.behind;
  const cells = row.cells.filter((c) => c?.behind);
  if (!cells.length) return null;
  const line = (key, value) => h("tr", {}, h("th", { scope: "row" }, rows[key]), cells.map((c) => h("td", {}, value(c))));
  return h("table", { class: "av-why" },
    h("thead", {}, h("tr", {}, h("td", {}), cells.map((c) => h("th", { scope: "col" }, copy.BANDS[c.band])))),
    h("tbody", {},
      line("snow_mm", (c) => say.snow(c.behind.snow_mm)),
      line("snow_3d_mm", (c) => say.snow(c.behind.snow_3d_mm)),
      line("rain_mm", (c) => say.rain(c.behind.rain_mm)),
      line("t", (c) => say.temps(c.behind.t_min_c, c.behind.t_max_c)),
      line("wind", (c) => say.wind(c.behind.wind_mean_ms, c.behind.wind_max_ms)),
      line("on_ground_mm", (c) => say.water(c.behind.on_ground_mm)),
      line("range", (c) => (c.storm.level ? say.range(c.storm.low, c.storm.high) : copy.WHY[c.storm.why])),
      line("problems", (c) => say.problems(c.problems))));
}

function week(row) {
  if (!row.week.length) return null;
  return h("div", { class: "av-week" }, h("h4", {}, copy.behind.week), h("ol", {}, row.week.map((d) => {
    const top = view.dayTop(d);
    return h("li", {}, h("span", {}, dayLabel(d.day)), top ? badge(top, true) : h("i", {}, copy.WHY[Object.values(d.bands)[0].storm.why]),
      top ? h("span", { class: "vh" }, `${top} ${copy.SCALE[top]}`) : null);
  })));
}

function areaRows(row, day, now) {
  if (row.missing) {
    return [h("tr", { class: "av-area" }, h("th", { scope: "row" }, row.name),
      h("td", { class: "av-off", colspan: 3 }, copy.WHY.missing), iceCell(row.area, now))];
  }
  const id = `behind-${row.area}`;
  const open = opened.has(row.area);
  const more = h("tr", { class: "av-more", id, hidden: !open }, h("td", { colspan: 5 },
    h("h3", {}, copy.behind.heading(row.name, dayLabel(day))),
    row.forecastH == null ? null : h("p", { class: "hint" }, copy.behind.forecast(row.forecastH)),
    h("div", { class: "av-scroll" }, behindTable(row)), week(row)));
  const toggle = h("button", {
    type: "button", "aria-expanded": String(open), "aria-controls": id, "aria-label": copy.board.open(row.name),
    onclick() {
      const show = toggle.getAttribute("aria-expanded") !== "true";
      toggle.setAttribute("aria-expanded", String(show));
      more.hidden = !show;
      if (show) opened.add(row.area);
      else opened.delete(row.area);
    },
  }, h("span", {}, row.name), chevron());
  return [
    h("tr", { class: "av-area" }, h("th", { scope: "row" }, toggle, h("small", { class: "av-label" }, copy.board.label)), bandCells(row.cells), iceCell(row.area, now)),
    more,
  ];
}

function boardTable(b, now) {
  return h("table", { class: "av-board" },
    h("caption", {}, h("strong", {}, copy.board.caption)),
    h("thead", {}, h("tr", {}, h("th", { scope: "col" }, copy.board.area),
      view.BANDS.map((band) => h("th", { scope: "col" }, copy.BANDS[band])), h("th", { scope: "col" }, copy.board.ice))),
    h("tbody", {}, b.rows.flatMap((row) => areaRows(row, b.day, now))));
}

const daySwitch = (b) => h("div", { class: "bands" }, h("span", { class: "label", id: "day-label" }, copy.page.days),
  h("div", { class: "seg", role: "group", "aria-labelledby": "day-label" }, [false, true].map((later) => h("button", {
    type: "button", "data-day": later ? "tomorrow" : "today", "aria-pressed": String(tomorrow === later),
    onclick() {
      tomorrow = later;
      draw();
    },
  }, later ? copy.page.tomorrow(view.after(b.today, 1)) : copy.page.today(b.today)))));

const notice = () => h("div", { class: "notice", role: "note" }, h("div", { class: "wrap" }, h("div", { class: "words" },
  h("p", {}, h("strong", {}, copy.NOTICE), " ", copy.page.centerBefore, h("a", { href: copy.CENTER_URL }, copy.CENTER_LINK), copy.page.centerAfter),
  " ", h("p", {}, copy.CANNOT_SEE))));

function frame(b, ...content) {
  app.replaceChildren(
    h("a", { class: "skip", href: "#main" }, copy.page.skip),
    patterns(),
    h("header", { class: "top avy" }, h("div", { class: "wrap" },
      h("div", { class: "masthead" }, h("a", { class: "brand", href: "./" }, roseMark({ class: "logo", width: 30, height: 30 }, [10, 5.5]), h("span", {}, copy.page.brand))),
      h("div", { class: "head" },
        h("div", { class: "title" }, h("h1", {}, copy.page.heading), h("p", { class: "sub" }, copy.page.sub),
          b?.newest ? h("p", { class: "newest" }, copy.page.newest(b.newest)) : null),
        b ? daySwitch(b) : null))),
    notice(),
    h("main", { class: "wrap", id: "main" }, content),
  );
}

const words = (heading, ...body) => h("section", {}, h("h2", {}, heading), body);
const lines = (all) => h("ul", {}, all.map((line) => h("li", {}, line)));

function about() {
  const { skill, rules } = report;
  return h("div", { class: "av-about" },
    words(copy.record.heading, h("p", {}, copy.record.score(skill.storm, skill.model, skill.storm.events)), h("p", {}, copy.record.few), h("p", {}, copy.record.model),
      h("p", {}, h("a", { href: copy.credits.reportUrl }, copy.credits.report))),
    words(copy.limits.heading, lines(copy.limits.lines)),
    words(copy.how.heading, lines(copy.how.lines(rules))),
    words(copy.credits.heading, h("p", {}, copy.credits.weather, " ", copy.credits.norway, " ", copy.credits.snow),
      h("p", {}, h("a", { href: copy.credits.sisterUrl }, copy.credits.sister))));
}

/** Draw again without taking the keyboard from where it is, and say the headline when it has changed. */
function draw() {
  const held = document.activeElement?.closest?.("[aria-controls], [data-day]");
  const key = held && (held.dataset.day ? `[data-day="${held.dataset.day}"]` : `[aria-controls="${held.getAttribute("aria-controls")}"]`);
  paint();
  if (key) app.querySelector(key)?.focus({ preventScroll: true });
  const says = app.querySelector("main h2, [role=alert]")?.textContent ?? "";
  if (docs && status.textContent !== says) status.textContent = says;
}

function paint() {
  if (!docs) return frame(null, h("p", { class: "hint" }, copy.page.loading));
  const now = new Date();
  const b = view.board(areas, docs, { now, tomorrow });
  if (!b.newest) return frame(null, h("p", { class: "call", role: "alert" }, copy.page.noFiles), about());
  const f = view.facts(b);
  const says = b.old ? copy.page.old(b.age) : b.notYet ? copy.board.notYet : copy.board.top(b.top, b.topAreas, b.topAreas.length === areas.length, tomorrow, b.silent);
  return frame(b,
    h("section", { class: "plate av-plate", "data-old": b.old },
      h("p", { class: "av-day" }, copy.page.runs(b.span)),
      h("h2", {}, says),
      b.old ? null : h("p", { class: "av-means" }, copy.board.topMeans(report.rules)),
      b.anyLow ? h("p", { class: "av-lowwarn", role: "note" }, badge(1, true), h("span", {}, copy.LOW_WARNING)) : null,
      f ? [h("h3", {}, copy.summary.heading), h("ul", { class: "av-short" }, copy.summary.lines(f).map((line) => h("li", {}, line)))] : null,
      boardTable(b, now)),
    about());
}

async function read() {
  const ice = loadOverview().catch(() => overview);
  const files = await Promise.all(areas.map(({ area }) =>
    getJson(LEVELS_URL, `level/${area}/latest.json`).then((doc) => (view.whole(doc) ? doc : null)).catch(() => null)));
  docs = Object.fromEntries(areas.map(({ area }, k) => [area, files[k] ?? docs?.[area] ?? null]));
  draw();
  overview = await ice;
  draw();
}

document.body.append(status);
draw();
read();
setInterval(read, REFRESH_MS);
// a tab that was asleep shows what it had until it is looked at again
document.addEventListener("visibilitychange", () => {
  if (!document.hidden && docs) {
    draw();
    read();
  }
});
