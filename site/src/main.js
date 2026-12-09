import "@fontsource/overpass/latin-400.css";
import "@fontsource/overpass/latin-600.css";
import "@fontsource/overpass/latin-700.css";
import "@fontsource/overpass/latin-800.css";
import "./style.css";

import { level, zone } from "./concern.js";
import { picker } from "./archive.js";
import * as copy from "./copy.js";
import { DataError, load, loadAt } from "./data.js";
import { h, s } from "./dom.js";
import { levelList } from "./levels.js";
import { chart, hours } from "./outlook.js";
import { pastTable } from "./past.js";
import { patterns } from "./patterns.js";
import { rose } from "./rose.js";
import { axis, dayRows } from "./strip.js";
import { ageHours, clock, dateLabel, dayLabel, hourOf, isStale } from "./time.js";
import { compass, fahrenheit, feet, inches, mph } from "./units.js";
import { archiveView, liveView } from "./view.js";
import { why } from "./why.js";
import { bandFeet, countState, steepBands, topOfBand } from "./zones.js";

const AREA = "baldy";
const ICE = 4;
const WATER_BINS_IN = [1, 4, 10];
const SHARE_BINS_PCT = [2, 5, 10];
const STAMP = ["socal_snowpack", "socal_snow", "params", "ingest"];
const PROBLEMS = Object.keys(copy.PROBLEMS);
const AT = /^\d{4}-\d{2}-\d{2}T\d{2}:00Z$/;
const MINUTE_MS = 60e3;
const HOUR = 3600e3;
// the data branch is cached for five minutes, so asking more often than this gains nothing
const REFRESH_MS = 10 * MINUTE_MS;

const app = document.getElementById("app");
const part = (id) => document.getElementById(id);
let view;
let state;
let shown;
let chartAt = 0;
let files;
let loadedAt;
let loadedTime;
let loads = 0;
let timer;

// the archive hour the address asks for, or null for the newest run
function askedAt() {
  const at = new URLSearchParams(location.search).get("at") ?? "";
  return AT.test(at) && !Number.isNaN(Date.parse(at)) ? at : null;
}

function readState() {
  const asked = new URLSearchParams(location.search);
  const { peaks, aspects } = view.head;
  const peak = Object.hasOwn(peaks, asked.get("peak")) ? asked.get("peak") : Object.keys(peaks)[0];
  const steep = steepBands(peaks[peak].cells);
  const band = /^\d+$/.test(asked.get("band") ?? "") && steep.includes(Number(asked.get("band"))) ? Number(asked.get("band")) : steep.at(-1);
  const aspect = aspects.indexOf(asked.get("aspect"));
  const onSteep = aspect >= 0 && view.hour.peaks[peak].has_terrain[zone(band, aspect)];
  return { peak, band, aspect: onSteep ? aspect : null, at: view.at };
}

function address({ peak, band, aspect, at }) {
  const query = new URLSearchParams({ peak, band });
  if (aspect != null) query.set("aspect", view.head.aspects[aspect]);
  if (at) query.set("at", at);
  return `?${query}`;
}

function show() {
  shown = location.search;
  state = readState();
  draw();
}

function go(change) {
  history.pushState(null, "", address({ ...state, ...change }));
  route();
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
  // on a phone the tabs scroll in one row; keep the chosen one in view without moving the page
  const nav = part("peaks");
  const chosen = nav.querySelector("[aria-current]");
  if (chosen.offsetLeft + chosen.offsetWidth > nav.clientWidth) nav.scrollLeft = chosen.offsetLeft + chosen.offsetWidth - nav.clientWidth;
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
      h("p", { class: "sub" }, copy.page.summit(copy.fmt.feet(peak.summit_ft)), " ", view.at
        ? copy.page.hourEnded(clock(valid), dateLabel(valid))
        : copy.page.newest(clock(valid), dateLabel(valid), copy.ago(ageHours(valid, view.now))))),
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
    part("today").replaceChildren(title, h("p", {}, view.at ? copy.today.noFile : copy.today.unreached));
    return;
  }
  const day = view.today.peaks[state.peak];
  const made = view.outlook?.issued;
  part("today").replaceChildren(
    title,
    dayRows({
      id: "today", day, band: state.band, aspects: view.head.aspects, firstValid: view.today.first_valid,
      issued: view.issued, now: view.now, picked: state.aspect, onAspect: (aspect) => go({ aspect }),
    }),
    axis(view.today.first_valid),
    h("p", { class: "hint" }, view.at ? copy.today.keyArchive : copy.today.key,
      made ? [" ", copy.today.made(clock(made), dateLabel(made))] : null),
    ...(view.dayWhole ? [dayLevels(day)] : []),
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
      legend([...copy.LEVELS.map((word, i) => [`p-l${i}`, word]), ["p-flat", copy.surface.flat]]),
      legend(copy.concerns.waterBins.map((label, i) => [`p-w${i}`, label]))),
  );
}

