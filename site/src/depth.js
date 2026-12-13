import { inches } from "./units.js";

// kg of water in a cubic metre of snow: settled or refrozen snow, and the lightest a powder surface may sit on
const SETTLED = [250, 450];
const LIGHT = 120;
const POWDER = 1;

/** How deep a zone's snow may be, in inches, as [least, most]: its water over how dense such snow can be. */
export function depthIn(sweMm, surface) {
  const deep = (density) => inches((sweMm / density) * 1000);
  return [deep(SETTLED[1]), deep(surface === POWDER ? LIGHT : SETTLED[0])];
}

/** One zone's depth range at an hour; bare ground is none whatever water the file holds. */
export const zoneDepth = (now, z) => (now.surface[z] === 0 ? [0, 0] : depthIn(now.swe_mm[z], now.surface[z]));

/** The newest hour's depth over a group's steep slopes on one band: least and most, and whether any slope is bare. */
export function cover(now, band, aspects, group) {
  const zones = group.map((name) => band * aspects.length + aspects.indexOf(name)).filter((z) => now.has_terrain[z]);
  if (!zones.length) return null;
  const depths = zones.map((z) => zoneDepth(now, z));
  return {
    low: Math.min(...depths.map(([low]) => low)),
    high: Math.max(...depths.map(([, high]) => high)),
    bare: depths.some(([, high]) => high === 0),
  };
}
