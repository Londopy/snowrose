import { level, zone } from "./concern.js";
import { confidence, weakest } from "./confidence.js";
import { picker } from "./archive.js";
import * as copy from "./copy.js";
import { h } from "./dom.js";
import { chevron, windArrow } from "./icons.js";
import { levelList } from "./levels.js";
import { chart, hours } from "./outlook.js";
import { pastTable } from "./past.js";
import { legend } from "./patterns.js";
import { rose } from "./rose.js";
import { concernCard, nowCard, SHADE, slopeCard, SUN } from "./short.js";
import terrain from "./terrain.json" with { type: "json" };
import { axis, dayRows } from "./strip.js";
import { ageHours, clock, dateLabel, dayLabel, hourOf, isStale } from "./time.js";
import { compass, fahrenheit, feet, inches, mph } from "./units.js";
import { why } from "./why.js";
import { bandFeet, countState, steepBands, topOfBand } from "./zones.js";

const ICE = 4;
const WATER_BINS_IN = [1, 4, 10];
const SHARE_BINS_PCT = [2, 5, 10];
const STAMP = ["socal_snowpack", "socal_snow", "params", "ingest"];
const PROBLEMS = Object.keys(copy.PROBLEMS);
const HOUR = 3600e3;

const app = document.getElementById("app");
const part = (id) => document.getElementById(id);
let view;
let area;
let state;
let chartAt = 0;
let onMap = null;
let mapMode = "slope";

