import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

import { daysBefore } from "../src/time.js";
import { liveView } from "../src/view.js";

const read = (file) => JSON.parse(readFileSync(new URL(`../fixtures/${file}`, import.meta.url), "utf8"));
const outlook = read("outlook/baldy/latest.json");
const data = {
  status: read("status.json"),
  hour: read("out/baldy/latest.json"),
  outlook,
  days: daysBefore("2026-12-08", 14).map((day) => read(`days/baldy/${day}.json`)),
};
const names = (list) => list.map((d) => d.day);

test("today is the viewer's local day, found in the outlook", () => {
  const view = liveView(data, new Date("2026-12-09T05:20Z"));
  assert.equal(view.day, "2026-12-08");
  assert.equal(view.today, outlook.days[0]);
  assert.deepEqual(view.next, [{ day: "2026-12-09", summary: outlook.days[1] }, { day: "2026-12-10", summary: outlook.days[2] }]);
  assert.deepEqual(names(view.past), daysBefore("2026-12-08", 14));
  assert.ok(view.past.every((d) => d.summary.day === d.day));
});

test("a run from yesterday still shows today, from its forecast", () => {
  const view = liveView(data, new Date("2026-12-09T20:00Z"));
  assert.equal(view.day, "2026-12-09");
  assert.equal(view.today, outlook.days[1]);
  assert.deepEqual(view.next, [{ day: "2026-12-10", summary: outlook.days[2] }, { day: "2026-12-11", summary: null }]);
  assert.equal(view.past.at(-1).summary, outlook.days[0]);
  assert.equal(view.past.at(-2).summary, data.days.at(-1));
  assert.equal(view.past[0].day, "2026-11-25");
});

test("a run too old to reach today has no today and no next days", () => {
  const view = liveView(data, new Date("2026-12-12T20:00Z"));
  assert.equal(view.today, null);
  assert.deepEqual(view.next.map((d) => d.summary), [null, null]);
  assert.deepEqual(view.past.slice(-4).map((d) => d.summary && d.summary.day), ["2026-12-08", "2026-12-09", "2026-12-10", null]);
});

test("a day whose file is missing is a gap, not a guess", () => {
  const days = data.days.with(6, null);
  const view = liveView({ ...data, days }, new Date("2026-12-09T05:20Z"));
  assert.deepEqual(view.past[6], { day: "2026-11-30", summary: null });
  assert.equal(view.past[7].summary.day, "2026-12-01");
});
