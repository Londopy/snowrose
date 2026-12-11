import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";

import { DataError, load, loadAt } from "../src/data.js";

const BASE = "https://data.test/";
const FIXTURES = new URL("../fixtures/", import.meta.url);

/** A fetch that answers from site/fixtures, with some files replaced by a status or an error. */
function serve(overrides = {}) {
  const asked = [];
  globalThis.fetch = async (url) => {
    const file = String(url).slice(BASE.length);
    asked.push(file);
    const answer = overrides[file];
    if (answer instanceof Error) throw answer;
    if (typeof answer === "number") return new Response("", { status: answer });
    if (typeof answer === "string") return new Response(answer);
    try {
      return new Response(await readFile(new URL(file, FIXTURES)));
    } catch {
      return new Response("", { status: 404 });
    }
  };
  return asked;
}

test("the live view loads the newest hour, the outlook and the fourteen days before it", async () => {
  const asked = serve();
  const view = await load("baldy", BASE);
  assert.equal(view.hour.valid, "2026-12-09T05:00Z");
  assert.equal(view.outlook.issued, "2026-12-09T05:00Z");
  assert.equal(view.outlook.days[0].day, "2026-12-08");
  assert.deepEqual(view.days.map((d) => d.day), [
    "2026-11-24", "2026-11-25", "2026-11-26", "2026-11-27", "2026-11-28", "2026-11-29", "2026-11-30",
    "2026-12-01", "2026-12-02", "2026-12-03", "2026-12-04", "2026-12-05", "2026-12-06", "2026-12-07",
  ]);
  assert.equal(view.status.areas.baldy.last_valid, "2026-12-09T05:00Z");
  assert.equal(view.agree.valid, "2026-12-09T05:00Z");
  assert.equal(view.agreeDays.issued, "2026-12-09T05:00Z");
  assert.equal(asked.length, 19);
});

test("a missing outlook is an error that names the file", async () => {
  serve({ "outlook/baldy/latest.json": 404 });
  await assert.rejects(load("baldy", BASE), (err) => {
    assert.ok(err instanceof DataError);
    assert.deepEqual([err.file, err.reason], ["outlook/baldy/latest.json", "missing"]);
    return true;
  });
});

test("each way a needed file can fail has its own reason", async () => {
  const timeout = Object.assign(new Error("took too long"), { name: "TimeoutError" });
  const cases = [[timeout, "timeout"], [new TypeError("fetch failed"), "unreachable"], [503, "status"], ["<html>", "unreadable"]];
  for (const [answer, reason] of cases) {
    serve({ "out/baldy/latest.json": answer });
    await assert.rejects(load("baldy", BASE), (err) => err.file === "out/baldy/latest.json" && err.reason === reason);
  }
});

test("the status and a day file can be missing without stopping the page", async () => {
  serve({ "status.json": 500, "days/baldy/2026-11-30.json": 404 });
  const view = await load("baldy", BASE);
  assert.equal(view.status, null);
  assert.equal(view.days[6], null);
  assert.equal(view.days[7].day, "2026-12-01");
});

test("no day file is asked for from before the season", async () => {
  const outlook = JSON.parse(await readFile(new URL("outlook/baldy/latest.json", FIXTURES), "utf8"));
  outlook.season_start = "2026-12-05T00:00Z";
  const asked = serve({ "outlook/baldy/latest.json": JSON.stringify(outlook) });
  const view = await load("baldy", BASE);
  assert.deepEqual(asked.filter((f) => f.startsWith("days/")).sort(),
    ["days/baldy/2026-12-04.json", "days/baldy/2026-12-05.json", "days/baldy/2026-12-06.json", "days/baldy/2026-12-07.json"]);
  assert.deepEqual(view.days.slice(0, 10), Array(10).fill(null));
});

test("a past hour loads with the outlook that was kept at or before it", async () => {
  serve();
  const view = await loadAt("baldy", "2026-12-09T05:00Z", BASE);
  assert.equal(view.hour.valid, "2026-12-09T05:00Z");
  assert.equal(view.outlook.issued, "2026-12-09T05:00Z");
  assert.equal(view.latest.season_start, "2026-11-01T00:00Z");
  assert.equal(view.today, null);
  assert.equal(view.days.at(-1).day, "2026-12-07");
});

test("a past hour from before any kept outlook has none, and its own day's file", async () => {
  const asked = serve();
  const view = await loadAt("baldy", "2026-12-05T15:00Z", BASE);
  assert.equal(view.hour.valid, "2026-12-05T15:00Z");
  assert.equal(view.outlook, null);
  assert.equal(view.today.day, "2026-12-05");
  assert.deepEqual(view.days.map((d) => d && d.day).slice(0, 4), [null, null, null, "2026-11-24"]);
  assert.equal(view.days.at(-1).day, "2026-12-04");
  assert.ok(!asked.some((f) => f.startsWith("outlook/baldy/2026")));
});

test("the hour that ends a local day belongs to it", async () => {
  const asked = serve({ "out/baldy/2026-12-06/08.json": "{}" });
  const view = await loadAt("baldy", "2026-12-06T08:00Z", BASE);
  assert.equal(view.today.day, "2026-12-05");
  assert.ok(!asked.includes("days/baldy/2026-12-06.json"));
});

test("a past hour that was never published is an error naming its file", async () => {
  serve();
  await assert.rejects(loadAt("baldy", "2026-12-07T03:00Z", BASE),
    (err) => err.file === "out/baldy/2026-12-07/03.json" && err.reason === "missing");
});

test("the ensemble's files are ones a view can do without", async () => {
  serve({ "ensemble/baldy/latest.json": 404, "ensemble/baldy/outlook.json": 404 });
  const view = await load("baldy", BASE);
  assert.equal(view.agree, null);
  assert.equal(view.agreeDays, null);
  assert.equal(view.hour.valid, "2026-12-09T05:00Z");
});

test("a past hour from before the first ensemble file does not ask for one", async () => {
  const asked = serve();
  const view = await loadAt("baldy", "2026-12-05T15:00Z", BASE);
  assert.equal(view.agree, null);
  assert.deepEqual(asked.filter((file) => file.startsWith("ensemble/")), ["ensemble/baldy/latest.json"]);
  const later = await loadAt("baldy", "2026-12-09T05:00Z", BASE);
  assert.equal(later.agree.valid, "2026-12-09T05:00Z");
});
