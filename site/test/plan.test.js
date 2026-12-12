import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

import * as copy from "../src/copy.js";
import { meanings, stretches } from "../src/plan.js";

const ASPECTS = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"];
const SUN = ["E", "SE", "S", "SW"];
const FIRST = "2026-12-08T09:00Z";
const BAND = 3;
const ALL = Array(40).fill(1);
const ICE = "4".repeat(24);

// a day's 40 zones, with the picked band's aspects set by name and the rest ice
function dayOf(rows, hasTerrain = ALL) {
  const surface = Array(40).fill(ICE);
  for (const [name, hours] of Object.entries(rows)) surface[BAND * 8 + ASPECTS.indexOf(name)] = hours;
  return { surface, has_terrain: hasTerrain };
}
const thaw = (from, to, state = "6") => "4".repeat(from) + state.repeat(to - from) + "4".repeat(24 - to);
const sunny = (hours) => Object.fromEntries(SUN.map((name) => [name, hours]));
const every = (hours) => Object.fromEntries(ASPECTS.map((name) => [name, hours]));
const said = (rows, terrain) => stretches(dayOf(rows, terrain), BAND, ASPECTS, FIRST);

test("a thaw day is three stretches: before, the thaw, after", () => {
  assert.deepEqual(said(sunny(thaw(8, 16))), [
    "Before 8 am: ice on every steep slope.",
    "8 am to 4 pm: wet where the sun reaches, ice in shade.",
    "After 4 pm: freezes again.",
  ]);
});

test("the thaw runs from the first slope to soften to the last to refreeze", () => {
  const lines = said({ E: thaw(8, 16), SE: thaw(8, 17, "5"), S: thaw(9, 18), SW: thaw(9, 18) });
  assert.equal(lines[1], "8 am to 6 pm: soft or wet where the sun reaches, ice in shade.");
  assert.equal(lines[2], "After 6 pm: freezes again.");
});

test("shade that softens for part of the thaw is given its own hours", () => {
  const lines = said({ ...sunny(thaw(8, 16)), W: thaw(11, 14, "5"), NW: thaw(12, 14, "5") });
  assert.equal(lines[1], "8 am to 4 pm: soft or wet where the sun reaches, and in shade from 11 am to 2 pm.");
  assert.equal(said(every(thaw(8, 16)))[1], "8 am to 4 pm: wet on every steep slope.");
});

test("a day with no thaw is one line in the surfaces' own names", () => {
  assert.deepEqual(said(every("1".repeat(24))), ["Powder all day on every steep slope."]);
  assert.deepEqual(said({ N: "3".repeat(24) }), ["Ice or firm all day on every steep slope."]);
});

test("a day that starts thawed or ends thawed has no stretch the model never showed", () => {
  assert.deepEqual(said(sunny("6".repeat(5) + "4".repeat(19))), [
    "Until 5 am: wet where the sun reaches, ice in shade.",
    "After 5 am: freezes again.",
  ]);
  assert.deepEqual(said(sunny("4".repeat(9) + "6".repeat(15))), [
    "Before 9 am: ice on every steep slope.",
    "From 9 am: wet where the sun reaches, ice in shade.",
  ]);
  assert.deepEqual(said(sunny("6".repeat(24))), ["All day: wet where the sun reaches, ice in shade."]);
});

test("hours the model has not got are named and nothing is said about them", () => {
  const cut = (hours) => hours.slice(0, 12) + "-".repeat(12);
  assert.deepEqual(said({ ...every(cut(ICE)), ...sunny(cut(thaw(8, 16))) }), [
    "Before 8 am: ice on every steep slope.",
    "From 8 am: wet where the sun reaches, ice in shade.",
    "No model hours after noon.",
  ]);
  assert.deepEqual(said(every(cut("3".repeat(24)))), ["Firm up to noon on every steep slope.", "No model hours after noon."]);
  const late = (hours) => "-".repeat(10) + hours.slice(10);
  assert.deepEqual(said({ ...every(late(ICE)), ...sunny(late(thaw(8, 16))) }), [
    "No model hours before 10 am.",
    "Until 4 pm: wet where the sun reaches, ice in shade.",
    "After 4 pm: freezes again.",
  ]);
  assert.deepEqual(said(every("-".repeat(24))), ["No model hours for this day."]);
});

test("a side with no steep ground is left out, and a band with none says so", () => {
  const noShade = ALL.map((_, z) => (Math.floor(z / 8) === BAND && !SUN.includes(ASPECTS[z % 8]) ? 0 : 1));
  assert.equal(said(sunny(thaw(8, 16)), noShade)[1], "8 am to 4 pm: wet where the sun reaches.");
  const none = ALL.map((_, z) => (Math.floor(z / 8) === BAND ? 0 : 1));
  assert.deepEqual(said({}, none), ["No steep ground in this band."]);
});

test("snow that melts out after the thaw is named, not called a refreeze", () => {
  const out = "4".repeat(8) + "6".repeat(6) + "0".repeat(10);
  assert.equal(said(sunny(out)).at(-1), "After 2 pm: ice or no snow on every steep slope.");
});

const quiet = (key, name) => ({ key, name, word: "none noted", where: "", aspects: [] });

test("what that means covers only the surfaces on steep ground that day, the commonest first", () => {
  const flat = ALL.map((_, z) => (z === BAND * 8 ? 0 : 1));
  const day = dayOf({ N: "1".repeat(24), ...sunny(thaw(8, 16)) }, flat);
  const lines = meanings(day, BAND, ASPECTS, [quiet("storm", "New snow")]);
  assert.deepEqual(lines.map((line) => line.state), [4, 6]);
  assert.equal(lines[0].text, copy.plan.surface[4]);
});

test("a raised concern is explained with its level and where; one that is not raised is left out", () => {
  const day = dayOf({});
  const lines = meanings(day, BAND, ASPECTS, [
    quiet("storm", "New snow"), { key: "wet", name: "Wet snow", word: "watch", where: "on E, SE", aspects: ["E", "SE"] },
  ]);
  assert.deepEqual(lines.at(-1), { state: null, text: copy.plan.problem.wet, level: "Wet snow: watch on slopes facing east and southeast (E, SE)." });
  assert.equal(lines.length, 2);
});

test("with the day's levels not kept, the surfaces are explained and the gap is said", () => {
  const lines = meanings(dayOf({}), BAND, ASPECTS, null);
  assert.deepEqual(lines.at(-1), { state: null, text: "Levels for the whole day were not kept for this hour." });
});

test("hours with no file add no surface", () => {
  const lines = meanings(dayOf(every("3".repeat(6) + "-".repeat(18))), BAND, ASPECTS, []);
  assert.deepEqual(lines.map((line) => line.state), [3]);
});

test("the planning lines never tell the reader what to do about the trip", () => {
  const source = readFileSync(new URL("../src/copy.js", import.meta.url), "utf8");
  const block = source.slice(source.indexOf("export const plan"));
  assert.doesNotMatch(block.slice(0, block.indexOf("\n};")), /\b(should|must|go ahead|do not go|don't go|turn around|stay home)\b/i);
});
