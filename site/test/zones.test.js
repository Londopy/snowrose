import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

import { bandFeet, countState, steepBands, topOfBand } from "../src/zones.js";

const outlook = JSON.parse(readFileSync(new URL("../fixtures/outlook/baldy/latest.json", import.meta.url), "utf8"));
const LINES = { watch: 20, elevated: 45, strong: 75 };
const ALL = Array(40).fill(true);

test("only bands with steep ground are offered", () => {
  assert.deepEqual(steepBands(outlook.peaks.baldy.cells), [1, 2, 3]);
  assert.deepEqual(steepBands(outlook.peaks.harwood.cells), [0, 1, 2, 3]);
  assert.deepEqual(steepBands(Array(40).fill(0)), []);
});

test("a band's edges are feet to the nearest hundred", () => {
  assert.deepEqual(bandFeet(outlook.band_edges_m, 3), [9500, 10500]);
  assert.deepEqual(bandFeet(outlook.band_edges_m, 0), [6600, 7500]);
});

test("a surface state is counted on steep ground only", () => {
  const surface = [4, 4, 4, 2, ...Array(36).fill(1)];
  const steep = [true, false, true, true, ...Array(36).fill(true)];
  assert.deepEqual(countState(surface, steep, 4), [2, 39]);
});

test("a band's highest level comes with the aspects at it", () => {
  const wet = Array(40).fill(0);
  wet.splice(24, 8, 0, 1, 24, 28, 28, 27, 26, 3);
  assert.deepEqual(topOfBand(wet, ALL, 3, LINES), { word: "watch", zones: [26, 27, 28, 29, 30], aspects: [2, 3, 4, 5, 6] });
  assert.deepEqual(topOfBand(wet, ALL, 2, LINES), { word: "none noted", zones: [16, 17, 18, 19, 20, 21, 22, 23], aspects: [] });
});

test("ground that is not steep cannot raise a band's level", () => {
  const wind = Array(40).fill(0);
  wind[9] = 99;
  wind[10] = 50;
  const steep = ALL.map((_, z) => z !== 9);
  assert.deepEqual(topOfBand(wind, steep, 1, LINES), { word: "elevated", zones: [10], aspects: [2] });
  assert.equal(topOfBand(wind, Array(40).fill(false), 1, LINES), null);
});
