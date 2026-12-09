import "@fontsource/overpass/latin-400.css";
import "@fontsource/overpass/latin-600.css";
import "@fontsource/overpass/latin-700.css";
import "@fontsource/overpass/latin-800.css";
import "./style.css";

import { level, zone } from "./concern.js";
import * as copy from "./copy.js";
import { load } from "./data.js";
import { h, s } from "./dom.js";
import { levelList } from "./levels.js";
import { chart, hours } from "./outlook.js";
import { pastTable } from "./past.js";
import { patterns } from "./patterns.js";
import { rose } from "./rose.js";
import { axis, dayRows } from "./strip.js";
import { ageHours, clock, dateLabel, dayLabel } from "./time.js";
import { compass, fahrenheit, feet, inches, mph } from "./units.js";
import { liveView } from "./view.js";
import { why } from "./why.js";
import { bandFeet, countState, steepBands, topOfBand } from "./zones.js";

const AREA = "baldy";
const ICE = 4;
const WATER_BINS_IN = [1, 4, 10];
const SHARE_BINS_PCT = [2, 5, 10];
const STAMP = ["socal_snowpack", "socal_snow", "params", "ingest"];
const PROBLEMS = Object.keys(copy.PROBLEMS);

const app = document.getElementById("app");
const part = (id) => document.getElementById(id);
let view;
let state;
let shown;
let chartAt = 0;

function readState() {
  const asked = new URLSearchParams(location.search);
  const { peaks, aspects } = view.head;
  const peak = Object.hasOwn(peaks, asked.get("peak")) ? asked.get("peak") : Object.keys(peaks)[0];
  const steep = steepBands(peaks[peak].cells);
  const band = steep.includes(Number.parseInt(asked.get("band"), 10)) ? Number(asked.get("band")) : steep.at(-1);
  const aspect = aspects.indexOf(asked.get("aspect"));
  const onSteep = aspect >= 0 && view.hour.peaks[peak].has_terrain[zone(band, aspect)];
  return { peak, band, aspect: onSteep ? aspect : null };
}

function address({ peak, band, aspect }) {
  const query = new URLSearchParams({ peak, band });
  if (aspect != null) query.set("aspect", view.head.aspects[aspect]);
  return `?${query}`;
}

function show() {
  shown = location.search;
  state = readState();
  draw();
}

function go(change) {
  history.pushState(null, "", address({ ...state, ...change }));
  show();
}

const bandText = (band) => copy.page.band(...bandFeet(view.head.band_edges_m, band).map(copy.fmt.feet));
const zoneText = (z) => copy.page.zone(view.head.aspects[z % 8], bandText(Math.floor(z / 8)));
const picked = () => (state.aspect == null ? null : zone(state.band, state.aspect));
const pickZone = (z) => go({ band: Math.floor(z / 8), aspect: z % 8 });

function swatch(fill, label) {
  return h("li", {}, s("svg", { width: 26, height: 16, "aria-hidden": "true" },
    s("rect", { width: 26, height: 16, fill: `url(#${fill})` }), s("rect", { class: "edge", width: 26, height: 16 })), label);
}

const legend = (entries) => h("ul", { class: "legend" }, entries.map(([fill, label]) => swatch(fill, label)));

function drawPeaks() {
  part("peaks").replaceChildren(...Object.entries(view.head.peaks).map(([slug, peak]) => h("a", {
    href: address({ ...state, peak: slug, aspect: null }),
    "aria-current": slug === state.peak ? "page" : null,
    "data-key": `peak:${slug}`,
    onclick: (event) => {
      event.preventDefault();
      go({ peak: slug, aspect: null });
    },
  }, peak.name)));
}

function bandButton(band) {
  const [lo, hi] = bandFeet(view.head.band_edges_m, band).map(copy.fmt.feet);
  return h("button", { type: "button", "aria-pressed": String(band === state.band), "data-key": `band:${band}`, onclick: () => go({ band }) },
    h("span", {}, lo), h("span", { class: "to" }, copy.page.to), h("span", {}, copy.page.feet(hi)));
}

