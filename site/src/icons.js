import { s } from "./dom.js";

const SPOKES = (r) => `M0-${r}V${r}M-${r} 0H${r}`;
const diagonals = (r) => {
  const d = (r * Math.SQRT1_2).toFixed(2);
  return `M-${d}-${d} ${d} ${d}M-${d} ${d} ${d}-${d}`;
};

/** A small rose: rings of the given radii under eight spokes. */
export function roseMark(attrs, rings) {
  const edge = Math.max(...rings);
  return s("svg", { "aria-hidden": "true", viewBox: "-12 -12 24 24", fill: "none", ...attrs },
    rings.map((r) => s("circle", { r })), s("path", { d: SPOKES(edge) + diagonals(edge) }));
}

const stroked = (attrs, d) => s("svg", {
  "aria-hidden": "true", viewBox: "0 0 24 24", fill: "none", stroke: "currentColor", "stroke-linecap": "round", "stroke-linejoin": "round", ...attrs,
}, s("path", { d }));

export const chevron = () => stroked({ width: 22, height: 22, "stroke-width": 2.2 }, "M6 9l6 6 6-6");

/** An arrow that points the way the wind blows, from where it comes from in degrees. */
export const windArrow = (fromDeg) => stroked({
  class: "wind-arrow", width: 24, height: 24, "stroke-width": 2.6, style: `--to:${(fromDeg + 180) % 360}deg`,
}, "M12 20V4M6 10l6-6 6 6");
