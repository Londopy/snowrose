import assert from "node:assert/strict";
import { test } from "node:test";

import { card } from "../src/summary.js";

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

test("an area's numbers are named and given, each on its own", () => {
  const made = card(ENTRY, NAMES);
  assert.deepEqual(made.stats, [
    ["New snow, last 3 days", "1.6 in (4 mm of water)"],
    ["Last storm snow level", "about 6,000 ft"],
    ["Coldest last night, 9,000 ft", "25\u00b0F"],
    ["Ridge wind", "25 mph from W"],
  ]);
  assert.equal(made.ice.text, "Ice on 12 of 160 steep zones");
  assert.equal(made.ice.share, 12 / 160);
  assert.deepEqual(made.tags, [{ level: 2, text: "Wind-drifted snow: elevated on Throop Peak" }]);
});

test("nothing to report is said too, and a night with no hours is left out", () => {
  const made = card(QUIET, NAMES);
  assert.deepEqual(made.stats, [
    ["New snow, last 3 days", "None"],
    ["Last storm snow level", "No storm in 14 days"],
    ["Ridge wind", "25 mph from W"],
  ]);
  assert.deepEqual(made.tags, [{ level: 0, text: "Concerns: none noted" }]);
});

test("each concern has its own tag, in the order given", () => {
  const concerns = [{ problem: "storm", level: 3, peak: "islip" }, { problem: "persistent", level: 1, peak: "throop" }];
  assert.deepEqual(card({ ...ENTRY, concerns }, NAMES).tags, [
    { level: 3, text: "New snow: strong signal on Mt. Islip" },
    { level: 1, text: "Buried weak layer: watch on Throop Peak" },
  ]);
});

test("a dusting is a trace, not no snow", () => {
  assert.equal(card({ ...ENTRY, new_snow_mm: 0.1 }, NAMES).stats[0][1], "A trace (0.1 mm of water)");
});

test("an area with no steep zones has an empty ice bar, not a broken one", () => {
  assert.equal(card({ ...ENTRY, ice: [0, 0] }, NAMES).ice.share, 0);
});

test("nothing on a card calls anything safe, stable or good to go", () => {
  for (const entry of [ENTRY, QUIET]) {
    const made = card(entry, NAMES);
    for (const line of [...made.stats.flat(), made.ice.text, ...made.tags.map((tag) => tag.text)]) assert.doesNotMatch(line, /safe|stable|good to go/i);
  }
});
