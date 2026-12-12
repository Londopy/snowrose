import assert from "node:assert/strict";
import { test } from "node:test";

import { summary } from "../src/summary.js";

const NAMES = { throop: "Throop Peak", islip: "Mt. Islip" };
const ENTRY = {
  valid: "2026-12-11T02:00Z",
  new_snow_mm: 4,
  storm: { ended: "2026-12-09T11:00Z", snow_level_m: 1830 },
  low: { night_of: "2026-12-09", t_c: -4.1 },
  wind: { speed_ms: 11.2, from_deg: 250 },
  ice: [12, 160],
  concerns: [{ problem: "wind", level: 2, peak: "throop" }],
  peaks: { throop: { level: 2, ice: [3, 24] } },
};
const QUIET = { ...ENTRY, new_snow_mm: 0, storm: null, low: null, concerns: [] };

test("an area's numbers are said in fixed sentences", () => {
  assert.deepEqual(summary(ENTRY, NAMES), [
    "1.6 in (4 mm of water) of new snow in the last 3 days.",
    "The last storm's snow level was about 6,000 ft.",
    "Last night's low at 9,000 ft was 25°F.",
    "Ridge wind 25 mph from W.",
    "Ice on 12 of 160 steep zones.",
    "Wind-drifted snow: elevated on Throop Peak.",
  ]);
});

test("nothing to report is said too, and a night with no hours is left out", () => {
  assert.deepEqual(summary(QUIET, NAMES), [
    "No new snow in the last 3 days.",
    "No storm in the last 14 days.",
    "Ridge wind 25 mph from W.",
    "Ice on 12 of 160 steep zones.",
    "Concerns: none noted.",
  ]);
});

test("each concern has its own sentence, in the order given", () => {
  const concerns = [{ problem: "storm", level: 3, peak: "islip" }, { problem: "persistent", level: 1, peak: "throop" }];
  assert.deepEqual(summary({ ...ENTRY, concerns }, NAMES).slice(5), [
    "New snow: strong signal on Mt. Islip.",
    "Buried weak layer: watch on Throop Peak.",
  ]);
});

test("a dusting is a trace, not no snow", () => {
  assert.equal(summary({ ...ENTRY, new_snow_mm: 0.1 }, NAMES)[0], "A trace (0.1 mm of water) of new snow in the last 3 days.");
});

test("no sentence calls anything safe, stable or good to go", () => {
  for (const entry of [ENTRY, QUIET]) {
    for (const line of summary(entry, NAMES)) assert.doesNotMatch(line, /safe|stable|good to go/i);
  }
});
