import assert from "node:assert/strict";
import { test } from "node:test";

import { paint, pixelAt, readPixel, slopeClass } from "../src/overlay.js";

const WHITE = [255, 255, 255];
const BLUE = [11, 74, 148];
const BLACK = [17, 17, 17];
const PALETTE = {
  slope: [null, [1, 1, 1], [2, 2, 2], [3, 3, 3], [4, 4, 4]],
  fills: {
    "p-s1": { kind: "flat", back: WHITE },
    "p-s4": { kind: "flat", back: BLUE },
    "p-l2": { kind: "lines", size: 4, angle: 45, width: 1.7, back: WHITE, ink: BLACK },
    "p-l1": { kind: "dots", size: 6, r: 1.3, back: WHITE, ink: BLACK },
  },
};

// a picture as the map reads it back: red is the slope, green the zone plus 1
function picture(cells) {
  return Uint8ClampedArray.from(cells.flatMap(([slope, zone]) => [slope, zone == null ? 0 : zone + 1, 0, 255]));
}

const at = (out, i) => [...out.slice(4 * i, 4 * i + 4)];
const zonesWith = (fills) => Array.from({ length: 40 }, (_, z) => fills[z] ?? "p-s1");

test("slope classes break at 25, 30, 35 and over 45 degrees", () => {
  assert.deepEqual([0, 24, 25, 29, 30, 34, 35, 45, 46, 90].map(slopeClass), [0, 0, 1, 1, 2, 2, 3, 3, 4, 4]);
});

test("by slope every pixel is painted, judged or not, and gentle ground is left clear", () => {
  const out = paint(picture([[10, null], [27, 3], [32, null], [50, 3]]), 2, "slope", null, PALETTE);
  assert.deepEqual(at(out, 0), [0, 0, 0, 0]);
  assert.deepEqual(at(out, 1), [1, 1, 1, 255]);
  assert.deepEqual(at(out, 2), [2, 2, 2, 255]);
  assert.deepEqual(at(out, 3), [4, 4, 4, 255]);
});

test("by surface a pixel takes its zone's fill and ground the model does not judge is left clear", () => {
  const zones = zonesWith({ 3: "p-s4" });
  const out = paint(picture([[40, 3], [40, 0], [40, null], [10, 39]]), 2, "surface", zones, PALETTE);
  assert.deepEqual(at(out, 0), [...BLUE, 255]);
  assert.deepEqual(at(out, 1), [...WHITE, 255]);
  assert.deepEqual(at(out, 2), [0, 0, 0, 0]);
  assert.deepEqual(at(out, 3), [...WHITE, 255]);
});

test("a problem's levels are painted the same way", () => {
  const out = paint(picture([[40, 8], [40, 8], [40, 9], [40, null]]), 2, "wet", zonesWith({ 8: "p-s4" }), PALETTE);
  assert.deepEqual([0, 1, 2, 3].map((i) => at(out, i)[3]), [255, 255, 255, 0]);
  assert.deepEqual(at(out, 0), [...BLUE, 255]);
  assert.deepEqual(at(out, 2), [...WHITE, 255]);
});

function shares(fill) {
  const n = 24;
  const out = paint(picture(Array(n * n).fill([40, 5])), n, "wet", zonesWith({ 5: fill }), PALETTE);
  let ink = 0;
  for (let i = 0; i < n * n; i++) {
    const rgb = at(out, i).slice(0, 3);
    assert.ok(rgb.join() === BLACK.join() || rgb.join() === WHITE.join());
    assert.equal(at(out, i)[3], 255);
    if (rgb.join() === BLACK.join()) ink += 1;
  }
  return ink / (n * n);
}

test("lined and dotted fills keep their pattern, so levels can be told apart without colour", () => {
  const lines = shares("p-l2");
  const dots = shares("p-l1");
  assert.ok(lines > 0.3 && lines < 0.6, `lines cover ${lines}`);
  assert.ok(dots > 0.05 && dots < 0.3, `dots cover ${dots}`);
  assert.equal(shares("p-s1"), 0);
});

test("a pixel is read back as its slope and zone", () => {
  const pixels = picture([[10, null], [27, 3], [32, 39], [50, 0]]);
  assert.deepEqual(readPixel(pixels, 2, 1, 0), { slope: 27, zone: 3 });
  assert.deepEqual(readPixel(pixels, 2, 0, 1), { slope: 32, zone: 39 });
  assert.deepEqual(readPixel(pixels, 2, 0, 0), { slope: 10, zone: null });
  assert.equal(readPixel(pixels, 2, 2, 0), null);
  assert.equal(readPixel(pixels, 2, 0, -1), null);
});

test("a place on the map falls in the picture's pixel that covers it", () => {
  const corners = [[-117.67, 34.31], [-117.62, 34.31], [-117.62, 34.27], [-117.67, 34.27]];
  assert.deepEqual(pixelAt(corners, 500, -117.67, 34.31), { x: 0, y: 0 });
  // half way in degrees is a little past half way on the map, which stretches northward
  assert.deepEqual(pixelAt(corners, 500, -117.645, 34.29), { x: 250, y: 250 });
  assert.deepEqual(pixelAt(corners, 500, -117.6201, 34.2701), { x: 499, y: 498 });
  assert.equal(pixelAt(corners, 500, -117.7, 34.29).x < 0, true);
});