function drawHead() {
  const peak = view.head.peaks[state.peak];
  const { valid, peaks } = view.hour;
  const w = peaks[state.peak].weather;
  const fact = (label, value) => h("div", {}, h("dt", {}, label), h("dd", {}, value));
  part("head").replaceChildren(
    h("div", { class: "title" },
      h("h1", {}, peak.name),
      h("p", { class: "sub" }, copy.page.summit(copy.fmt.feet(peak.summit_ft)), " ",
        copy.page.newest(clock(valid), dateLabel(valid), copy.ago(ageHours(valid, view.now))))),
    h("div", { class: "bands", role: "group", "aria-label": copy.page.bands },
      h("span", { class: "label", "aria-hidden": "true" }, copy.page.bands),
      steepBands(peak.cells).map(bandButton)),
    h("dl", { class: "weather", "aria-label": copy.weather.label(clock(valid)) },
      fact(copy.weather.air, copy.fmt.temp(fahrenheit(w.t_c[state.band]))),
      fact(copy.weather.wind, copy.weather.windFrom(copy.fmt.speed(mph(w.wind_ms)), compass(w.wind_from_deg))),
      fact(copy.weather.cloud, copy.fmt.percent(w.cloud_pct)),
      w.snow_level_m == null ? null
        : fact(copy.weather.snowLevel, copy.page.feet(copy.fmt.feet(Math.round(feet(w.snow_level_m) / 100) * 100)))),
  );
}

// a rose's zones from a reading per zone; ground that is not steep is drawn and named as such
function zonesOf(hasTerrain, read) {
  return hasTerrain.map((steep, z) => {
    const [fill, reading] = steep ? read(z) : ["p-flat", copy.page.noSteep];
    return { off: !steep, fill: `url(#${fill})`, name: copy.page.zoneLine(zoneText(z), reading) };
  });
}

function drawSurface() {
  const now = view.hour.peaks[state.peak];
  const zones = zonesOf(now.has_terrain, (z) => [`p-s${now.surface[z]}`, copy.SURFACE[now.surface[z]]]);
  part("surface").replaceChildren(
    h("h2", {}, copy.surface.heading(clock(view.hour.valid))),
    rose({ id: "surface", label: copy.surface.rose, zones, aspects: view.head.aspects, band: state.band, picked: picked(), onPick: pickZone }),
    h("p", { class: "count" }, copy.surface.count(...countState(now.surface, now.has_terrain, ICE))),
    h("p", { class: "hint" }, copy.surface.hint),
    legend([...[1, 2, 3, 4, 5, 6, 0].map((c) => [`p-s${c}`, copy.SURFACE[c]]), ["p-flat", copy.surface.flat]]),
  );
}

function dayLevels(day) {
  const entries = PROBLEMS.map((key) => {
    const top = topOfBand(day[key], day.has_terrain, state.band, view.head.levels);
    const names = top.aspects.map((a) => view.head.aspects[a]).join(", ");
    return { name: copy.PROBLEMS[key], word: top.word, where: names && copy.concerns.on(names) };
  });
  return h("div", { class: "daylevels" }, h("h3", {}, copy.today.levels), levelList(entries));
}

function drawToday() {
  const title = h("h2", {}, copy.today.heading, " ", h("small", {}, copy.today.sub(dayLabel(view.day), bandText(state.band))));
  if (!view.today) {
    part("today").replaceChildren(title, h("p", {}, copy.today.unreached));
    return;
  }
  const day = view.today.peaks[state.peak];
  part("today").replaceChildren(
    title,
    dayRows({
      id: "today", day, band: state.band, aspects: view.head.aspects, firstValid: view.today.first_valid,
      issued: view.issued, now: view.now, picked: state.aspect, onAspect: (aspect) => go({ aspect }),
    }),
    axis(view.today.first_valid),
    h("p", { class: "hint" }, copy.today.key),
    dayLevels(day),
  );
}

const bin = (value, edges) => (value <= 0 ? 0 : 1 + edges.filter((edge) => value >= edge).length);