function drawZone() {
  const z = picked();
  if (z == null) {
    // "Clear the zone" leaves with this line, so focus lands here instead of on the page
    part("zone").replaceChildren(h("p", { class: "hint", tabindex: -1, "data-key": "zone:clear" }, copy.concerns.pick));
    return;
  }
  const now = view.hour.peaks[state.peak];
  const { whyDay, whyPast } = view;
  const entry = (key) => {
    const word = level(now[key][z], view.head.levels);
    const raised = word !== copy.LEVELS[0] && whyDay;
    return { name: copy.PROBLEMS[key], word, why: raised ? why(key, state.peak, state.band, state.aspect, whyPast, whyDay, view.head.levels) : null };
  };
  const entries = PROBLEMS.map(entry);
  part("zone").replaceChildren(
    h("h3", {}, zoneText(z)),
    levelList(entries),
    ...(entries.some((e) => e.why) ? [h("p", { class: "hint" }, whyNote(whyDay))] : []),
    h("p", {}, copy.concerns.surface(copy.SURFACE[now.surface[z]])),
    h("p", {}, copy.concerns.onGround(copy.concerns.waterValue(inches(now.swe_mm[z])))),
    h("button", { type: "button", class: "plain", "data-key": "zone:clear", onclick: () => go({ aspect: null }) }, copy.concerns.clear),
  );
}

function whyNote(day) {
  const lastAnalysed = Date.parse(day.first_valid) + (day.analysed - 1) * HOUR;
  return copy.concerns.whyFor(dayLabel(day.day), day.forecast > 0 ? clock(lastAnalysed) : null);
}

function drawNext() {
  const title = h("h2", {}, copy.next.heading, " ", h("small", {}, bandText(state.band)));
  if (!view.outlook) {
    part("next").replaceChildren(title, h("p", {}, copy.next.notKept));
    return;
  }
  const made = view.outlook.issued;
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
  const list = hours(view.outlook, state.peak, state.band);
  part("next").replaceChildren(
    title,
    h("p", { class: "hint" }, copy.next.made(clock(made), dateLabel(made))),
    ...days,
    ...(list.length ? [chart(list, chartAt, (i) => {
      chartAt = i;
    })] : []),
  );
}

function drawPast() {
  const was = part("past").querySelector(".scroll")?.scrollLeft;
  part("past").replaceChildren(
    h("h2", {}, copy.past.heading, " ", h("small", {}, bandText(state.band))),
    pastTable(view.past, state.peak, state.band),
    h("p", { class: "hint", "data-earlier": "", hidden: "" }, copy.past.earlier),
    h("p", { class: "hint" }, copy.past.hint),
  );
  // the newest day is the last column; start with it in view, and stay where the reader scrolled to
  const scroll = part("past").querySelector(".scroll");
  scroll.scrollLeft = was ?? scroll.scrollWidth;
  part("past").querySelector("[data-earlier]").hidden = scroll.scrollWidth <= scroll.clientWidth;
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
    ...(view.at ? [] : [h("h3", {}, copy.record.status), ...runStatus()]),
  );
}

const liveLink = () => h("a", { href: view ? address({ ...state, at: null }) : "./" }, copy.archive.back);

function drawBanner() {
  const stale = !view.at && isStale(view.hour.valid, view.now);
  app.toggleAttribute("data-stale", stale);
  const words = (...kids) => h("div", { class: "wrap" }, h("p", {}, kids));
  const banners = [];
  if (view.at) banners.push(h("div", { class: "banner archived" }, words(copy.archive.banner(clock(view.at), dateLabel(view.at)), " ", liveLink())));
  if (stale) banners.push(h("div", { class: "banner", role: "status" }, words(copy.state.stale(copy.ago(ageHours(view.hour.valid, view.now))))));
  // a status banner put back with the same words would be read out again
  const said = banners.map((b) => b.textContent).join("|");
  if (part("banners").dataset.said === said) return;
  part("banners").dataset.said = said;
  part("banners").replaceChildren(...banners);
}

function hourPicker(at) {
  const head = view?.head;
  return picker({
    min: head && hourOf(head.season_start).day, max: head && hourOf(head.issued).day, at,
    onPick: (picked) => {
      const query = new URLSearchParams(location.search);
      query.set("at", picked);
      history.pushState(null, "", `?${query}`);
      route();
    },
  });
}

