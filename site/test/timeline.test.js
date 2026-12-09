import assert from "node:assert/strict";
import test from "node:test";

import { segments, sentence } from "../src/timeline.js";

const FIRST = "2026-12-08T09:00Z";
// slots from local midnight: ice to 10, soft 10 to 13, wet 13 to 17, ice from 17
const THAW = "4".repeat(10) + "555" + "6666" + "4".repeat(7);

test("a day that thaws and refreezes reads as its three times", () => {
  assert.equal(sentence(THAW, FIRST, true), "Ice until about 10 am. Soft from 10 am. Wet from 1 pm. Refreezes about 5 pm.");
});

test("a slope that never softens stays frozen", () => {
  assert.equal(sentence("4".repeat(24), FIRST, true), "Stays frozen.");
});

test("dry snow that never thaws stays dry", () => {
  assert.equal(sentence("1".repeat(24), FIRST, true), "Stays dry.");
});

test("no snow is said, not dressed up as dry", () => {
  assert.equal(sentence("0".repeat(24), FIRST, true), "No snow in the model.");
});

test("no steep ground is said before anything else", () => {
  assert.equal(sentence("4".repeat(24), FIRST, false), "No steep ground in this zone.");
  assert.equal(sentence("-".repeat(24), FIRST, false), "No steep ground in this zone.");
});

test("a day with no hours says so", () => {
  assert.equal(sentence("-".repeat(24), FIRST, true), "No model hours for this day.");
});

test("segments are runs of one state", () => {
  assert.deepEqual(segments(THAW), [
    { from: 0, to: 10, state: 4 }, { from: 10, to: 13, state: 5 }, { from: 13, to: 17, state: 6 }, { from: 17, to: 24, state: 4 },
  ]);
});

test("hours the model has not reached are their own segment", () => {
  assert.deepEqual(segments("44" + "-".repeat(22)), [{ from: 0, to: 2, state: 4 }, { from: 2, to: 24, state: "unknown" }]);
});

test("a day the outlook stops short of says where it stops", () => {
  const s = "4".repeat(7) + "5" + "6".repeat(8) + "-".repeat(8);
  assert.equal(sentence(s, FIRST, true), "Ice until about 7 am. Wet from 8 am. No model hours after 4 pm.");
  assert.equal(sentence("4".repeat(16) + "-".repeat(8), FIRST, true), "Stays frozen. No model hours after 4 pm.");
});

test("a day that starts late says when the hours begin", () => {
  assert.equal(sentence("-".repeat(16) + "0066" + "6666", FIRST, true),
    "No model hours before 4 pm. No snow until about 6 pm. Wet from 6 pm.");
});

test("firm snow after a thaw is a refreeze too, and wind-worked snow is named", () => {
  assert.equal(sentence("2".repeat(12) + "5".repeat(4) + "3".repeat(8), FIRST, true),
    "Wind-affected until about noon. Soft from noon. Refreezes about 4 pm.");
  assert.equal(sentence("3".repeat(24), FIRST, true), "Stays firm.");
  assert.equal(sentence("6".repeat(24), FIRST, true), "Wet all day.");
});

test("snow that melts out is said plainly", () => {
  assert.equal(sentence("6".repeat(14) + "0".repeat(10), FIRST, true), "Wet until about 2 pm. No snow from 2 pm.");
});

test("an hour-long blip between longer states is left out of the sentence", () => {
  assert.equal(sentence("4".repeat(7) + "5" + "6".repeat(7) + "5" + "4".repeat(8), FIRST, true),
    "Ice until about 7 am. Wet from 8 am. Refreezes about 4 pm.");
  assert.equal(sentence("332223233333333344444444", FIRST, true),
    "Firm until about 2 am. Wind-affected from 2 am. Firm from 7 am. Ice from 4 pm.");
});

test("a refreeze is timed from the first frozen hour, even one left out", () => {
  assert.equal(sentence("4".repeat(8) + "6".repeat(7) + "3" + "4".repeat(8), FIRST, true),
    "Ice until about 8 am. Wet from 8 am. Refreezes about 3 pm.");
});

test("the first and last hours of a day are never left out", () => {
  assert.equal(sentence("2" + "4".repeat(22) + "5", FIRST, true), "Wind-affected until about 1 am. Ice from 1 am. Soft from 11 pm.");
});

test("an hour of thaw in a frozen day is not hidden", () => {
  assert.equal(sentence("4".repeat(13) + "5" + "4".repeat(10), FIRST, true),
    "Ice until about 1 pm. Soft from 1 pm. Refreezes about 2 pm.");
});
