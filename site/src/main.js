import "@fontsource/atkinson-hyperlegible-next/latin-400.css";
import "@fontsource/atkinson-hyperlegible-next/latin-600.css";
import "@fontsource/atkinson-hyperlegible-next/latin-700.css";
import "@fontsource/national-park/latin-700.css";
import "@fontsource/national-park/latin-800.css";
import "./style.css";

import areas from "./areas.json" with { type: "json" };
import * as copy from "./copy.js";
import { DataError, load, loadAt, loadOverview } from "./data.js";
import { h } from "./dom.js";
import * as home from "./home.js";
import { roseMark } from "./icons.js";
import { applyPatterns, patterns } from "./patterns.js";
import * as peakPage from "./peak.js";
import { parse } from "./route.js";
import { keep, kept } from "./store.js";
import { clock, dateLabel } from "./time.js";
import { archiveView, liveView } from "./view.js";
import { arriveThrough, leaveThrough } from "./squall.js";

const MINUTE_MS = 60e3;
const FRESH_MS = 1600;
// the data branch is cached for five minutes, so asking more often than this gains nothing
const REFRESH_MS = 10 * MINUTE_MS;
const AREA_NAMES = Object.fromEntries(areas.map(({ area, name }) => [area, name]));

const app = document.getElementById("app");
let asked;
let view;
let shown;
let files;
// the area and archive hour the files in memory are for
let loaded;
let loadedTime;
let loads = 0;
let timer;
let settled;

applyPatterns();

function show() {
  shown = location.search;
  peakPage.show(view, asked.area);
}

// the header and the notice are on every view, whatever else could be loaded
function frame(sections, area, top, ...content) {
  const links = sections ? Object.entries(copy.page.nav).map(([id, label]) => h("a", { href: `#${id}` }, label)) : [];
  // what is drawn in the first moments arrives with a little motion; later redraws do not repeat it
  app.setAttribute("data-fresh", "");
  clearTimeout(settled);
  settled = setTimeout(() => app.removeAttribute("data-fresh"), FRESH_MS);
  const read = noticeRead();
  app.replaceChildren(
    h("a", { class: "skip", href: "#main" }, copy.page.skip),
    patterns(),
    h("header", { class: "top" }, roseMark({ class: "watermark" }, [11, 8, 5, 2]), h("i", { class: "flakes", "aria-hidden": "true" }), h("div", { class: "wrap" },
      h("div", { class: "masthead" },
        h("a", { class: "brand", href: "./" }, roseMark({ class: "logo", width: 30, height: 30 }, [10, 5.5]),
          h("span", {}, copy.page.brand, area ? [" ", h("small", {}, AREA_NAMES[area])] : null)),
        area ? h("a", { class: "all", href: "./" }, copy.page.allAreas) : null,
        sections ? h("nav", { "aria-label": copy.page.sections }, links) : null),
      top)),
    ...(read ? [...content, notice()] : [notice(), ...content]),
  );
}

const NOTICE_MS = 7 * 24 * 60 * 60 * 1000;
// "Got it" holds for a week, so a reader who comes back later meets the notice again
const noticeRead = () => Date.now() - kept("notice", 0) < NOTICE_MS;

// the notice is on every view; a reader who has said "Got it" finds it at the foot of the page instead of the top
function notice() {
  const read = noticeRead();
  const box = h("div", { class: read ? "notice read" : "notice", role: "note" }, h("div", { class: "wrap" },
    h("div", { class: "words" },
      h("p", {}, h("strong", {}, copy.NOTICE), " ", copy.page.centerBefore,
        h("a", { href: copy.CENTER_URL }, copy.CENTER_LINK), copy.page.centerAfter),
      " ", h("p", {}, copy.CANNOT_SEE)),
    read ? null : h("button", {
      type: "button", class: "plain",
      onclick() {
        keep("notice", Date.now());
        app.append(notice());
        box.remove();
        const main = app.querySelector("main");
        main.tabIndex = -1;
        main.focus({ preventScroll: true });
      },
    }, copy.page.gotIt)));
  return box;
}