function drawConcerns() {
  const now = view.hour.peaks[state.peak];
  const shared = { aspects: view.head.aspects, band: state.band, picked: picked(), onPick: pickZone, small: true };
  const figure = (id, name, zones) => h("figure", {},
    rose({ ...shared, id, label: copy.concerns.rose(name), zones }), h("figcaption", {}, name));
  const roses = PROBLEMS.map((key) => figure(key, copy.PROBLEMS[key], zonesOf(now.has_terrain, (z) => {
    const word = level(now[key][z], view.head.levels);
    return [`p-l${copy.LEVELS.indexOf(word)}`, word];
  })));
  const water = figure("water", copy.concerns.water, zonesOf(now.has_terrain,
    (z) => [`p-w${bin(inches(now.swe_mm[z]), WATER_BINS_IN)}`, copy.concerns.waterValue(inches(now.swe_mm[z]))]));
  part("concerns-body").replaceChildren(
    h("h2", {}, copy.concerns.heading(clock(view.hour.valid))),
    h("div", { class: "roses" }, roses, water),
    h("div", { class: "keys" },
      legend(copy.LEVELS.map((word, i) => [`p-l${i}`, word])),
      legend(copy.concerns.waterBins.map((label, i) => [`p-w${i}`, label]))),
  );
}

function drawZone() {
  const z = picked();
  if (z == null) {
    part("zone").replaceChildren(h("p", { class: "hint" }, copy.concerns.pick));
    return;
  }
  const now = view.hour.peaks[state.peak];
  const past = view.past.map((day) => day.summary);
  const entry = (key) => {
    const word = level(now[key][z], view.head.levels);
    const raised = word !== copy.LEVELS[0] && view.today;
    return { name: copy.PROBLEMS[key], word, why: raised ? why(key, state.peak, state.band, state.aspect, past, view.today, view.head.levels) : null };
  };
  part("zone").replaceChildren(
    h("h3", {}, zoneText(z)),
    levelList(PROBLEMS.map(entry)),
    h("p", {}, copy.concerns.surface(copy.SURFACE[now.surface[z]])),
    h("p", {}, copy.concerns.onGround(copy.concerns.waterValue(inches(now.swe_mm[z])))),
    h("button", { type: "button", class: "plain", "data-key": "zone:clear", onclick: () => go({ aspect: null }) }, copy.concerns.clear),
  );
}

function drawNext() {
  const days = view.next.map(({ day, summary }) => h("div", { class: "day" },
    h("h3", {}, dayLabel(day)),
    summary ? [
      dayRows({
        id: `next-${day}`, day: summary.peaks[state.peak], band: state.band, aspects: view.head.aspects, firstValid: summary.first_valid,
        issued: view.issued, now: view.now, picked: state.aspect, onAspect: (aspect) => go({ aspect }),
      }),
      axis(summary.first_valid),
      dayLevels(summary.peaks[state.peak]),
    ] : h("p", {}, copy.next.none)));
  const list = view.outlook ? hours(view.outlook, state.peak, state.band) : [];
  part("next").replaceChildren(
    h("h2", {}, copy.next.heading, " ", h("small", {}, bandText(state.band))),
    ...days,
    ...(list.length ? [chart(list, chartAt, (i) => {
      chartAt = i;
    })] : []),
  );
}

function drawPast() {
  part("past").replaceChildren(
    h("h2", {}, copy.past.heading, " ", h("small", {}, bandText(state.band))),
    pastTable(view.past, state.peak, state.band),
    h("p", { class: "hint" }, copy.past.hint),
  );
  // the newest day is the last column; start with it in view
  const scroll = part("past").querySelector(".scroll");
  scroll.scrollLeft = scroll.scrollWidth;
}

