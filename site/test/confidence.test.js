import assert from "node:assert/strict";
import { test } from "node:test";

import { confidence, weakest } from "../src/confidence.js";

const lines = { high: 80, medium: 60 };
const now = { lagH: 0, leadH: 0, lines };

test("the share of runs that agree sets the word", () => {
  assert.equal(confidence(100, now), "high");
  assert.equal(confidence(80, now), "high");
  assert.equal(confidence(79, now), "medium");
  assert.equal(confidence(60, now), "medium");
  assert.equal(confidence(59, now), "low");
  assert.equal(confidence(0, now), "low");
});

test("the file's own lines are the ones used", () => {
  assert.equal(confidence(85, { ...now, lines: { high: 90, medium: 70 } }), "medium");
});

test("weather more than 6 hours old is low whatever the runs say", () => {
  assert.equal(confidence(100, { ...now, lagH: 6 }), "high");
  assert.equal(confidence(100, { ...now, lagH: 6.1 }), "low");
});

test("more than a day ahead is never high", () => {
  assert.equal(confidence(100, { ...now, leadH: 24 }), "high");
  assert.equal(confidence(100, { ...now, leadH: 25 }), "medium");
  assert.equal(confidence(59, { ...now, leadH: 25 }), "low");
});

test("several zones are as sure as the least sure of them", () => {
  assert.equal(weakest([100, 70, 90, 40], [0, 1, 2]), 70);
});
