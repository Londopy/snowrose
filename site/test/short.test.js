import assert from "node:assert/strict";
import test from "node:test";

import { concernCard, nowCard, slopeCard, SHADE, SUN } from "../src/short.js";

const ASPECTS = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"];
const FIRST = "2026-12-08T09:00Z";
const BAND = 3;
const ALL = Array(40).fill(1);

// a day's 40 zones, with the picked band's aspects set by name and the rest ice
function dayOf(rows, hasTerrain = ALL) {
  const surface = Array(40).fill("4".repeat(24));
  for (const [name, hours] of Object.entries(rows)) surface[BAND * 8 + ASPECTS.indexOf(name)] = hours;
  return { surface, has_terrain: hasTerrain };
}

const hourOf = (states, hasTerrain = ALL) => {
  const surface = Array(40).fill(4);
  ASPECTS.forEach((name, a) => {
    surface[BAND * 8 + a] = states[name] ?? 4;
  });
  return [surface, hasTerrain, BAND, ASPECTS];
};

const texts = (card) => card.lines.map((line) => line.text);

test("right now names the commonest surface and where, then the others", () => {
  const card = nowCard(...hourOf({ E: 3, W: 2, NW: 2, N: 2 }));
  assert.equal(card.head, "Ice on 4 of 8 aspects");
  assert.deepEqual(texts(card), ["NE, SE, S and SW.", "Wind-affected on N, W and NW.", "Firm on E."]);
});

test("right now says so when every aspect is the same", () => {
  const card = nowCard(...hourOf({}));
  assert.equal(card.head, "Ice on all 8 aspects");
  assert.deepEqual(texts(card), []);
});

test("right now counts only aspects with steep ground, and names the rest", () => {
  const some = ALL.map((_, z) => (z === BAND * 8 + 4 ? 0 : 1));
  const card = nowCard(...hourOf({ S: 6, SE: 6 }, some));
  assert.equal(card.head, "Ice on 6 of 7 aspects");
  assert.deepEqual(texts(card), ["N, NE, E, SW, W and NW.", "Wet on SE.", "No steep ground on S."]);
});

// ice to 8, wet 8 to 16, ice from 16
const thaw = (from, to, state = "6") => "4".repeat(from) + state.repeat(to - from) + "4".repeat(24 - to);

test("slopes that thaw and refreeze give the earliest and latest hour of each", () => {
  const card = slopeCard(dayOf({ E: thaw(8, 16), SE: thaw(8, 17), S: thaw(9, 18), SW: thaw(9, 18) }), BAND, ASPECTS, SUN, FIRST);
  assert.equal(card.head, "Soft or wet on 4 of 4 aspects");
  assert.equal(card.names, "E, SE, S and SW.");
  assert.deepEqual(texts(card), ["Before 8 am: ice.", "8 am to 9 am: turns wet.", "4 pm to 6 pm: refreezes."]);
  assert.deepEqual(card.lines.map((line) => line.state), [4, 6, 4]);
});

test("one time is said as about that time", () => {
  const card = slopeCard(dayOf({ E: thaw(8, 16), SE: thaw(8, 16), S: thaw(8, 16), SW: thaw(8, 16) }), BAND, ASPECTS, SUN, FIRST);
  assert.deepEqual(texts(card), ["Before 8 am: ice.", "About 8 am: turns wet.", "About 4 pm: refreezes."]);
});

test("soft and wet are both named when both are reached", () => {
  const card = slopeCard(dayOf({ E: thaw(8, 16, "5"), SE: thaw(8, 16), S: thaw(8, 16), SW: thaw(8, 16) }), BAND, ASPECTS, SUN, FIRST);
  assert.equal(texts(card)[1], "About 8 am: turns soft or wet.");
});

test("an hour of thaw between two frozen stretches is not a thaw, as on the timeline", () => {
  const blip = "4".repeat(11) + "5" + "3".repeat(12);
  const card = slopeCard(dayOf({ W: blip, NW: "3".repeat(24), N: "3".repeat(24), NE: "3".repeat(24) }), BAND, ASPECTS, SHADE, FIRST);
  assert.equal(card.head, "No soft or wet hours");
});

test("slopes that never thaw say what they are all day", () => {
  const card = slopeCard(dayOf({ W: "3".repeat(24), NW: "2".repeat(24), N: "4".repeat(24), NE: "4".repeat(24) }), BAND, ASPECTS, SHADE, FIRST);
  assert.equal(card.head, "No soft or wet hours");
  assert.deepEqual(texts(card), ["Ice, firm or wind-affected all day."]);
  const one = slopeCard(dayOf({ W: "3".repeat(24), NW: "3".repeat(24), N: "3".repeat(24), NE: "3".repeat(24) }), BAND, ASPECTS, SHADE, FIRST);
  assert.deepEqual(texts(one), ["Stays firm."]);
});

