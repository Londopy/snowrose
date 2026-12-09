import assert from "node:assert/strict";
import test from "node:test";

import { level, zone } from "../src/concern.js";

test("levels read from the file's lines", () => {
  const lines = { watch: 20, elevated: 45, strong: 75 };
  assert.deepEqual([0, 19, 20, 44, 45, 74, 75, 120].map((v) => level(v, lines)),
    ["none noted", "none noted", "watch", "watch", "elevated", "elevated", "strong signal", "strong signal"]);
});

test("zones are counted band first", () => {
  assert.equal(zone(0, 0), 0);
  assert.equal(zone(3, 4), 28);
  assert.equal(zone(4, 7), 39);
});
