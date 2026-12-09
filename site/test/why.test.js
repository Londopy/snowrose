import assert from "node:assert/strict";
import test from "node:test";

import { why } from "../src/why.js";

const LINES = { watch: 20, elevated: 45, strong: 75 };
const BAND = 3;

function day(name, { snow = 0, rain = 0, windMax = 5, windFrom = 270, tMax = -2, cloud = 10, persistent = 0 } = {}) {
  const weather = {
    snow_mm: [0, 0, 0, snow, snow], rain_mm: [rain, rain, rain, rain, 0], t_max_c: [4, 2, 0, tMax, tMax - 2],
    wind_max_ms: windMax, wind_from_deg: windFrom, cloud_pct: cloud,
  };
  return { day: name, peaks: { baldy: { weather, persistent: Array(40).fill(persistent) } } };
}

const values = (lines) => Object.fromEntries(lines.map((l) => [l.label, l.value]));

test("storm: new snow at the band over three days, and when it began", () => {
  const past = [day("2026-12-05", { snow: 30 }), day("2026-12-06"), day("2026-12-07", { snow: 12.7 })];
  const lines = values(why("storm", "baldy", BAND, 0, past, day("2026-12-08", { snow: 12.7 }), LINES));
  assert.deepEqual(lines, { "New snow at this band, last 3 days": "10.0 in (25 mm of water)", "Snowfall began": "Mon 7 Dec" });
});

test("storm: three dry days say none and give no start", () => {
  const lines = why("storm", "baldy", BAND, 0, [day("2026-12-06"), day("2026-12-07")], day("2026-12-08"), LINES);
  assert.deepEqual(values(lines), { "New snow at this band, last 3 days": "none" });
});

test("storm: a day with no file is left out, not counted as dry snow", () => {
  const lines = values(why("storm", "baldy", BAND, 0, [day("2026-12-06", { snow: 25.4 }), null], day("2026-12-08"), LINES));
  assert.equal(lines["New snow at this band, last 3 days"], "10.0 in (25 mm of water)");
});

test("wind: the stronger of two days, where from, and which side this aspect is on", () => {
  const past = [day("2026-12-06", { windMax: 40 }), day("2026-12-07", { windMax: 17, windFrom: 225 })];
  const today = day("2026-12-08", { windMax: 9, windFrom: 90 });
  // from the south-west, so it loads slopes facing north-east: aspect 1 is NE, aspect 5 is SW
  assert.deepEqual(values(why("wind", "baldy", BAND, 1, past, today, LINES)),
    { "Strongest ridge wind, last 2 days": "38 mph", "It blew from": "SW", "This aspect": "on the lee side" });
  assert.equal(values(why("wind", "baldy", BAND, 5, past, today, LINES))["This aspect"], "not on the lee side");
  // a slope square to the wind is still within reach of it
  assert.equal(values(why("wind", "baldy", BAND, 3, past, today, LINES))["This aspect"], "on the lee side");
  assert.equal(values(why("wind", "baldy", BAND, 4, past, today, LINES))["This aspect"], "not on the lee side");
});

test("wet: the day's warmest at the band, rain and cloud", () => {
  const today = day("2026-12-08", { tMax: 5, rain: 2.54, cloud: 35 });
  assert.deepEqual(values(why("wet", "baldy", BAND, 4, [], today, LINES)),
    { "Warmest that day at this band": "41\u00b0F", "Rain that day at this band": "0.10 in", "Cloud that day": "35%" });
  assert.equal(values(why("wet", "baldy", BAND, 4, [], day("2026-12-08"), LINES))["Rain that day at this band"], "none");
});

test("persistent: since the first day of the run at watch or above", () => {
  const past = [day("2026-12-04", { persistent: 30 }), day("2026-12-05", { persistent: 10 }),
                day("2026-12-06", { persistent: 20 }), day("2026-12-07", { persistent: 50 })];
  const lines = why("persistent", "baldy", BAND, 0, past, day("2026-12-08", { persistent: 60 }), LINES);
  assert.deepEqual(values(lines), { "At watch or above": "since Sun 6 Dec" });
});

test("persistent: a run older than the loaded days says so", () => {
  const past = Array.from({ length: 14 }, (_, i) => day(`2026-11-${String(i + 10).padStart(2, "0")}`, { persistent: 25 }));
  const lines = why("persistent", "baldy", BAND, 0, past, day("2026-11-24", { persistent: 25 }), LINES);
  assert.deepEqual(values(lines), { "At watch or above": "for at least 14 days" });
});

test("persistent: a missing day ends what can be said", () => {
  const past = [day("2026-12-05", { persistent: 60 }), null, day("2026-12-07", { persistent: 50 })];
  const lines = why("persistent", "baldy", BAND, 0, past, day("2026-12-08", { persistent: 60 }), LINES);
  assert.deepEqual(values(lines), { "At watch or above": "since Mon 7 Dec" });
});