test("aspects that do not thaw are named apart from those that do", () => {
  const card = slopeCard(dayOf({ W: thaw(11, 15, "5"), NW: "3".repeat(24), N: "4".repeat(24), NE: "3".repeat(24) }), BAND, ASPECTS, SHADE, FIRST);
  assert.equal(card.head, "Soft or wet on 1 of 4 aspects");
  assert.equal(card.names, "W.");
  assert.deepEqual(texts(card), ["Before 11 am: ice.", "About 11 am: turns soft.", "About 3 pm: refreezes.", "NW, N and NE: ice or firm all day."]);
});

test("a thaw that only some aspects come back from says which, and which are still thawed at midnight", () => {
  const card = slopeCard(dayOf({ E: thaw(8, 16), SE: thaw(8, 16), S: thaw(8, 24), SW: thaw(8, 24) }), BAND, ASPECTS, SUN, FIRST);
  assert.deepEqual(texts(card).slice(2), ["About 4 pm: refreezes on E and SE.", "Still wet at midnight on S and SW."]);
});

test("snow that melts out is said, not left as a thaw with no end", () => {
  const out = "4".repeat(8) + "6".repeat(6) + "0".repeat(10);
  const card = slopeCard(dayOf({ E: thaw(8, 16), SE: thaw(8, 16), S: out, SW: thaw(8, 16) }), BAND, ASPECTS, SUN, FIRST);
  assert.deepEqual(texts(card).slice(2), ["About 4 pm: refreezes on E, SE and SW.", "S: no snow from 2 pm."]);
});

test("hours not yet published are said in the timeline's words", () => {
  const cut = (hours) => hours.slice(0, 12) + "-".repeat(12);
  const card = slopeCard(dayOf({ E: cut(thaw(8, 16)), SE: cut(thaw(8, 16)), S: cut(thaw(8, 16)), SW: cut(thaw(8, 16)) }), BAND, ASPECTS, SUN, FIRST);
  assert.deepEqual(texts(card), ["Before 8 am: ice.", "About 8 am: turns wet.", "No model hours after noon."]);
  const none = slopeCard(dayOf({ E: "-".repeat(24), SE: "-".repeat(24), S: "-".repeat(24), SW: "-".repeat(24) }), BAND, ASPECTS, SUN, FIRST);
  assert.equal(none.head, "No model hours for this day.");
  assert.deepEqual(none.lines, []);
});

test("a group with no steep ground says so", () => {
  const flat = ALL.map((_, z) => (Math.floor(z / 8) === BAND && [2, 3, 4, 5].includes(z % 8) ? 0 : 1));
  const card = slopeCard(dayOf({}, flat), BAND, ASPECTS, SUN, FIRST);
  assert.equal(card.head, "No steep ground on these aspects");
  assert.deepEqual(card.lines, []);
});

test("a group counts only its aspects with steep ground", () => {
  const some = ALL.map((_, z) => (z === BAND * 8 + 4 ? 0 : 1));
  const card = slopeCard(dayOf({ E: thaw(8, 16), SE: thaw(8, 16), SW: thaw(8, 16) }, some), BAND, ASPECTS, SUN, FIRST);
  assert.equal(card.head, "Soft or wet on 3 of 3 aspects");
  assert.equal(card.names, "E, SE and SW.");
});

const quiet = (name) => ({ name, word: "none noted", where: "", sure: "Confidence: high" });

test("concerns lead with the highest raised level and list the rest as none noted", () => {
  const card = concernCard([
    quiet("New snow"), { name: "Wind-drifted snow", word: "watch", where: "on N", sure: "Confidence: low" },
    { name: "Wet snow", word: "elevated", where: "on E, SE, S", sure: "Confidence: medium" }, quiet("Buried weak layer"),
  ]);
  assert.equal(card.head, "Wet snow: elevated");
  assert.deepEqual(card.lines, ["On E, SE, S. Confidence: medium.", "Wind-drifted snow: watch on N. Confidence: low.", "New snow and buried weak layer: none noted."]);
});

test("concerns with nothing raised say none noted for all four", () => {
  const card = concernCard(["New snow", "Wind-drifted snow", "Wet snow", "Buried weak layer"].map(quiet));
  assert.equal(card.head, "Concerns: none noted");
  assert.deepEqual(card.lines, ["New snow, wind-drifted snow, wet snow and buried weak layer."]);
});

test("a concern with no confidence published is said without one", () => {
  const card = concernCard([{ name: "Wet snow", word: "watch", where: "on E", sure: undefined }, quiet("New snow")]);
  assert.deepEqual(card.lines, ["On E.", "New snow: none noted."]);
});
