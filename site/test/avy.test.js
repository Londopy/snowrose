import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

import * as copy from "../avy/copy.js";
import { after, board, dayTop, facts, iceOf, span, whole } from "../avy/view.js";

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

test("today is the calendar day, so before seven it is the day about to start and not the one running out", () => {
  const at = (iso, options) => show({ baldy, crest }, { now: new Date(iso), ...options });
  // 5 am and noon on the 24th, then 11:59 pm and midnight
  assert.deepEqual(["2023-02-24T13:00Z", "2023-02-24T20:00Z", "2023-02-25T07:59Z", "2023-02-25T08:00Z"].map((t) => at(t).day), ["2023-02-24", "2023-02-24", "2023-02-24", "2023-02-25"]);
  assert.equal(at("2023-02-24T13:00Z", { tomorrow: true }).day, "2023-02-25");
  // the day that is running out is the newest of the past ones
  assert.equal(at("2023-02-24T13:00Z").rows[0].week.at(-1).day, "2023-02-23");
  // in daylight time midnight comes an hour earlier in UTC
  assert.deepEqual(["2023-04-02T06:59Z", "2023-04-02T07:00Z"].map((t) => at(t).day), ["2023-04-01", "2023-04-02"]);
});

test("a day runs from seven standard time, which the clock calls eight once it has changed", () => {
  assert.deepEqual(span("2023-02-24", 7).map((d) => d.toISOString()), ["2023-02-24T15:00:00.000Z", "2023-02-25T15:00:00.000Z"]);
  assert.equal(copy.page.runs(span("2023-02-24", 7)), "Fri 24 Feb 7 am to Sat 25 Feb 7 am");
  assert.equal(copy.page.runs(span("2023-04-02", 7)), "Sun 2 Apr 8 am to Mon 3 Apr 8 am");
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
  assert.equal(copy.board.top(2, ["A"], false, false), "No big storm by the rule today.");
  assert.equal(copy.board.top(2, ["A"], false, false, ["B", "C"]), "No big storm by the rule today, and nothing is known for B and C.");
  assert.equal(copy.board.top(3, ["A"], false, false, ["B"]), "The storm rule is at 3 today in A, and nothing is known for B.");
  assert.doesNotMatch(source, /quiet everywhere|all clear/i);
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
  assert.match(copy.board.topMeans(rules), /less than 12 inches of new snow in 2 days, 3 means that much or more in at least 5 of the 20 runs/);
});

test("the summary says each number once, from the area that has it", () => {
  const f = facts(show({ baldy, crest }));
  // 224 mm of water on the Crest that day against 196 on Baldy
  assert.deepEqual(f.snow, { name: "Angeles Crest", mm: 223.8 });
  const lines = copy.summary.lines(f);
  assert.match(lines[0], /^Most new snow in three days: 88\.1 in \(224 mm of water\), in Angeles Crest\.$/);
  assert.match(lines.join(" "), /The model gives the same levels as the storm rule\./);
  assert.doesNotMatch(lines.join(" "), /Rain|too little|undefined|NaN/);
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
    "3 of the 4 area heights have too little snow on the ground for a level. That is not the same as no snow.",
  ]);
});

test("there is no summary of old weather or of nothing", () => {
  assert.equal(facts(show({ baldy, crest }, { now: new Date("2023-02-26T02:01Z") })), null);
  assert.equal(facts(show({ baldy: null, crest: null })), null);
});

// ---- appended to test/avy.test.js. Names that begin "finding:" fail on 295c697f on purpose.
const aged = (doc, hours) => ({ ...doc, newest: new Date(Date.parse(doc.newest) - hours * 3600e3).toISOString().slice(0, 16) + "Z" });
const levels = (b, name) => b.rows.find((r) => r.name === name).cells.filter(Boolean).map((c) => [c.storm.level, c.storm.why]);

test("one old area loses its levels, keeps the others' and dates the page", () => {
  const b = show({ baldy: aged(baldy, 9), crest });
  assert.equal(b.old, false);
  assert.equal(b.newest, aged(baldy, 9).newest);
  assert.deepEqual(levels(b, "Baldy area"), [[0, "old"], [0, "old"], [0, "old"]]);
  assert.deepEqual(levels(b, "Angeles Crest"), [[3, null]]);
});

test("not there yet is said of tomorrow, and only when no area has it", () => {
  const short = { ...baldy, days: baldy.days.slice(0, -1) };
  assert.equal(show({ baldy: short, crest }, { tomorrow: true }).notYet, false);
  assert.equal(show({ baldy: { ...baldy, days: [] }, crest: { ...crest, days: [] } }).notYet, false);
});

