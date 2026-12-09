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
