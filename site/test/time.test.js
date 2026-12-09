import assert from "node:assert/strict";
import test from "node:test";

import { ageHours, clock, dateLabel, dayAt, dayLabel, dayOf, daysAfter, daysBefore, hourOf, instantOf, isStale, slot, slotStart } from "../src/time.js";

test("clock labels are Pacific time, daylight time included", () => {
  assert.equal(clock("2026-12-08T18:00Z"), "10 am");
  assert.equal(clock("2027-03-20T18:00Z"), "11 am");
  assert.equal(clock("2026-12-08T08:00Z"), "midnight");
  assert.equal(clock("2026-12-08T20:00Z"), "noon");
  assert.equal(clock("2026-12-09T01:30Z"), "5:30 pm");
});

test("the local day is cut at UTC-8 whatever the device", () => {
  assert.equal(dayOf("2026-12-09T07:59Z"), "2026-12-08");
  assert.equal(dayOf("2027-03-20T07:59Z"), "2027-03-19");
  assert.equal(dayOf("2026-12-09T08:00Z"), "2026-12-09");
  assert.equal(dayOf(new Date("2027-01-01T03:00Z")), "2026-12-31");
});

test("stale is more than six hours", () => {
  assert.equal(isStale("2026-12-09T02:00Z", new Date("2026-12-09T08:00Z")), false);
  assert.equal(isStale("2026-12-09T02:00Z", new Date("2026-12-09T08:01Z")), true);
  assert.equal(ageHours("2026-12-09T02:00Z", new Date("2026-12-09T03:30Z")), 1.5);
});

test("a slot is the hour of the local day an instant falls in", () => {
  const first = "2026-12-08T09:00Z";
  assert.equal(slot("2026-12-08T08:00Z", first), 0);
  assert.equal(slot("2026-12-08T18:20Z", first), 10);
  assert.equal(slot("2026-12-09T07:59Z", first), 23);
  assert.equal(slot("2026-12-09T08:00Z", first), null);
  assert.equal(slot("2026-12-08T07:59Z", first), null);
  assert.equal(slotStart(10, first).toISOString(), "2026-12-08T18:00:00.000Z");
});

test("days are named without the device's time zone", () => {
  assert.equal(dayLabel("2026-12-08"), "Tue 8 Dec");
  assert.equal(dateLabel("2026-12-05T15:00Z"), "5 December");
  assert.equal(dateLabel("2026-12-06T07:00Z"), "5 December");
});

test("the days before a day, oldest first", () => {
  assert.deepEqual(daysBefore("2026-12-02", 3), ["2026-11-29", "2026-11-30", "2026-12-01"]);
  assert.deepEqual(daysBefore("2027-01-01", 1), ["2026-12-31"]);
});

test("an instant is dated in Pacific time, daylight time included", () => {
  assert.equal(dayAt("2026-12-09T07:30Z"), "Tue 8 Dec");
  assert.equal(dayAt("2027-03-20T07:30Z"), "Sat 20 Mar");
});

test("the days after a day cross a month end", () => {
  assert.deepEqual(daysAfter("2026-12-30", 3), ["2026-12-31", "2027-01-01", "2027-01-02"]);
});

test("a Pacific date and hour name one instant, in standard and in daylight time", () => {
  assert.equal(instantOf("2026-12-05", 7), "2026-12-05T15:00Z");
  assert.equal(instantOf("2026-12-08", 21), "2026-12-09T05:00Z");
  assert.equal(instantOf("2027-03-20", 7), "2027-03-20T14:00Z");
});

test("an instant gives back its Pacific date and hour", () => {
  assert.deepEqual(hourOf("2026-12-09T05:00Z"), { day: "2026-12-08", hour: 21 });
  assert.deepEqual(hourOf("2027-03-20T07:00Z"), { day: "2027-03-20", hour: 0 });
});
