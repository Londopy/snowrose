import { h, s } from "./dom.js";
import { keep, kept } from "./store.js";

const flat = (back) => ({ kind: "flat", back });
const lines = (size, angle, width, back, ink) => ({ kind: "lines", size, angle, width, back, ink });
const dots = (size, r, back, ink) => ({ kind: "dots", size, r, back, ink });

/**
 * Fills for the roses, the strips and the map: p-s0 to p-s6 for the surface classes, p-l0 to p-l3 for the
 * concern levels, p-w0 to p-w4 for snow water, p-t1 to p-t4 for shares of steep ground, p-g1 to p-g4 for
 * slope classes, p-flat for ground that is not steep, p-fc over forecast hours.
 */
export const FILLS = {
  "p-s0": lines(8, 45, 1.2, "--sr-none", "--sr-none-ink"),
  "p-s1": flat("--sr-powder"),
  "p-s2": lines(7, 135, 1.2, "--sr-wind", "--sr-wind-ink"),
  "p-s3": lines(8, 0, 1, "--sr-firm", "--sr-ice"),
  "p-s4": flat("--sr-ice"),
  "p-s5": dots(6, 1.3, "--sr-soft", "--sr-wet"),
  "p-s6": lines(5, 90, 1.2, "--sr-wet", "--sr-powder"),
  "p-flat": dots(5, 0.7, "--sr-flat", "--sr-share-3"),
  "p-fc": lines(6, -45, 1.4, "--forecast-wash", "--forecast-ink"),
  "p-l0": flat("--sr-powder"),
  "p-l1": dots(6, 1.3, "--sr-watch", "--sr-wet"),
  "p-l2": lines(4, 45, 1.4, "--sr-raised", "--sr-on-raised"),
  "p-l3": flat("--sr-wet"),
  "p-w0": lines(8, 45, 1.2, "--sr-none", "--sr-none-ink"),
  "p-w1": flat("--sr-swe-1"),
  "p-w2": flat("--sr-swe-2"),
  "p-w3": flat("--sr-swe-3"),
  "p-w4": flat("--sr-swe-4"),
  "p-t1": flat("--sr-share-1"),
  "p-t2": flat("--sr-share-2"),
  "p-t3": flat("--sr-share-3"),
  "p-t4": flat("--sr-share-4"),
  "p-g1": flat("--slope-1"),
  "p-g2": flat("--slope-2"),
  "p-g3": flat("--slope-3"),
  "p-g4": flat("--slope-4"),
};

/** The face as drawn: with patterns off only its ground colour, except the forecast hatch, which has no colour of its own. */
const ALWAYS = ["p-fc", "p-flat"];
export const faced = (id, fill, on) => (on || ALWAYS.includes(id) ? fill : flat(fill.back));

export const patternsOn = () => document.documentElement.dataset.patterns === "on";

/** Patterns as this browser kept them; a reader who asked for more contrast starts with them on. */
export function applyPatterns(on = kept("patterns", matchMedia("(prefers-contrast: more)").matches)) {
  document.documentElement.dataset.patterns = on ? "on" : "off";
}

export function setPatterns(on) {
  keep("patterns", on);
  applyPatterns(on);
}

function mark({ kind, size, angle, width, r, ink }) {
  if (kind === "lines") return s("line", { x1: size / 2, y1: 0, x2: size / 2, y2: size, "stroke-width": width, style: `stroke:var(${ink})` });
  return kind === "dots" ? s("circle", { cx: size / 2, cy: size / 2, r, style: `fill:var(${ink})` }) : null;
}

function tile(id, fill) {
  const size = fill.size ?? 8;
  return s("pattern", {
    id, width: size, height: size, patternUnits: "userSpaceOnUse", patternTransform: fill.angle ? `rotate(${fill.angle})` : null,
  }, s("rect", { width: size, height: size, style: `fill:var(${fill.back})` }), mark(fill));
}

export function patterns() {
  return s("svg", { class: "defs", width: 0, height: 0, "aria-hidden": "true" }, s("defs", {},
    Object.entries(FILLS).map(([id, fill]) => tile(id, fill))));
}

function swatch(fill, label) {
  return h("li", {}, s("svg", { width: 26, height: 16, "aria-hidden": "true" },
    s("rect", { width: 26, height: 16, fill: `url(#${fill})` }), s("rect", { class: "edge", width: 26, height: 16, rx: 4 })), label);
}

/** A key to fills: entries are [fill id, label]. */
export const legend = (entries) => h("ul", { class: "legend" }, entries.map(([fill, label]) => swatch(fill, label)));
