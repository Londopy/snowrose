import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

import { chart, column, turned } from "../src/past.js";

const storm = JSON.parse(readFileSync(new URL("../fixtures/days/baldy/2026-12-01.json", import.meta.url), "utf8"));
const dry = JSON.parse(readFileSync(new URL("../fixtures/days/baldy/2026-12-06.json", import.meta.url), "utf8"));

test("a storm day reads in inches, feet, degrees Fahrenheit and mph", () => {
  const col = column(storm, "baldy", 3);
  assert.equal(col.snow, "51.4 in (131 mm of water)");
  assert.equal(col.rain, "0.07 in");
  assert.equal(col.snowLevel, "5,900 to 9,200 ft");
  assert.equal(col.coldest, "22°F");
  assert.equal(col.warmest, "32°F");
  assert.equal(col.wind, "34 mph");
  assert.equal(col.top, "50 mph from S");
});

test("a dry day says none, not zero inches", () => {
  const col = column(dry, "baldy", 3);
  assert.deepEqual([col.snow, col.rain, col.snowLevel], ["none", "none", "dry"]);
});

test("froze and thawed counts steep aspects that were both frozen and soft in the day", () => {
  const surface = Array(40).fill("1".repeat(24));
  surface[24] = "4".repeat(10) + "5".repeat(6) + "4".repeat(8);
  surface[25] = "3".repeat(12) + "6".repeat(12);
  surface[26] = "4".repeat(24);
  surface[27] = "5".repeat(24);
  surface[28] = "4".repeat(10) + "6".repeat(14);
  const hasTerrain = Array(40).fill(true);
  hasTerrain[28] = false;
  hasTerrain[31] = false;
  assert.deepEqual(turned({ surface, has_terrain: hasTerrain }, 3), [2, 6]);
});

const three = [{ day: "2026-12-01", summary: storm }, { day: "2026-12-02", summary: null }, { day: "2026-12-06", summary: dry }];

test("the chart gives each day short words, with a gap for a day with no file", () => {
  const made = chart(three, "baldy", 3);
  assert.deepEqual(made.days.map((d) => d.day), ["2026-12-01", "2026-12-02", "2026-12-06"]);
  assert.equal(made.days[1].cells, null);
  const { cells } = made.days[0];
  assert.equal(cells.snow, "51.4 in");
  assert.equal(cells.range, "32\u00b0 / 22\u00b0");
  assert.equal(cells.wind, "50 S");
  assert.equal(made.days[2].cells.snow, "none");
});

test("the tallest snow bar is the day with the most snow, and a dry day has no bar", () => {
  const made = chart(three, "baldy", 3);
  assert.equal(made.days[0].cells.snowShare, 1);
  assert.equal(made.days[2].cells.snowShare, 0);
});

test("the air bars and the freezing line share one scale", () => {
  const made = chart(three, "baldy", 3);
  const air = made.days[0].cells.air;
  // the storm day peaked a third of a degree over freezing, so its bar starts just above the line and hangs below it
  assert.ok(air.top < made.freezing && made.freezing - air.top < 3, `${air.top} against ${made.freezing}`);
  assert.ok(air.top + air.height > made.freezing);
  assert.ok(air.height > 0 && air.top + air.height <= 100);
  for (const { cells } of made.days) if (cells) assert.ok(cells.air.top >= 0 && cells.air.top + cells.air.height <= 100);
  assert.ok(made.freezing > 0 && made.freezing < 100);
});

test("with no snow in any day no bar is drawn and nothing divides by zero", () => {
  const made = chart([{ day: "2026-12-06", summary: dry }], "baldy", 3);
  assert.equal(made.days[0].cells.snowShare, 0);
});
