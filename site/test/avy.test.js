import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

import * as copy from "../avy/copy.js";
import { after, board, dayNow, dayTop, facts, iceOf } from "../avy/view.js";

const read = (path) => readFileSync(new URL(path, import.meta.url), "utf8");
const source = read("../avy/copy.js");
const baldy = JSON.parse(read("../avy/fixtures/level/baldy/latest.json"));
const crest = JSON.parse(read("../avy/fixtures/level/crest/latest.json"));
const AREAS = [{ area: "baldy", name: "Baldy area" }, { area: "crest", name: "Angeles Crest" }];
const NOW = new Date("2023-02-24T20:20:00Z");
const show = (docs, options = {}) => board(AREAS, docs, { now: NOW, ...options });
const quiet = (doc, change) => {
  const copied = structuredClone(doc);
  for (const d of copied.days) for (const b of Object.values(d.bands)) change(b, d);
  return copied;
};

test("a day starts at seven in the morning, local standard time", () => {
  assert.equal(dayNow(new Date("2023-02-24T15:00Z"), 7), "2023-02-24");
  assert.equal(dayNow(new Date("2023-02-24T14:59Z"), 7), "2023-02-23");
  assert.equal(after("2023-02-28", 1), "2023-03-01");
});

test("the board has a row for each area and an empty place for ground it does not reach", () => {
  const b = show({ baldy, crest });
  assert.equal(b.day, "2023-02-24");
  assert.deepEqual(b.rows.map((r) => r.cells.map((c) => c && [c.band, c.storm.level])), [[["below", 3], ["near", 3], ["above", 3]], [["below", 3], null, null]]);
  assert.equal(b.top, 3);
  assert.deepEqual(b.topAreas, ["Baldy area", "Angeles Crest"]);
  assert.equal(b.rows[0].week.length, 7);
  assert.equal(b.rows[0].week.at(-1).day, "2023-02-23");
});

test("tomorrow is the day after, and says so when the forecast stops short of it", () => {
  assert.equal(show({ baldy, crest }, { tomorrow: true }).day, "2023-02-25");
  const short = { ...baldy, days: baldy.days.slice(0, -1) };
  const b = show({ baldy: short, crest: null }, { tomorrow: true });
  assert.equal(b.notYet, true);
  assert.equal(b.rows[0].cells[0].storm.why, "none");
  assert.equal(show({ baldy: short, crest: null }).notYet, false);
});

test("levels go when the weather behind them is old, even if the file still has them", () => {
  const at = (iso) => show({ baldy, crest }, { now: new Date(iso) });
  assert.equal(at("2023-02-25T02:00Z").old, false);
  const b = at("2023-02-25T02:01Z");
  assert.equal(b.old, true);
  assert.ok(b.rows.every((r) => r.cells.every((c) => !c || (c.storm.level === 0 && c.storm.why === "old" && c.problems.length === 0))));
});

test("an area that could not be read does not take the others with it", () => {
  const b = show({ baldy: null, crest });
  assert.equal(b.rows[0].missing, true);
  assert.equal(b.rows[1].cells[0].storm.level, 3);
  assert.equal(show({ baldy: null, crest: null }).newest, undefined);
});

test("the headline names only the areas at the top, and nothing when none has a level", () => {
  const calm = quiet(crest, (b) => (b.storm.level = 2));
  assert.deepEqual(show({ baldy, crest: calm }).topAreas, ["Baldy area"]);
  assert.equal(copy.board.top(3, ["Baldy area"], false, false), "The storm rule is at 3 today in Baldy area.");
  assert.equal(copy.board.top(3, ["A", "B"], true, true), "The storm rule is at 3 tomorrow in every area.");
  assert.equal(copy.board.top(2, ["A"], false, false), "The storm rule is quiet everywhere today.");
  assert.equal(copy.board.top(0, [], false, false), "No area has a level today.");
  assert.equal(dayTop(calm.days[0]), 2);
});

