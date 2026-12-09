import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

import { column, turned } from "../src/past.js";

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