function drawSteep() {
  const { cells } = view.head.peaks[state.peak];
  const total = cells.reduce((a, b) => a + b, 0);
  const share = (z) => (cells[z] / total) * 100;
  const zones = zonesOf(cells.map((n) => n > 0), (z) => [`p-t${bin(share(z), SHARE_BINS_PCT)}`, copy.steep.share(share(z))]);
  part("steep").replaceChildren(
    h("h2", {}, copy.steep.heading),
    rose({ id: "steep", label: copy.steep.rose, zones, aspects: view.head.aspects, band: state.band, picked: picked(), onPick: pickZone }),
    h("p", { class: "count" }, copy.steep.most(zoneText(cells.indexOf(Math.max(...cells))))),
    h("p", { class: "hint" }, copy.steep.hint),
    legend([["p-flat", copy.steep.bins[0]], ...copy.steep.bins.slice(1).map((label, i) => [`p-t${i + 1}`, label])]),
  );
}

function runStatus() {
  const run = view.status?.areas[AREA];
  if (!run) return [h("p", {}, copy.record.noStatus)];
  const said = [
    copy.record.lastRun(clock(run.ran_at), dateLabel(run.ran_at)),
    run.last_valid ? copy.record.newest(clock(run.last_valid), dateLabel(run.last_valid)) : null,
    run.outlook_h == null ? copy.record.noOutlook : copy.record.outlook(run.outlook_h),
  ];
  return [
    ...(run.error ? [h("p", { class: "error" }, copy.record.error(run.error))] : []),
    h("p", {}, said.filter(Boolean).join(" ")),
    h("p", { class: "hint" }, copy.record.model(STAMP.map((name) => `${name} ${run.model[name]}`).join(", "))),
  ];
}

function drawRecord() {
  const report = (words, name, link) => h("p", {}, words, " ", h("a", { href: copy.REPORTS[name] }, link));
  part("record").replaceChildren(
    h("h2", {}, copy.record.heading),
    report(copy.record.hindcast, "hindcast", copy.record.hindcastLink),
    report(copy.record.snowcover, "snowcover", copy.record.snowcoverLink),
    h("h3", {}, copy.record.status),
    ...runStatus(),
  );
}

function draw() {
  const key = document.activeElement?.dataset.key;
  drawPeaks();
  drawHead();
  drawSurface();
  drawToday();
  drawConcerns();
  drawZone();
  drawNext();
  drawPast();
  drawSteep();
  drawRecord();
  if (key) app.querySelector(`[data-key="${key}"]`)?.focus();
}

function mount() {
  const links = Object.entries(copy.page.nav).map(([id, label]) => h("a", { href: `#${id}` }, label));
  app.replaceChildren(
    h("a", { class: "skip", href: "#main" }, copy.page.skip),
    patterns(),
    h("header", { class: "top" }, h("div", { class: "wrap" },
      h("a", { class: "brand", href: "./" }, copy.page.brand, " ", h("small", {}, copy.page.areas[AREA])),
      h("nav", { "aria-label": copy.page.sections }, links))),
    h("div", { class: "notice" }, h("div", { class: "wrap" },
      h("p", {}, h("strong", {}, copy.NOTICE), " ", copy.page.centerBefore,
        h("a", { href: copy.CENTER_URL }, copy.CENTER_LINK), copy.page.centerAfter),
      h("p", {}, copy.CANNOT_SEE))),
    h("main", { id: "main", class: "wrap" },
      h("nav", { id: "peaks", class: "peaks", "aria-label": copy.page.peaks }),
      h("div", { id: "head", class: "head" }),
      h("div", { class: "cols" },
        h("section", { id: "surface", class: "plate" }),
        h("section", { id: "today", class: "plate" })),
      h("section", { id: "concerns", class: "plate" },
        h("div", { id: "concerns-body" }),
        h("div", { id: "zone", class: "zone-read", "aria-live": "polite" })),
      h("section", { id: "next", class: "plate" }),
      h("section", { id: "past", class: "plate" }),
      h("div", { class: "cols" },
        h("section", { id: "steep", class: "plate" }),
        h("section", { id: "record", class: "plate" }))),
  );
}

async function start() {
  view = liveView(await load(AREA), new Date());
  mount();
  show();
}

// a section link changes only the hash, which needs no redraw
window.addEventListener("popstate", () => {
  if (view && location.search !== shown) show();
});

start();
