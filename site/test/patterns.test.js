import assert from "node:assert/strict";
import { test } from "node:test";

import { FILLS, faced } from "../src/patterns.js";

test("with patterns off a face is its ground colour alone", () => {
  for (const id of ["p-s2", "p-s5", "p-l1", "p-l2"]) {
    assert.deepEqual(faced(id, FILLS[id], false), { kind: "flat", back: FILLS[id].back });
  }
});

test("with patterns on a face keeps its marks", () => {
  assert.equal(faced("p-l2", FILLS["p-l2"], true), FILLS["p-l2"]);
});

test("forecast hours and ground that is not steep stay marked either way, since colour alone cannot tell them", () => {
  assert.equal(faced("p-fc", FILLS["p-fc"], false), FILLS["p-fc"]);
  assert.equal(faced("p-flat", FILLS["p-flat"], false), FILLS["p-flat"]);
});

test("with patterns off no two faces of one key share a colour", () => {
  for (const key of [/^p-s|^p-flat/, /^p-l|^p-flat/]) {
    const backs = Object.entries(FILLS).filter(([id]) => key.test(id)).map(([id, fill]) => faced(id, fill, false).back);
    assert.equal(new Set(backs).size, backs.length, backs.join(" "));
  }
});
