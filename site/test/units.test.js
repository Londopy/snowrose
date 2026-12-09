import assert from "node:assert/strict";
import test from "node:test";

import { compass, fahrenheit, feet, inches, inchesOfSnow, mph } from "../src/units.js";

test("snow is ten to one, rain is not", () => {
  assert.equal(inchesOfSnow(25.4), 10);
  assert.equal(inches(25.4), 1);
});

test("heights, temperatures and wind in the units on the page", () => {
  assert.equal(Math.round(feet(2900)), 9514);
  assert.equal(fahrenheit(0), 32);
  assert.equal(fahrenheit(-10), 14);
  assert.equal(Math.round(mph(10) * 10) / 10, 22.4);
});

test("a bearing reads as one of eight points", () => {
  assert.deepEqual([0, 22, 23, 45, 90, 180, 270, 337, 338, 359].map(compass),
    ["N", "N", "NE", "NE", "E", "S", "W", "NW", "N", "N"]);
});
