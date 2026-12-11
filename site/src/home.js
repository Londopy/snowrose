import areas from "./areas.json" with { type: "json" };
import * as copy from "./copy.js";
import { h } from "./dom.js";
import { summary } from "./summary.js";
import { ageHours, clock, dateLabel, isStale } from "./time.js";

const part = (id) => document.getElementById(id);

/** The overview's empty parts, for draw to fill. */
export function parts() {
  return [
    h("main", { id: "main", class: "wrap" },
      h("div", { class: "head" }, h("div", { class: "title" },
        h("h1", {}, copy.home.heading),
        h("p", { class: "sub" }, copy.home.intro(areas.reduce((n, area) => n + area.peaks.length, 0))))),
      h("div", { id: "home-state" }),
      h("ol", { id: "areas", class: "plate areas" })),
  ];
}

function age(entry, now) {
  if (!entry.valid) return copy.state.noRun;
  const said = copy.page.newest(clock(entry.valid), dateLabel(entry.valid), copy.ago(ageHours(entry.valid, now)));
  return isStale(entry.valid, now) ? [said, " ", h("strong", {}, copy.home.old)] : said;
}

// the peaks are links whatever could be loaded; entry is the area's part of overview.json, when there is one
function row({ name, peaks }, entry, now) {
  const names = Object.fromEntries(peaks.map((peak) => [peak.slug, peak.name]));
  return h("li", { "data-old": Boolean(entry?.valid) && isStale(entry.valid, now) },
    h("div", { class: "where" },
      h("h2", {}, h("a", { href: `?peak=${peaks[0].slug}` }, name)),
      entry ? h("p", { class: "sub" }, age(entry, now)) : null),
    h("div", { class: "what" },
      entry?.valid ? h("ul", { class: "said" }, summary(entry, names).map((line) => h("li", {}, line))) : null,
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
  part("areas").replaceChildren(...areas.map((area) => row(area, overview?.areas[area.area], now)));
}
