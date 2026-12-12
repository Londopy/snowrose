import areas from "./areas.json" with { type: "json" };
import * as copy from "./copy.js";
import { h } from "./dom.js";
import { summary } from "./summary.js";
import { ageHours, clock, dateLabel, isStale } from "./time.js";

const part = (id) => document.getElementById(id);
let onMap = null;

/** Let the overview's map go when the page is left. */
export function clear() {
  onMap?.remove();
  onMap = null;
}

/** The overview's empty parts, for draw to fill: top goes in the header, body under the notice. */
export function parts() {
  return {
    top: [h("div", { class: "head" }, h("div", { class: "title" },
      h("h1", {}, copy.home.heading),
      h("p", { class: "sub" }, copy.home.intro(areas.reduce((n, area) => n + area.peaks.length, 0)))))],
    body: [h("main", { id: "main", class: "wrap" },
      h("div", { id: "home-state" }),
      h("ol", { id: "areas", class: "plate areas" }),
      h("section", { id: "map", class: "plate" }, h("h2", {}, copy.map.heading), h("div", { id: "map-box" })))],
  };
}

// the map's code is asked for only when the reader nears it, after the list is drawn
function watchMap() {
  const box = part("map-box");
  if (box.dataset.asked) return;
  box.dataset.asked = "yes";
  const seen = new IntersectionObserver(([entry]) => {
    if (!entry.isIntersecting) return;
    seen.disconnect();
    openMap(false);
  }, { rootMargin: "400px" });
  seen.observe(box);
}

const read = (slug, { slope, zone }) => (zone == null ? copy.map.notJudged(copy.map.degrees(slope)) : `${copy.map.degrees(slope)}.`);

async function openMap(byHand) {
  const box = part("map-box");
  box.replaceChildren(h("p", { role: "status" }, copy.map.loading));
  let showMap;
  try {
    ({ showMap } = await import("./map.js"));
  } catch {
    box.replaceChildren(h("p", { role: "alert" }, copy.map.failed, " ",
      h("button", { type: "button", class: "plain", onclick: () => openMap(true) }, copy.map.again)));
    return;
  }
  if (!box.isConnected) return;
  onMap = showMap(box, {
    current: null, label: copy.map.labelAll, modes: ["slope"], mode: "slope", read,
    peaks: areas.flatMap((area) => area.peaks.map(({ slug, name }) => ({ slug, name, href: `?peak=${slug}` }))),
  });
  if (byHand) onMap.focus();
}

function age(entry, now) {
  if (!entry.valid) return copy.state.noRun;
  const said = copy.page.newest(clock(entry.valid), dateLabel(entry.valid), copy.ago(ageHours(entry.valid, now)));
  return isStale(entry.valid, now) ? [said, " ", h("strong", {}, copy.home.old)] : said;
}

// an area that has run carries every number the sentences need; one that has not carries valid: null
function readable(entry) {
  if (!entry) return false;
  if (entry.valid === null) return true;
  return !Number.isNaN(Date.parse(entry.valid)) && Boolean(entry.wind) && Array.isArray(entry.ice) && Array.isArray(entry.concerns);
}

// the peaks are links whatever could be loaded; entry is the area's part of overview.json once that is in
function row({ name, peaks }, entry, loaded, now) {
  const names = Object.fromEntries(peaks.map((peak) => [peak.slug, peak.name]));
  const ok = readable(entry);
  const ran = ok && entry.valid;
  return h("li", { "data-old": Boolean(ran) && isStale(entry.valid, now) },
    h("div", { class: "where" },
      h("h2", {}, h("a", { href: `?peak=${peaks[0].slug}` }, name)),
      loaded ? h("p", { class: "sub" }, ok ? age(entry, now) : copy.home.unreadable) : null),
    h("div", { class: "what" },
      ran ? h("ul", { class: "said" }, summary(entry, names).map((line) => h("li", {}, line))) : null,
      h("ul", { class: "peaklist", "aria-label": copy.home.peaksOf(name) },
        peaks.map((peak) => h("li", {}, h("a", { href: `?peak=${peak.slug}` }, peak.name))))));
}

function state({ error, loading }, retry) {
  if (loading) return [h("p", { class: "loading", role: "status" }, copy.state.loading)];
  if (!error) return [];
  return [h("section", { class: "plate state", role: "alert" },
    h("h2", {}, copy.state.failed),
    h("p", {}, copy.state.reasons[error.reason](error.file)),
    h("p", { class: "actions" }, h("button", { type: "button", class: "plain", onclick: retry }, copy.state.retry)))];
}

/** Draw the areas from overview.json, or without their numbers while it is loading or could not be had. */
export function draw({ overview, error, loading }, now, retry) {
  part("home-state").replaceChildren(...state({ error, loading }, retry));
  const list = part("areas");
  const links = () => [...list.querySelectorAll("a")];
  // every link is redrawn each minute; the one in use keeps the focus
  const held = links().indexOf(document.activeElement);
  list.replaceChildren(...areas.map((area) => row(area, overview?.areas?.[area.area], Boolean(overview), now)));
  if (held >= 0) links()[held].focus({ preventScroll: true });
  if (!loading) watchMap();
}
