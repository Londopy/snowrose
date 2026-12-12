/** What the map paints over each peak's terrain picture. Red is the slope in degrees, green the zone plus 1. */

// the lowest whole degree of each class; 45 itself is still "35 to 45"
export const SLOPE_STEPS = [25, 30, 35, 46];

/** 0 for under 25 degrees, then 25 to 30, 30 to 35, 35 to 45 and over 45. */
export function slopeClass(degrees) {
  return SLOPE_STEPS.filter((step) => degrees >= step).length;
}

function lined(x, y, { size, angle, width }) {
  const t = (angle * Math.PI) / 180;
  // distance across the lines, which run along the pattern's own y axis
  const across = x * Math.cos(t) + y * Math.sin(t);
  const off = (((across - size / 2) % size) + size) % size;
  return Math.min(off, size - off) <= width / 2;
}

function dotted(x, y, { size, r }) {
  const dx = (x % size) + 0.5 - size / 2;
  const dy = (y % size) + 0.5 - size / 2;
  return dx * dx + dy * dy <= r * r;
}

function shade(fill, x, y) {
  if (fill.kind === "lines" && lined(x, y, fill)) return fill.ink;
  if (fill.kind === "dots" && dotted(x, y, fill)) return fill.ink;
  return fill.back;
}

/**
 * The picture to lay on the map, as RGBA. By "slope" every pixel takes its slope class's colour.
 * By anything else zones[z] names the fill of zone z, as the roses use them, and ground outside
 * the zones stays clear.
 */
export function paint(pixels, width, mode, zones, palette) {
  const out = new Uint8ClampedArray(pixels.length);
  for (let i = 0; i < pixels.length; i += 4) {
    const zone = pixels[i + 1] - 1;
    let rgb = null;
    if (mode === "slope") rgb = palette.slope[slopeClass(pixels[i])];
    else if (zone >= 0) rgb = shade(palette.fills[zones[zone]], (i / 4) % width, Math.floor(i / 4 / width));
    if (rgb) out.set([rgb[0], rgb[1], rgb[2], 255], i);
  }
  return out;
}

/** The slope and zone at a pixel; zone is null off the judged ground, and the whole is null off the picture. */
export function readPixel(pixels, width, x, y) {
  if (x < 0 || y < 0 || x >= width || y >= pixels.length / 4 / width) return null;
  const i = 4 * (y * width + x);
  return { slope: pixels[i], zone: pixels[i + 1] ? pixels[i + 1] - 1 : null };
}

const mercator = (lat) => Math.log(Math.tan(Math.PI / 4 + (lat * Math.PI) / 360));

/** The pixel of a square picture, size across, that a place falls in. corners are [lon, lat] from the top left, clockwise. */
export function pixelAt(corners, size, lon, lat) {
  const [[west, north], , [east, south]] = corners;
  const x = Math.floor(((lon - west) / (east - west)) * size);
  const y = Math.floor(((mercator(north) - mercator(lat)) / (mercator(north) - mercator(south))) * size);
  return { x, y };
}