/** Forget the drawn peak, so links made while nothing is drawn do not point into it, and let its map go. */
export function clear() {
  view = null;
  onMap?.remove();
  onMap = null;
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

/** Draw the peak the address asks for from a view of one area's files. */
export function show(next, ofArea) {
  view = next;
  area = ofArea;
  state = readState();
  draw();
}

// main.js routes on popstate, so a pushed address is announced the same way
function visit(query) {
  history.pushState(null, "", query);
  window.dispatchEvent(new Event("popstate"));
}

const go = (change) => visit(address({ ...state, ...change }));

const bandText = (band) => copy.page.band(...bandFeet(view.head.band_edges_m, band).map(copy.fmt.feet));
const zoneText = (z) => copy.page.zone(view.head.aspects[z % 8], bandText(Math.floor(z / 8)));
const picked = () => (state.aspect == null ? null : zone(state.band, state.aspect));
const pickZone = (z) => go({ band: Math.floor(z / 8), aspect: z % 8 });

function drawPeaks() {
  const all = Object.entries(view.head.peaks);
  // one peak leaves nothing to choose between
  const peaks = all.length < 2 ? [] : all;
  part("peaks").hidden = !peaks.length;
  part("peaks").replaceChildren(...peaks.map(([slug, peak]) => h("a", {
    href: address({ ...state, peak: slug, aspect: null }),
    "aria-current": slug === state.peak ? "page" : null,
    "data-key": `peak:${slug}`,
    onclick: (event) => {
      event.preventDefault();
      go({ peak: slug, aspect: null });
    },
  }, peak.name)));
  revealTab();
  // the tabs widen when the font arrives, which can be after the first draw
  document.fonts.ready.then(revealTab);
}

// on a phone the tabs scroll in one row; keep the chosen one in view without moving the page
function revealTab() {
  const nav = part("peaks");
  const chosen = nav?.querySelector("[aria-current]");
  if (chosen && chosen.offsetLeft + chosen.offsetWidth > nav.clientWidth) nav.scrollLeft = chosen.offsetLeft + chosen.offsetWidth - nav.clientWidth;
}

function bandButton(band) {
  const [lo, hi] = bandFeet(view.head.band_edges_m, band).map(copy.fmt.feet);
  return h("button", { type: "button", "aria-pressed": String(band === state.band), "data-key": `band:${band}`, onclick: () => go({ band }) },
    h("span", {}, lo), h("span", { class: "to" }, copy.page.to), h("span", {}, copy.page.feet(hi)));
}

function weatherFacts() {
  const { valid, peaks } = view.hour;
  const w = peaks[state.peak].weather;
  const fact = (label, ...value) => h("div", {}, h("dt", {}, label), h("dd", {}, value));
  return h("dl", { class: "weather", "aria-label": copy.weather.label(clock(valid)) },
    fact(copy.weather.air, copy.fmt.temp(fahrenheit(w.t_c[state.band]))),
    fact(copy.weather.wind, copy.weather.windFrom(copy.fmt.speed(mph(w.wind_ms)), compass(w.wind_from_deg)), windArrow(w.wind_from_deg)),
    fact(copy.weather.cloud, copy.fmt.percent(w.cloud_pct)),
    w.snow_level_m == null ? null
      : fact(copy.weather.snowLevel, copy.page.feet(copy.fmt.feet(Math.round(feet(w.snow_level_m) / 100) * 100))));
}

function drawHead() {
  const peak = view.head.peaks[state.peak];
  const { valid } = view.hour;
  part("head").replaceChildren(
    h("div", { class: "title" },
      h("h1", {}, peak.name),
      h("p", { class: "sub" }, copy.page.summit(copy.fmt.feet(peak.summit_ft)), " ", view.at
        ? copy.page.hourEnded(clock(valid), dateLabel(valid))
        : copy.page.newest(clock(valid), dateLabel(valid), copy.ago(ageHours(valid, view.now))))),
    h("div", { class: "bands", role: "group", "aria-label": copy.page.bands },
      h("span", { class: "label", "aria-hidden": "true" }, copy.page.bands),
      h("div", { class: "seg" }, steepBands(peak.cells).map(bandButton))),
    weatherFacts(),
  );
  // on a phone the weather comes after the short version, so the notice and the words start higher up
  part("weather-low").replaceChildren(weatherFacts());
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

// the confidence line for a share of agreeing runs; an archive hour is read as it stood, with weather of its own hour
function sure(share, lines, leadH = 0, since = view.hour.valid) {
  const lagH = view.at ? 0 : ageHours(since, view.now);
  return copy.confidence.label(copy.confidence.words[confidence(share, { lagH, leadH, lines })]);
}

// a forecast that was not renewed is as old as its issue time, however new the hour beside it
function older() {
  return view.agreeDays.issued < view.hour.valid ? view.agreeDays.issued : view.hour.valid;
}

function dayEntries(name, day) {
  const agree = view.agreeDays?.days.find((d) => d.day === name);
  return PROBLEMS.map((key) => {
    const top = topOfBand(day[key], day.has_terrain, state.band, view.head.levels);
    const names = top.aspects.map((a) => view.head.aspects[a]).join(", ");
    return {
      name: copy.PROBLEMS[key], word: top.word, where: names && copy.concerns.on(names),
      sure: agree && sure(weakest(agree.peaks[state.peak][key], top.zones), view.agreeDays.confidence, agree.lead_h, older()),
    };
  });
}

const dayLevels = (name, day) => h("div", { class: "daylevels" }, h("h3", {}, copy.today.levels), levelList(dayEntries(name, day)));

const dot = (surfaceState) => h("i", { class: surfaceState == null ? "dot" : `dot f${surfaceState}`, "aria-hidden": "true" });

function card(label, { head, names, lines = [] }, ...more) {
  return h("article", { class: "card" },
    h("p", { class: "kicker" }, label),
    h("strong", { class: "big" }, head),
    names ? h("p", {}, names) : null,
    lines.length ? h("ul", { class: "steps" }, lines.map((line) => (typeof line === "string"
      ? h("li", {}, h("span", {}, line)) : h("li", {}, dot(line.state), h("span", {}, line.text))))) : null,
    more);
}

// the four cards read the same files as the rose, the timeline and the day's levels below them
function drawShort() {
  const now = view.hour.peaks[state.peak];
  const day = view.today?.peaks[state.peak];
  const none = { head: view.at ? copy.today.noFile : copy.today.unreached };
  const said = view.at ? dayLabel(view.day) : null;
  const slopes = (group) => (day ? slopeCard(day, state.band, view.head.aspects, group, view.today.first_valid) : none);
  const levels = () => {
    if (!day) return none;
    return view.dayWhole ? concernCard(dayEntries(view.day, day)) : { head: copy.short.noDay };
  };
  part("short-body").replaceChildren(
    h("div", { class: "lead" },
      h("h2", { id: "short-h" }, copy.short.heading),
      h("p", { class: "aside" }, copy.short.sub(bandText(state.band)))),
    h("div", { class: "cards" },
      card((view.at ? copy.short.at : copy.short.now)(clock(view.hour.valid)), nowCard(now.surface, now.has_terrain, state.band, view.head.aspects)),
      card(said ? copy.short.sunOn(said) : copy.short.sun, slopes(SUN)),
      card(said ? copy.short.shadeOn(said) : copy.short.shade, slopes(SHADE)),
      card(said ? copy.short.concernsOn(said) : copy.short.concerns, levels())),
  );
}

function glossary() {
  return h("details", { class: "sec gloss" },
    h("summary", {}, copy.short.glossary, h("span", { class: "chev", "aria-hidden": "true" }, chevron())),
    h("dl", {}, [1, 2, 3, 4, 5, 6, 0].map((c) => h("div", {},
      h("dt", {}, h("i", { class: `chip f${c}`, "aria-hidden": "true" }), `${copy.SURFACE[c]}.`), h("dd", {}, copy.short.words[c])))));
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
    ...(view.dayWhole ? [dayLevels(view.day, day)] : []),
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
    // the day lists above and below carry confidence too, so the line that explains it stays while either has any
    h("p", { class: "hint" }, [view.agree ? null : copy.confidence.unavailable, view.agree || view.agreeDays ? copy.confidence.explain : null]
      .filter(Boolean).join(" ")),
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
  const agree = view.agree?.peaks[state.peak];
  const entry = (key) => {
    const word = level(now[key][z], view.head.levels);
    const raised = word !== copy.LEVELS[0] && whyDay;
    return {
      name: copy.PROBLEMS[key], word, sure: agree && sure(agree[key][z], view.agree.confidence),
      why: raised ? why(key, state.peak, state.band, state.aspect, whyPast, whyDay, view.head.levels) : null,
    };
  };
  const entries = PROBLEMS.map(entry);
  part("zone").replaceChildren(
    h("h3", {}, zoneText(z)),
    levelList(entries),
    ...(entries.some((e) => e.why) ? [h("p", { class: "hint" }, whyNote(whyDay))] : []),
    h("p", {}, copy.concerns.surface(copy.SURFACE[now.surface[z]]),
      agree ? [" ", h("span", { class: "sure" }, sure(agree.surface[z], view.agree.confidence))] : null),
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
      dayLevels(day, summary.peaks[state.peak]),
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
    h("p", { class: "count" }, copy.steep.facts(terrain[state.peak].pct_30_45, terrain[state.peak].pct_over_45)),
    h("p", { class: "hint" }, copy.steep.hint),
    legend([["p-flat", copy.steep.bins[0]], ...copy.steep.bins.slice(1).map((label, i) => [`p-t${i + 1}`, label])]),
  );
}

const levelAt = (slug, key, z) => level(view.hour.peaks[slug][key][z], view.head.levels);

// what the map needs of the hour on the page: each zone's fill, the legend, and a tapped pixel in words
function mapOptions() {
  const peaks = view.hour.peaks;
  return {
    current: state.peak,
    label: copy.map.label(view.head.peaks[state.peak].name),
    onMode: (mode) => {
      mapMode = mode;
    },
    fills: (slug, mode) => peaks[slug].has_terrain.map((_, z) => (mode === "surface"
      ? `p-s${peaks[slug].surface[z]}` : `p-l${copy.LEVELS.indexOf(levelAt(slug, mode, z))}`)),
    key: (mode) => (mode === "surface"
      ? [1, 2, 3, 4, 5, 6, 0].map((c) => [`p-s${c}`, copy.SURFACE[c]]) : copy.LEVELS.map((word, i) => [`p-l${i}`, word])),
    read(slug, { slope, zone: z }, mode) {
      const degrees = copy.map.degrees(slope);
      if (z == null) return copy.map.notJudged(degrees);
      if (mode === "slope") return copy.map.read(zoneText(z), degrees);
      return copy.map.read(zoneText(z), degrees, mode === "surface" ? copy.SURFACE[peaks[slug].surface[z]] : levelAt(slug, mode, z));
    },
  };
}

async function openMap() {
  const box = part("map-box");
  box.replaceChildren(h("p", { role: "status" }, copy.map.loading));
  let showMap;
  try {
    ({ showMap } = await import("./map.js"));
  } catch {
    box.replaceChildren(h("p", { role: "alert" }, copy.map.failed, " ",
      h("button", { type: "button", class: "plain", onclick: openMap }, copy.map.again)));
    return;
  }
  // the reader may have left for another area while the code came
  if (!box.isConnected || !view) return;
  onMap = showMap(box, {
    ...mapOptions(),
    peaks: Object.entries(view.head.peaks).map(([slug, peak]) => ({
      slug, name: peak.name, href: `?peak=${slug}`, visit: () => go({ peak: slug, aspect: null }),
    })),
    modes: Object.keys(copy.map.modes),
    mode: mapMode,
  });
  onMap.focus();
}

function drawMap() {
  if (onMap) onMap.update(mapOptions());
  else if (!part("map-box").hasChildNodes()) {
    part("map-box").replaceChildren(h("p", { class: "actions" },
      h("button", { type: "button", class: "plain", "data-key": "map:open", onclick: openMap }, copy.map.open)));
  }
}

function runStatus() {
  const run = view.status?.areas[area];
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

/** A link from an archive hour to the newest run; to is where it goes when no peak is drawn. */
export const liveLink = (to) => h("a", { href: view ? address({ ...state, at: null }) : to }, copy.archive.back);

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

/** The archive's day and hour picker, set to at. Its range is the drawn area's season, when one is drawn. */
export function hourPicker(at) {
  const head = view?.head;
  return picker({
    min: head && hourOf(head.season_start).day, max: head && hourOf(head.issued).day, at,
    onPick: (picked) => {
      const query = new URLSearchParams(location.search);
      query.set("at", picked);
      visit(`?${query}`);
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
  drawShort();
  drawSurface();
  drawToday();
  drawConcerns();
  drawZone();
  drawNext();
  drawPast();
  drawSteep();
  drawMap();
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
export function drawClock(next) {
  view = next;
  const was = document.activeElement;
  const old = app.hasAttribute("data-stale");
  drawBanner();
  drawHead();
  drawShort();
  drawToday();
  // weather that has just turned old takes every confidence down with it
  if (app.hasAttribute("data-stale") !== old) {
    drawZone();
    drawNext();
  }
  refocus(was);
}

/** The peak page's empty parts, for show to fill: top goes in the header, body under the notice. */
export function parts() {
  return {
    top: [
      h("nav", { id: "peaks", class: "peaks", "aria-label": copy.page.peaks }),
      h("div", { id: "head", class: "head" }),
    ],
    body: [
      h("div", { id: "banners" }),
      h("main", { id: "main", class: "wrap" },
        h("section", { id: "short", "aria-labelledby": "short-h" }, h("div", { id: "short-body" }), glossary()),
        h("div", { id: "weather-low", class: "low" }),
        h("div", { class: "cols" },
          h("section", { id: "surface", class: "plate" }),
          h("section", { id: "today", class: "plate" })),
        h("section", { id: "concerns", class: "plate" },
          h("div", { id: "concerns-body" }),
          h("div", { id: "zone", class: "zone-read", "aria-live": "polite" })),
        h("section", { id: "next", class: "plate" }),
        h("section", { id: "past", class: "plate" }),
        h("section", { id: "map", class: "plate" }, h("h2", {}, copy.map.heading), h("div", { id: "map-box" })),
        h("div", { class: "cols" },
          h("section", { id: "steep", class: "plate" }),
          h("section", { id: "record", class: "plate" })),
        h("section", { id: "archive", class: "plate" })),
    ],
  };
}
