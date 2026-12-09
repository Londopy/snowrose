import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

import { daysBefore } from "../src/time.js";
import { archiveView, liveView } from "../src/view.js";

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

const daysTo = (day) => daysBefore(day, 14).map((d) => (d < "2026-11-24" ? null : read(`days/baldy/${d}.json`)));

test("an archive hour with no kept outlook shows its day up to that hour and nothing beyond", () => {
  const files = {
    hour: read("out/baldy/2026-12-05/15.json"), outlook: null, latest: outlook,
    today: read("days/baldy/2026-12-05.json"), days: daysTo("2026-12-05"),
  };
  const view = archiveView(files, "2026-12-05T15:00Z");
  assert.equal(view.now.toISOString(), "2026-12-05T15:00:00.000Z");
  assert.equal(view.day, "2026-12-05");
  assert.equal(view.issued, "2026-12-05T15:00Z");
  assert.equal(view.today.peaks.baldy.surface[26], "3333333" + "-".repeat(17));
  assert.equal(view.dayWhole, false);
  assert.equal(view.outlook, null);
  assert.deepEqual(view.next.map((d) => d.summary), [null, null]);
  assert.deepEqual(view.past.map((d) => d.day), daysBefore("2026-12-05", 14));
  assert.equal(view.past.at(-1).summary.day, "2026-12-04");
  assert.equal(view.past[0].summary, null);
  assert.equal(view.status, null);
  assert.equal(view.head.peaks.baldy.name, "Mt. Baldy (San Antonio)");
});

test("an archive hour with a kept outlook shows that outlook's day and the days after it", () => {
  const kept = read("outlook/baldy/2026-12-09/05.json");
  const files = { hour: read("out/baldy/2026-12-09/05.json"), outlook: kept, latest: outlook, today: null, days: daysTo("2026-12-08") };
  const view = archiveView(files, "2026-12-09T05:00Z");
  assert.equal(view.day, "2026-12-08");
  assert.deepEqual(view.today.peaks.baldy.surface, kept.days[0].peaks.baldy.surface);
  assert.equal(view.dayWhole, true);
  assert.equal(view.outlook.issued, "2026-12-09T05:00Z");
  assert.deepEqual(view.next.map((d) => d.summary?.day), ["2026-12-09", "2026-12-10"]);
});

test("hours the model had run are from the day file, later ones from the outlook kept before", () => {
  const peak = (surface) => ({ baldy: { surface: Array(40).fill(surface), has_terrain: Array(40).fill(true) } });
  const file = { day: "2026-12-05", first_valid: "2026-12-05T09:00Z", peaks: peak("3".repeat(24)) };
  const outlook = {
    issued: "2026-12-05T12:00Z",
    days: [{ day: "2026-12-05", first_valid: "2026-12-05T09:00Z", peaks: peak("4".repeat(4) + "5".repeat(20)) }],
  };
  const view = archiveView({ hour: { valid: "2026-12-05T15:00Z" }, outlook, latest: { peaks: {} }, today: file, days: Array(14).fill(null) },
    "2026-12-05T15:00Z");
  assert.equal(view.today.peaks.baldy.surface[0], "3".repeat(7) + "5".repeat(17));
  assert.equal(view.dayWhole, true);
});
