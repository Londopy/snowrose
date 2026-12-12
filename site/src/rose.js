import { s } from "./dom.js";

const ASPECTS = 8;
const BANDS = 5;
const HUB = 20;
const RING = 26;
const EDGE = HUB + BANDS * RING;
const MOVES = { ArrowRight: [0, 1], ArrowLeft: [0, -1], ArrowUp: [1, 0], ArrowDown: [-1, 0] };

function point(r, degrees) {
  const t = (degrees * Math.PI) / 180;
  return `${(r * Math.sin(t)).toFixed(2)} ${(-r * Math.cos(t)).toFixed(2)}`;
}

// the highest band is the innermost ring, as avalanche roses are drawn
const inner = (band) => HUB + (BANDS - 1 - band) * RING;

function wedge(z) {
  const r0 = inner(Math.floor(z / ASPECTS));
  const r1 = r0 + RING;
  const t0 = (z % ASPECTS) * 45 - 22.5;
  const t1 = t0 + 45;
  return `M${point(r1, t0)}A${r1} ${r1} 0 0 1 ${point(r1, t1)}L${point(r0, t1)}A${r0} ${r0} 0 0 0 ${point(r0, t0)}Z`;
}

function moved(z, key) {
  const [up, round] = MOVES[key];
  const band = Math.min(BANDS - 1, Math.max(0, Math.floor(z / ASPECTS) + up));
  return band * ASPECTS + ((z % ASPECTS) + round + ASPECTS) % ASPECTS;
}

/**
 * An aspect and elevation rose: 8 sectors, 5 rings. zones[z] is { fill, name, off }.
 * One zone takes Tab; the arrow keys move between zones and Enter or Space picks one.
 * Zones that are off (no steep ground) can be reached but not picked.
 */
export function rose({ id, label, zones, aspects, band, picked, onPick, small }) {
  const start = picked ?? band * ASPECTS;
  const cells = zones.map((zone, z) => s("path", {
    class: zone.off ? "zone off" : "zone",
    d: wedge(z),
    fill: zone.fill,
    role: "button",
    tabindex: z === start ? 0 : -1,
    "aria-label": zone.name,
    "aria-pressed": zone.off ? null : String(z === picked),
    "aria-disabled": zone.off ? "true" : null,
    "data-zone": z,
    "data-key": `${id}:${z}`,
    // rings count out from the middle, for the order they are drawn in
    style: `--r:${BANDS - 1 - Math.floor(z / ASPECTS)}`,
  }, s("title", {}, zone.name)));
  const cursor = s("path", { class: "cursor" });
  // a focus listener on the svg itself would make Chromium give the svg a Tab stop of its own
  cells.forEach((cell, z) => cell.addEventListener("focus", () => cursor.setAttribute("d", wedge(z))));
  const names = (small ? aspects.slice(0, 1) : aspects).map((name, a) => {
    const [x, y] = point(EDGE + (small ? 17 : 14), a * 45).split(" ");
    return s("text", { class: "compass", x, y, "aria-hidden": "true" }, name);
  });
  const svg = s("svg", { class: small ? "rose small" : "rose", viewBox: "-180 -180 360 360", role: "group", "aria-label": label },
    ...cells,
    s("circle", { class: "ring", r: inner(band) }),
    s("circle", { class: "ring", r: inner(band) + RING }),
    picked == null ? null : s("path", { class: "sel halo", d: wedge(picked) }),
    picked == null ? null : s("path", { class: "sel", d: wedge(picked) }),
    cursor,
    ...names,
  );
  const pick = (cell) => {
    if (cell && !zones[cell.dataset.zone].off) onPick(Number(cell.dataset.zone));
  };
  svg.addEventListener("click", (event) => pick(event.target.closest("[data-zone]")));
  svg.addEventListener("keydown", (event) => {
    const z = Number(event.target.dataset.zone);
    if (event.key in MOVES) {
      event.preventDefault();
      const to = moved(z, event.key);
      cells[z].setAttribute("tabindex", -1);
      cells[to].setAttribute("tabindex", 0);
      cells[to].focus();
    } else if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      pick(event.target);
    }
  });
  return svg;
}