test("the headline is the storm rule's, whatever the model says", () => {
  const split = quiet(baldy, (b) => { b.storm.level = 2; b.model.level = 4; });
  assert.equal(show({ baldy: split, crest: null }).top, 2);
  assert.equal(show({ baldy: quiet(baldy, (b) => (b.storm.level = 1)), crest: null }).anyLow, true);
});

test("a past day is shown at its highest band, and forecast hours are the day's own", () => {
  const mixed = quiet(baldy, () => {});
  Object.assign(mixed.days[0].bands.below.storm, { level: 0, why: "bare" });
  mixed.days[0].bands.above.storm.level = 3;
  assert.equal(dayTop(mixed.days[0]), 3);
  assert.equal(show({ baldy, crest }).rows[0].forecastH, 19);
  assert.equal(show({ baldy, crest }, { tomorrow: true }).rows[0].forecastH, 24);
});

test("warm bare ground is not in the warm list", () => {
  const warm = quiet(crest, (b) => { b.behind.t_min_c = 3; b.storm = b.model = { level: 0, low: 2, high: 2, why: "bare" }; });
  assert.deepEqual(facts(show({ baldy: null, crest: warm })).warm, []);
});

test("the words that carry the meaning, one by one", () => {
  assert.deepEqual(copy.BANDS, { below: "Below treeline", near: "Near treeline", above: "Above treeline" });
  assert.deepEqual(Object.values(copy.SCALE), ["Low", "Moderate", "Considerable", "High", "Extreme"]);
  assert.match(copy.WHY.bare, /too little snow/i);
  assert.match(copy.WHY.spread, /unsure/i);
  assert.deepEqual([0, 5, 24].map(copy.behind.forecast), ["This day is over.", "5 of this day's 24 hours are forecast.", "All of this day is forecast."]);
});

test("the record and the rule are said with the report's own numbers", () => {
  const { rules, skill } = JSON.parse(read("../../docs/avy-socal.json"));
  const said = copy.record.score(skill.storm, skill.model, skill.storm.events);
  assert.match(said, /On the 7 avalanches .* the storm rule was at 3 or more within a day of 6 and the model of 4\./);
  assert.match(said, /about 2 and 2\. Those levels were worked out afterwards/);
  assert.match(copy.board.topMeans(rules), /that day and the next 2\. It never goes above 3/);
  assert.match(copy.how.lines(rules)[0], /20 times over .* 80% of the way up/);
});

const calm = (doc) => quiet(doc, (b) => { b.storm.level = b.model.level = 2; });
const headline = (docs, options) => { const b = show(docs, options); return copy.board.top(b.top, b.topAreas, b.topAreas.length === AREAS.length, false, b.silent); };

test("the headline names every area it cannot speak for", () => {
  for (const crest_ of [null, aged(calm(crest), 9), { ...calm(crest), days: [] }]) {
    assert.match(headline({ baldy: calm(baldy), crest: crest_ }), /nothing is known for Angeles Crest\.$/);
  }
});

test("the strongest wind is the strongest hour's", () => {
  const f = facts(show({ baldy, crest }));
  const most = Math.max(...[baldy, crest].flatMap((d) => Object.values(d.days.find((x) => x.day === "2023-02-24").bands).map((b) => b.behind.wind_max_ms)));
  assert.equal(f.wind.ms, most);
});

test("a file from three days ago is old, not on its way", () => {
  const left = { ...aged(baldy, 72), days: baldy.days.filter((d) => d.day < "2023-02-23") };
  assert.deepEqual(levels(show({ baldy: left, crest }), "Baldy area"), [[0, "old"], [0, "old"], [0, "old"]]);
});

test("old numbers stay out of the summary", () => {
  assert.equal(facts(show({ baldy, crest: aged(crest, 9) })).snow.name, "Baldy area");
});

test("an area Snowrose has no hour for yet has no ice count and breaks nothing", () => {
  assert.equal(iceOf({ areas: { baldy: { valid: null } } }, "baldy", NOW), null);
});

test("a file whose newest hour can not be read is not fresh", () => {
  assert.deepEqual(levels(show({ baldy: { ...baldy, newest: null }, crest }), "Baldy area").map(([level]) => level), [0, 0, 0]);
});

test("a file without its parts is one that could not be read", () => {
  assert.deepEqual([baldy, {}, null, { ...baldy, newest: null }, { ...baldy, heights_m: null }].map(whole), [true, false, false, false, false]);
});