function plate(attrs, ...kids) {
  app.removeAttribute("data-stale");
  frame(false, asked.area, null, h("main", { id: "main", class: "wrap" }, h("section", { class: "plate state", ...attrs }, kids)));
}

function fail(err, at) {
  const retry = h("button", { type: "button", class: "plain", onclick: start }, copy.state.retry);
  if (at && err.reason === "missing" && err.file.startsWith("out/")) {
    plate({ role: "alert" }, h("h1", {}, copy.state.nothing), h("p", {}, copy.state.noHour(clock(at), dateLabel(at))),
      peakPage.hourPicker(at), h("p", {}, peakPage.liveLink(`?peak=${asked.peak}`)));
    return;
  }
  let heading = copy.state.failed;
  if (!at && err.reason === "missing") heading = err.file === `out/${asked.area}/latest.json` ? copy.state.noRun : copy.state.partial;
  plate({ role: "alert" }, h("h1", {}, heading), h("p", {}, copy.state.reasons[err.reason](err.file)),
    h("p", { class: "actions" }, retry, at ? peakPage.liveLink(`?peak=${asked.peak}`) : null));
}

async function tick() {
  if (Date.now() - loadedTime >= REFRESH_MS) {
    const mine = loads;
    // a refresh that fails leaves the last good files up; their age shows, and the page greys in time
    const fresh = await load(asked.area).catch((err) => {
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
  else peakPage.drawClock(view);
}

async function homeTick() {
  if (Date.now() - loadedTime >= REFRESH_MS) {
    const mine = loads;
    // a refresh that fails leaves the last good numbers up; their age shows, and each area greys in time
    const fresh = await loadOverview().catch((err) => {
      if (err instanceof DataError) return null;
      throw err;
    });
    if (mine !== loads) return;
    loadedTime = Date.now();
    files = fresh ?? files;
  }
  home.draw({ overview: files }, new Date());
}

async function openHome(mine) {
  const made = home.parts();
  frame(false, null, made.top, ...made.body);
  home.draw({ loading: true }, new Date());
  let got;
  try {
    got = await loadOverview();
  } catch (err) {
    if (!(err instanceof DataError)) throw err;
    if (mine === loads) home.draw({ error: err }, new Date(), start);
    return;
  }
  // a load the reader has since left must not put its files under another address
  if (mine !== loads) return;
  files = got;
  loadedTime = Date.now();
  home.draw({ overview: files }, new Date());
  timer = setInterval(homeTick, MINUTE_MS);
}

async function start() {
  const { area, at } = asked;
  const mine = ++loads;
  clearInterval(timer);
  view = null;
  peakPage.clear();
  home.clear();
  loaded = null;
  shown = location.search;
  if (asked.view === "home") {
    app.removeAttribute("data-stale");
    openHome(mine);
    return;
  }
  plate({ role: "status" }, h("p", {}, at ? copy.state.loadingHour : copy.state.loading));
  let got;
  try {
    got = await (at ? loadAt(area, at) : load(area));
  } catch (err) {
    if (!(err instanceof DataError)) throw err;
    if (mine === loads) fail(err, at);
    return;
  }
  if (mine !== loads) return;
  files = got;
  loaded = { area, at };
  loadedTime = Date.now();
  view = at ? archiveView(files, at) : liveView(files, new Date());
  const made = peakPage.parts();
  frame(true, area, made.top, ...made.body);
  show();
  if (!at) timer = setInterval(tick, MINUTE_MS);
}

// each area's newest run and each archive hour are different files; a peak of the same area, a band or a zone is only another reading of them
function route() {
  asked = parse(location.search);
  if (!view || asked.area !== loaded?.area || asked.at !== loaded.at) start();
  else show();
}

// a section link changes only the hash, which needs no redraw
window.addEventListener("popstate", () => {
  if (location.search !== shown) route();
});

// going into an area from the overview passes through a moment of snow
app.addEventListener("click", (event) => {
  const link = event.target.closest?.('a[href^="?peak="]');
  const plain = event.button === 0 && !event.metaKey && !event.ctrlKey && !event.shiftKey && !event.altKey && !event.defaultPrevented;
  if (link && plain && asked.view === "home") leaveThrough(link);
});

route();
if (asked.view !== "home") arriveThrough();
