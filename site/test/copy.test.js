import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

import * as copy from "../src/copy.js";

const source = readFileSync(new URL("../src/copy.js", import.meta.url), "utf8");

test("no danger-scale word is used anywhere in the page's text", () => {
  assert.doesNotMatch(source, /\b(Low|Moderate|Considerable|High|Extreme)\b/);
});

test("nothing is called safe or stable", () => {
  assert.doesNotMatch(source, /\b(safe|stable)\b/i);
});

test("the fixed lines are there, word for word", () => {
  assert.equal(copy.NOTICE, "Experimental model run. Not validated against field observations. Not an avalanche forecast.");
  assert.equal(copy.CANNOT_SEE, "The model cannot see cornices, gully cross-loading, rockfall or when cloud arrives.");
  assert.equal(copy.CENTER_URL, "https://socalsnow.org");
  assert.deepEqual(copy.LEVELS, ["none noted", "watch", "elevated", "strong signal"]);
});

test("the text is plain ASCII", () => {
  assert.doesNotMatch(source, /[^\x00-\x7f]/);
});

test("a small amount is not written as zero", () => {
  assert.equal(copy.fmt.snow(0.08, 0.2), "0.1 in (0.2 mm of water)");
  assert.equal(copy.fmt.snow(0.016, 0.04), "a trace (0.04 mm of water)");
  assert.equal(copy.fmt.snow(51.4, 130.5), "51.4 in (131 mm of water)");
  assert.equal(copy.fmt.rain(0.002), "a trace");
  assert.equal(copy.fmt.rain(0.07), "0.07 in");
});

test("the page without JavaScript still carries the notice, the link and what the model cannot see", () => {
  const html = readFileSync(new URL("../index.html", import.meta.url), "utf8");
  assert.ok(html.includes(copy.NOTICE));
  assert.ok(html.includes(copy.CANNOT_SEE));
  assert.ok(html.includes(`href="${copy.CENTER_URL}"`));
});

test("the record states the ice result and the error up high", () => {
  assert.match(copy.record.hindcast, /14 of 17 falls on ice/);
  assert.match(copy.record.snowcover, /above 9,500 ft/);
});

test("the page goes by Snowrose and never by a name like the avalanche center's", () => {
  const html = readFileSync(new URL("../index.html", import.meta.url), "utf8");
  assert.equal(copy.page.brand, "Snowrose");
  assert.match(html, /<title>Snowrose: /);
  for (const text of [source, html]) {
    assert.doesNotMatch(text.replaceAll(copy.CENTER_LINK, ""), /so ?cal ?snow\b(?!\.org)/i);
  }
});

test("slope pictures that could not be loaded are named, one or several", () => {
  assert.equal(copy.map.noPicture(["Mt. Harwood"]), "The slope picture for Mt. Harwood could not be loaded.");
  assert.equal(copy.map.noPicture(["Mt. Harwood", "Dawson Peak"]), "The slope pictures for Mt. Harwood and Dawson Peak could not be loaded.");
  assert.equal(copy.map.noPicture(["A", "B", "C"]), "The slope pictures for A, B and C could not be loaded.");
});

test("directions are said in words first, with the letters after", () => {
  assert.equal(copy.facing(["NE", "SE", "S", "SW"]), "northeast, southeast, south and southwest (NE, SE, S, SW)");
  assert.equal(copy.facing(["N"]), "north (N)");
  assert.equal(copy.facing(["E", "SE", "S", "SW", "W", "NW"]), "every direction but north and northeast (all but N, NE)");
  assert.equal(copy.facing(["N", "NE", "E", "SE", "S", "SW", "W", "NW"]), "every direction");
});

test("a band is placed on the mountain in words that are not a danger rating", () => {
  assert.deepEqual([0, 1, 2].map((place) => copy.bandWord(place, 3)), ["Lower slopes", "Middle slopes", "Upper slopes"]);
  assert.deepEqual([0, 1].map((place) => copy.bandWord(place, 2)), ["Lower slopes", "Upper slopes"]);
  assert.equal(copy.bandWord(0, 1), null);
});

test("five directions are still named, since all but three would overstate them", () => {
  assert.equal(copy.facing(["E", "SE", "S", "SW", "W"]), "east, southeast, south, southwest and west (E, SE, S, SW, W)");
});
