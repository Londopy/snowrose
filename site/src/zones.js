import { level } from "./concern.js";
import { feet } from "./units.js";

const ASPECTS = 8;
const BANDS = 5;

const inBand = (band) => Array.from({ length: ASPECTS }, (_, a) => band * ASPECTS + a);

/** Bands where a peak has any steep ground, lowest first. */
export function steepBands(cells) {
  return Array.from({ length: BANDS }, (_, b) => b).filter((b) => inBand(b).some((z) => cells[z] > 0));
}

/** A band's bottom and top in feet, to the nearest hundred. */
export function bandFeet(edges, band) {
  return [edges[band], edges[band + 1]].map((m) => Math.round(feet(m) / 100) * 100);
}

/** How many steep zones are in a surface state, and how many steep zones there are. */
export function countState(surface, hasTerrain, state) {
  const steep = surface.filter((_, z) => hasTerrain[z]);
  return [steep.filter((s) => s === state).length, steep.length];
}

/** The highest level a problem reaches on a band's steep ground and the aspects at it, or null with no steep ground. */
export function topOfBand(values, hasTerrain, band, lines) {
  const steep = inBand(band).filter((z) => hasTerrain[z]);
  if (!steep.length) return null;
  const word = level(Math.max(...steep.map((z) => values[z])), lines);
  const raised = level(0, lines) !== word;
  return { word, aspects: raised ? steep.filter((z) => level(values[z], lines) === word).map((z) => z % ASPECTS) : [] };
}
