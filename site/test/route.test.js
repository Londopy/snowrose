import assert from "node:assert/strict";
import { test } from "node:test";

import { areaOf, parse } from "../src/route.js";

test("the bare address is the overview", () => {
  assert.deepEqual(parse(""), { view: "home" });
});

test("a peak brings its area with it", () => {
  assert.deepEqual(parse("?peak=throop"), { view: "peak", area: "crest", peak: "throop", at: null });
  assert.deepEqual(parse("?peak=baldy&band=3"), { view: "peak", area: "baldy", peak: "baldy", at: null });
});

test("a peak nobody has is the overview", () => {
  assert.deepEqual(parse("?peak=nosuch"), { view: "home" });
  assert.deepEqual(parse("?peak=constructor"), { view: "home" });
});

test("an old archive link with no peak is still Mt. Baldy", () => {
  assert.deepEqual(parse("?at=2026-12-09T05:00Z"), { view: "peak", area: "baldy", peak: "baldy", at: "2026-12-09T05:00Z" });
});

test("an hour that is not one is dropped and the peak shows live", () => {
  assert.deepEqual(parse("?peak=throop&at=bad"), { view: "peak", area: "crest", peak: "throop", at: null });
  assert.deepEqual(parse("?peak=throop&at=2026-13-40T05:00Z").at, null);
  assert.deepEqual(parse("?at=bad"), { view: "home" });
});

test("every peak has an area and nothing else does", () => {
  assert.equal(areaOf("san_gorgonio"), "gorgonio");
  assert.equal(areaOf("sugarloaf"), "bigbear");
  assert.equal(areaOf("nosuch"), null);
});