function drawArchive() {
  part("archive").replaceChildren(
    h("h2", {}, copy.archive.heading),
    h("p", {}, copy.archive.intro),
    hourPicker(view.at ?? view.hour.valid),
  );
}

function draw() {
  const was = document.activeElement;
  drawBanner();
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
  drawArchive();
  refocus(was);
}

// give focus back to the control that stood where the focused one was, if a redraw replaced it
function refocus(was) {
  const key = was?.dataset.key;
  if (key && !was.isConnected) app.querySelector(`[data-key="${key}"]`)?.focus({ preventScroll: true });
}

// what moves with the clock alone: the banners, the age, and the now line on today's rows
function drawClock() {
  const was = document.activeElement;
  drawBanner();
  drawHead();
  drawToday();
  refocus(was);
}

// the header and the notice are on every view, whatever else could be loaded
function frame(sections, ...content) {
  const links = sections ? Object.entries(copy.page.nav).map(([id, label]) => h("a", { href: `#${id}` }, label)) : [];
  app.replaceChildren(
    h("a", { class: "skip", href: "#main" }, copy.page.skip),
    patterns(),
    h("header", { class: "top" }, h("div", { class: "wrap" },
      h("a", { class: "brand", href: "./" }, copy.page.brand, " ", h("small", {}, copy.page.areas[AREA])),
      sections ? h("nav", { "aria-label": copy.page.sections }, links) : null)),
    h("div", { class: "notice" }, h("div", { class: "wrap" },
      h("p", {}, h("strong", {}, copy.NOTICE), " ", copy.page.centerBefore,
        h("a", { href: copy.CENTER_URL }, copy.CENTER_LINK), copy.page.centerAfter),
      h("p", {}, copy.CANNOT_SEE))),
    ...content,
  );
}

function mount() {
  frame(true,
    h("div", { id: "banners" }),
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
        h("section", { id: "record", class: "plate" })),
      h("section", { id: "archive", class: "plate" })),
  );
}

function plate(attrs, ...kids) {
  app.removeAttribute("data-stale");
  frame(false, h("main", { id: "main", class: "wrap" }, h("section", { class: "plate state", ...attrs }, kids)));
}

function fail(err, at) {
  const retry = h("button", { type: "button", class: "plain", onclick: start }, copy.state.retry);
  if (at && err.reason === "missing" && err.file.startsWith("out/")) {
    plate({ role: "alert" }, h("h1", {}, copy.state.nothing), h("p", {}, copy.state.noHour(clock(at), dateLabel(at))),
      hourPicker(at), h("p", {}, liveLink()));
    return;
  }
  let heading = copy.state.failed;
  if (!at && err.reason === "missing") heading = err.file === `out/${AREA}/latest.json` ? copy.state.noRun : copy.state.partial;
  plate({ role: "alert" }, h("h1", {}, heading), h("p", {}, copy.state.reasons[err.reason](err.file)),
    h("p", { class: "actions" }, retry, at ? liveLink() : null));
}

async function tick() {
  if (Date.now() - loadedTime >= REFRESH_MS) {
    const mine = loads;
    // a refresh that fails leaves the last good files up; their age shows, and the page greys in time
    const fresh = await load(AREA).catch((err) => {
      if (err instanceof DataError) return null;
      throw err;
    });
    if (mine !== loads) return;
    loadedTime = Date.now();
    files = fresh ?? files;
  }
  const was = view;
  view = liveView(files, new Date());
  const moved = view.hour !== was.hour || view.outlook !== was.outlook || view.day !== was.day;
  if (moved) show();
  else drawClock();
}

async function start() {
  const at = askedAt();
  const mine = ++loads;
  clearInterval(timer);
  view = null;
  plate({ role: "status" }, h("p", {}, at ? copy.state.loadingHour : copy.state.loading));
  try {
    files = await (at ? loadAt(AREA, at) : load(AREA));
  } catch (err) {
    if (!(err instanceof DataError)) throw err;
    if (mine === loads) fail(err, at);
    return;
  }
  if (mine !== loads) return;
  loadedAt = at;
  loadedTime = Date.now();
  view = at ? archiveView(files, at) : liveView(files, new Date());
  mount();
  show();
  if (!at) timer = setInterval(tick, MINUTE_MS);
}

// the newest run and each archive hour are different files; a peak, band or zone is only another reading of them
function route() {
  if (!view || askedAt() !== loadedAt) start();
  else show();
}

// a section link changes only the hash, which needs no redraw
window.addEventListener("popstate", () => {
  if (location.search !== shown) route();
});

start();
