import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

import { hours } from "../src/outlook.js";

const outlook = JSON.parse(readFileSync(new URL("../fixtures/outlook/baldy/latest.json", import.meta.url), "utf8"));
const near = (a, b) => assert.ok(Math.abs(a - b) < 0.01, `${a} is not ${b}`);

function tiny(precip, snowAtBand) {
  const peak = {
    t_c: [[0, 0, 0, 0, 0]], snow_mm: [[0, 0, 0, snowAtBand, snowAtBand]], precip_mm: [precip], snow_level_m: [2500],
    wind_ms: [5], wind_from_deg: [270], cloud_pct: [80],
  };
  return { forecast: { valid: ["2026-12-09T06:00Z"], lead_h: [2], peaks: { baldy: peak } } };
}

test("each forecast hour is in the page's units, with how far ahead it was made", () => {
  const list = hours(outlook, "baldy", 3);
  assert.equal(list.length, 43);
  const hour = list[3];
  assert.equal(hour.valid, "2026-12-09T09:00Z");
  assert.equal(hour.lead, 5);
  near(hour.tempF, 29.12);
  near(hour.windMph, 16.78);
  assert.equal(hour.from, "NE");
  assert.equal(hour.cloud, 0);
  near(hour.snowLevelFt, 7703.41);
  assert.deepEqual([hour.snowMm, hour.rainMm], [0, 0]);
});

test("precipitation at the band is split into snow and rain", () => {
  const [hour] = hours(tiny(5, 2), "baldy", 3);
  assert.deepEqual([hour.snowMm, hour.rainMm], [2, 3]);
});

test("a tenth of a millimetre left by rounding is not called rain", () => {
  const [hour] = hours(tiny(2, 1.9), "baldy", 3);
  assert.deepEqual([hour.snowMm, hour.rainMm], [1.9, 0]);
});