test("a 1 from either method brings the fixed warning", () => {
  assert.equal(show({ baldy, crest }).anyLow, false);
  assert.equal(show({ baldy: quiet(baldy, (b) => (b.model.level = 1)), crest }).anyLow, true);
});

test("the ice count comes from Snowrose only while it is fresh", () => {
  const overview = { areas: { baldy: { valid: "2023-02-24T20:00Z", ice: [12, 187] } } };
  assert.deepEqual(iceOf(overview, "baldy", NOW), { count: 12, of: 187 });
  assert.equal(iceOf(overview, "baldy", new Date("2023-02-25T03:00Z")), null);
  assert.equal(iceOf(overview, "crest", NOW), null);
  assert.equal(iceOf(null, "baldy", NOW), null);
});

test("nothing is called safe or stable but in the fixed warning, which says the opposite", () => {
  assert.match(copy.LOW_WARNING, /Low does not mean safe\./);
  assert.doesNotMatch(source.replace("Low does not mean safe.", ""), /\b(safe|stable|good to go)\b/i);
});

test("the fixed label, notice and link are there word for word", () => {
  assert.equal(copy.LABEL, "MODEL INDEX - simulated, not a forecast");
  const html = read("../avy/index.html");
  for (const fixed of [copy.NOTICE, copy.CANNOT_SEE, `href="${copy.CENTER_URL}"`]) assert.ok(html.includes(fixed));
  assert.match(copy.credits.norway, /Varsler fra Snøskredvarslingen i Norge og www\.varsom\.no/);
});

test("what the page says of itself agrees with the report", () => {
  const { all, rules, skill } = JSON.parse(read("../../docs/avy-socal.json"));
  assert.deepEqual(Object.values(rules.storm_levels), [[2, 3], [2, 3], [2, 3]]);
  assert.equal(all.model.levels["4"] + all.model.levels["5"], 0);
  assert.equal(all.storm.levels["1"], 0);
  assert.ok(skill.model.hits < skill.storm.hits);
  assert.match(copy.board.topMeans(rules), /less than 12 inches of new snow in 2 days/);
});

test("the summary says each number once, from the area that has it", () => {
  const f = facts(show({ baldy, crest }));
  // 224 mm of water on the Crest that day against 196 on Baldy
  assert.deepEqual(f.snow, { name: "Angeles Crest", mm: 223.8 });
  const lines = copy.summary.lines(f);
  assert.match(lines[0], /^Most new snow in three days: 88\.1 in \(224 mm of water\), in Angeles Crest\.$/);
  assert.match(lines.join(" "), /The model gives the same levels as the storm rule\./);
  assert.doesNotMatch(lines.join(" "), /Rain|bare|undefined|NaN/);
});

test("the summary names rain, warmth, bare ground and where the methods differ", () => {
  const warm = quiet(crest, (b) => {
    Object.assign(b.behind, { rain_mm: 4, t_min_c: 1, snow_3d_mm: 0 });
    b.model.level = 2;
  });
  const bare = quiet(baldy, (b) => {
    b.behind.snow_3d_mm = 0;
    b.storm = b.model = { level: 0, low: 2, high: 2, why: "bare" };
  });
  assert.deepEqual(copy.summary.lines(facts(show({ baldy: bare, crest: warm }))).filter((l) => !l.startsWith("Strongest")), [
    "Almost no new snow in three days anywhere.",
    "Rain at some heights in Angeles Crest.",
    "Above freezing all day, night included, at some heights in Angeles Crest.",
    "The model gives a different level from the storm rule in Angeles Crest.",
    "3 of the 4 area heights count as bare ground.",
  ]);
});

test("there is no summary of old weather or of nothing", () => {
  assert.equal(facts(show({ baldy, crest }, { now: new Date("2023-02-26T02:01Z") })), null);
  assert.equal(facts(show({ baldy: null, crest: null })), null);
});
