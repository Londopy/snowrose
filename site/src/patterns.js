import { s } from "./dom.js";

const tile = (id, size, rotate, ...kids) => s("pattern", {
  id, width: size, height: size, patternUnits: "userSpaceOnUse", patternTransform: rotate ? `rotate(${rotate})` : null,
}, ...kids);
const ground = (size, color) => s("rect", { width: size, height: size, style: `fill:var(${color})` });
const flat = (id, color) => tile(id, 8, 0, ground(8, color));
const lines = (id, size, angle, width, back, ink) => tile(id, size, angle, ground(size, back),
  s("line", { x1: size / 2, y1: 0, x2: size / 2, y2: size, "stroke-width": width, style: `stroke:var(${ink})` }));
const dots = (id, size, r, back, ink) => tile(id, size, 0, ground(size, back),
  s("circle", { cx: size / 2, cy: size / 2, r, style: `fill:var(${ink})` }));

/**
 * Fills for the roses and strips: p-s0 to p-s6 for the surface classes, p-l0 to p-l3 for the
 * concern levels, p-w0 to p-w4 for snow water, p-t1 to p-t4 for shares of steep ground, p-flat for ground that is not steep, p-fc over forecast hours.
 */
export function patterns() {
  return s("svg", { class: "defs", width: 0, height: 0, "aria-hidden": "true" }, s("defs", {},
    lines("p-s0", 7, 45, 1, "--bare", "--thawed"),
    flat("p-s1", "--snow"),
    lines("p-s2", 6, 60, 1.2, "--snow", "--frozen"),
    lines("p-s3", 8, 0, 1, "--firm", "--frozen"),
    flat("p-s4", "--frozen"),
    dots("p-s5", 6, 1.3, "--softened", "--thawed"),
    lines("p-s6", 5, 90, 1.2, "--thawed", "--snow"),
    dots("p-flat", 5, 0.7, "--no-face", "--share-3"),
    lines("p-fc", 5, -45, 1, "--forecast-wash", "--forecast-ink"),
    flat("p-l0", "--snow"),
    dots("p-l1", 6, 1.3, "--snow", "--level"),
    lines("p-l2", 4, 45, 1.7, "--snow", "--level"),
    flat("p-l3", "--level"),
    lines("p-w0", 7, 45, 1, "--bare", "--thawed"),
    flat("p-w1", "--water-1"),
    flat("p-w2", "--water-2"),
    flat("p-w3", "--water-3"),
    flat("p-w4", "--frozen"),
    flat("p-t1", "--share-1"),
    flat("p-t2", "--share-2"),
    flat("p-t3", "--share-3"),
    flat("p-t4", "--level"),
  ));
}
