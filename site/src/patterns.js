import { h, s } from "./dom.js";

const flat = (back) => ({ kind: "flat", back });
const lines = (size, angle, width, back, ink) => ({ kind: "lines", size, angle, width, back, ink });
const dots = (size, r, back, ink) => ({ kind: "dots", size, r, back, ink });

/**
 * Fills for the roses, the strips and the map: p-s0 to p-s6 for the surface classes, p-l0 to p-l3 for the
 * concern levels, p-w0 to p-w4 for snow water, p-t1 to p-t4 for shares of steep ground, p-g1 to p-g4 for
 * slope classes, p-flat for ground that is not steep, p-fc over forecast hours.
 */
export const FILLS = {
  "p-s0": lines(7, 45, 1, "--bare", "--thawed"),
  "p-s1": flat("--snow"),
  "p-s2": lines(6, 60, 1.2, "--snow", "--frozen"),
  "p-s3": lines(8, 0, 1, "--firm", "--frozen"),
  "p-s4": flat("--frozen"),
  "p-s5": dots(6, 1.3, "--softened", "--thawed"),
  "p-s6": lines(5, 90, 1.2, "--thawed", "--snow"),
  "p-flat": dots(5, 0.7, "--no-face", "--share-3"),
  "p-fc": lines(5, -45, 1, "--forecast-wash", "--forecast-ink"),
  "p-l0": flat("--snow"),
  "p-l1": dots(6, 1.3, "--snow", "--level"),
  "p-l2": lines(4, 45, 1.7, "--snow", "--level"),
  "p-l3": flat("--level"),
  "p-w0": lines(7, 45, 1, "--bare", "--thawed"),
  "p-w1": flat("--water-1"),
  "p-w2": flat("--water-2"),
  "p-w3": flat("--water-3"),
  "p-w4": flat("--frozen"),
  "p-t1": flat("--share-1"),
  "p-t2": flat("--share-2"),
  "p-t3": flat("--share-3"),
  "p-t4": flat("--level"),
  "p-g1": flat("--slope-1"),
  "p-g2": flat("--slope-2"),
  "p-g3": flat("--slope-3"),
  "p-g4": flat("--slope-4"),
};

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
    s("rect", { width: 26, height: 16, fill: `url(#${fill})` }), s("rect", { class: "edge", width: 26, height: 16 })), label);
}

/** A key to fills: entries are [fill id, label]. */
export const legend = (entries) => h("ul", { class: "legend" }, entries.map(([fill, label]) => swatch(fill, label)));
