import assert from "node:assert/strict";
import test from "node:test";

import { short } from "../src/copy.js";
import { cover, depthIn } from "../src/depth.js";

const ASPECTS = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"];
const SUN = ["E", "SE", "S", "SW"];
const SHADE = ["W", "NW", "N", "NE"];
const BAND = 1;

// one band's water and surface by aspect name; the other band is deep snow that must not leak in
function hour(water, surface = {}, flat = []) {
  const at = (name, of, other) => (name in of ? of[name] : other);
  return {
    swe_mm: [...Array(8).fill(900), ...ASPECTS.map((name) => at(name, water, 0))],
    surface: [...Array(8).fill(3), ...ASPECTS.map((name) => at(name, surface, name in water && water[name] > 0 ? 3 : 0))],
    has_terrain: [...Array(8).fill(1), ...ASPECTS.map((name) => (flat.includes(name) ? 0 : 1))],
  };
}
const said = (now, group) => short.depth.amount(cover(now, BAND, ASPECTS, group));

test("depth is a range from how dense settled snow can be", () => {
  const [low, high] = depthIn(100, 3);
  assert.equal(low.toFixed(1), "8.7");
  assert.equal(high.toFixed(1), "15.7");
});

test("a powder surface may be lighter snow, so its depth can be greater", () => {
  assert.equal(depthIn(100, 1)[1].toFixed(1), "32.8");
  assert.equal(depthIn(100, 1)[0].toFixed(1), "8.7");
});

test("a side with snow on every steep slope gives its shallowest to its deepest", () => {
  assert.equal(said(hour({ E: 30, SE: 30, S: 30, SW: 30 }), SUN), "about 3 to 5 in");
  assert.equal(said(hour({ W: 89, NW: 153, N: 173, NE: 146 }), SHADE), "about 8 in to 2.5 ft");
  assert.equal(said(hour({ W: 150, NW: 153, N: 173, NE: 146 }), SHADE), "about 1 to 2.5 ft");
});

test("a side that is bare in places starts at none", () => {
  assert.equal(said(hour({ E: 86, SE: 18, SW: 23 }), SUN), "none to about 14 in");
});

test("a bare side is none, and a dusting is a trace", () => {
  assert.equal(said(hour({}), SUN), "none");
  assert.equal(said(hour({ E: 1, SE: 2 }), SUN), "a trace at most");
});

test("only steep ground in the picked band is counted", () => {
  assert.equal(said(hour({ E: 400, SE: 30, S: 30, SW: 30 }, {}, ["E"]), SUN), "about 3 to 5 in");
  assert.equal(said(hour({}, {}, SUN), SUN), "no steep ground");
});
