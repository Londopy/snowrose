import { existsSync, readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

import { expect, test } from "@playwright/test";

const FIXTURES = fileURLToPath(new URL("../avy/fixtures/", import.meta.url));
const HOME = "http://localhost:5184/";
const CORS = { "access-control-allow-origin": "*" };

async function open(page, { now = "2023-02-24T20:20:00Z", gone = [] } = {}) {
  const problems = [];
  page.on("console", (m) => m.type() === "error" && !gone.length && problems.push(m.text()));
  page.on("pageerror", (e) => problems.push(String(e)));
  await page.clock.setFixedTime(new Date(now));
  const answer = (file) => async (route) => {
    const path = FIXTURES + file(route.request().url());
    if (gone.some((g) => path.includes(g)) || !existsSync(path)) return route.fulfill({ status: 404, headers: CORS, body: "" });
    return route.fulfill({ path, contentType: "application/json", headers: CORS });
  };
  await page.route("**/data/level/**", answer((url) => url.slice(url.indexOf("level/"))));
  await page.route("https://raw.githubusercontent.com/**", answer(() => "overview.json"));
  await page.goto(HOME);
  await expect(page.locator("main")).not.toContainText("Reading the newest levels");
  return problems;
}

const row = (page, name) => page.getByRole("row", { name: new RegExp(name) }).first();

test("a storm shows at every height with its number, word and label", async ({ page }) => {
  const problems = await open(page);
  await expect(page.getByRole("heading", { level: 2 }).first()).toHaveText("The storm rule is at 3 today in every area.");
  await expect(row(page, "Baldy area").getByText("Considerable")).toHaveCount(3);
  await expect(page.locator(".av-area").getByText("MODEL INDEX - simulated, not a forecast")).toHaveCount(7);
  await expect(page.getByText("Not an avalanche forecast.")).toBeVisible();
  await expect(page.getByRole("link", { name: "So Cal Snow Avalanche Center" })).toHaveAttribute("href", "https://socalsnow.org");
  expect(problems).toEqual([]);
});

test("an area opens onto the weather behind its level and stays open on the other day", async ({ page }) => {
  await open(page);
  const name = page.getByRole("button", { name: "What is behind Baldy area" });
  await expect(page.getByText("New snow in 3 days").first()).toBeHidden();
  await name.click();
  await expect(name).toHaveAttribute("aria-expanded", "true");
  await expect(page.getByText("New snow in 3 days").first()).toBeVisible();
  await expect(page.getByText("wind-drifted snow").first()).toBeVisible();
  await page.getByRole("button", { name: "Tomorrow, Sat 25 Feb" }).click();
  await expect(page.getByRole("button", { name: "Tomorrow, Sat 25 Feb" })).toBeFocused();
  await expect(page.getByRole("heading", { name: "Baldy area, Sat 25 Feb" })).toBeVisible();
});

test("old weather shows no level", async ({ page }) => {
  await open(page, { now: "2023-02-25T05:00:00Z" });
  await expect(page.getByRole("heading", { level: 2 }).first()).toHaveText("The newest weather is 9 hours old, so no level is shown.");
  await expect(page.locator(".av-level")).toHaveCount(0);
});

test("one area that cannot be read says so and the rest stay", async ({ page }) => {
  await open(page, { gone: ["crest", "overview"] });
  await expect(row(page, "Angeles Crest")).toContainText("Could not be read");
  await expect(row(page, "Baldy area").getByText("Considerable")).toHaveCount(3);
  await expect(row(page, "Baldy area")).toContainText("Not read");
});

test("with nothing to read the notice and an explanation are still there", async ({ page }) => {
  await open(page, { gone: ["latest"] });
  await expect(page.getByRole("alert")).toContainText("The levels could not be read");
  await expect(page.getByText("Not an avalanche forecast.")).toBeVisible();
});

for (const width of [320, 390, 735, 740, 1000]) {
  test(`nothing runs off the side at ${width} px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 800 });
    await open(page);
    for (const b of await page.getByRole("button", { name: /What is behind/ }).all()) await b.click();
    expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)).toBeLessThanOrEqual(0);
  });
}

for (const colorScheme of ["light", "dark"]) {
  test(`every word can be read in ${colorScheme}`, async ({ page }) => {
    await page.emulateMedia({ colorScheme });
    await open(page);
    await page.getByRole("button", { name: "What is behind Baldy area" }).click();
    const faint = await page.evaluate(() => {
      const lum = (c) => c.map((v) => v / 255).map((v) => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4)).reduce((t, v, i) => t + v * [0.2126, 0.7152, 0.0722][i], 0);
      const rgb = (text) => text.match(/[\d.]+/g).map(Number);
      const out = [];
      const walk = document.createTreeWalker(document.querySelector("#app"), NodeFilter.SHOW_TEXT);
      while (walk.nextNode()) {
        const el = walk.currentNode.parentElement;
        if (!walk.currentNode.data.trim() || !el.checkVisibility() || el.closest("svg, .skip")) continue;
        let under = el;
        while (under && (rgb(getComputedStyle(under).backgroundColor)[3] ?? 1) === 0) under = under.parentElement;
        const [a, b] = [lum(rgb(getComputedStyle(el).color).slice(0, 3)), lum(rgb(getComputedStyle(under ?? document.body).backgroundColor).slice(0, 3))];
        const ratio = (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
        if (ratio < 4.5) out.push(`${ratio.toFixed(1)} ${walk.currentNode.data.slice(0, 40)}`);
      }
      return out;
    });
    expect(faint).toEqual([]);
  });
}

const SLUGS = ["baldy", "cucamonga", "wrightwood", "crest", "gorgonio", "bigbear", "jacinto"];
const DAY = "2023-02-24";
const NOW = "2023-02-24T20:20:00Z";
const files = () => Object.fromEntries(SLUGS.map((a) => [a, JSON.parse(readFileSync(`${FIXTURES}level/${a}/latest.json`, "utf8"))]));
const overview = JSON.parse(readFileSync(`${FIXTURES}overview.json`, "utf8"));

async function openWith(page, docs, { now = NOW, ticking = false } = {}) {
  const seen = { docs };
  if (ticking) await page.clock.install({ time: new Date(now) });
  else await page.clock.setFixedTime(new Date(now));
  await page.route("**/data/level/**", (route) => {
    const doc = seen.docs[route.request().url().split("level/")[1].split("/")[0]];
    return doc ? route.fulfill({ json: doc }) : route.fulfill({ status: 404, body: "" });
  });
  await page.route("https://raw.githubusercontent.com/**", (route) => route.fulfill({ json: overview, headers: { "access-control-allow-origin": "*" } }));
  await page.goto(HOME);
  return seen;
}

const today = (doc) => doc.days.find((d) => d.day === DAY).bands;
const set = (band, storm, model) => { band.storm.level = storm; band.model.level = model; };

test("each height stands by its own name with its own number, highest on top on a phone", async ({ page }, info) => {
  const docs = files();
  const b = today(docs.baldy);
  set(b.below, 1, 2); set(b.near, 2, 3); set(b.above, 3, 4);
  await openWith(page, docs);
  const cells = page.locator(".av-area").first().locator("td");
  await expect(cells.first()).toBeVisible();
  const got = await cells.evaluateAll((all) => all.map((td) => {
    const head = document.querySelectorAll(".av-board > thead th")[td.cellIndex].textContent;
    const name = td.querySelector(".av-bandname");
    return { head, shown: name.checkVisibility() ? name.textContent : null, text: td.textContent.replace(name.textContent, ""), top: td.getBoundingClientRect().top, seen: td.checkVisibility() };
  }));
  const words = ["1LowsimulatedModel says 2", "2ModeratesimulatedModel says 3", "3ConsiderablesimulatedModel says 4"];
  expect(got.slice(0, 3).map((c) => [c.head, c.text.split("about")[0]])).toEqual(["Below treeline", "Near treeline", "Above treeline"].map((h, k) => [h, words[k]]));
  expect(got.every((c) => c.seen)).toBe(true);
  if (info.project.name === "phone") {
    expect([...got].sort((x, y) => x.top - y.top).map((c) => c.shown)).toEqual(["Above treeline", "Near treeline", "Below treeline", "Ice now"]);
  }
});

test("a 1 anywhere brings the fixed warning onto the page", async ({ page }) => {
  const docs = files();
  set(today(docs.gorgonio).above, 2, 1);
  await openWith(page, docs);
  await expect(page.getByText("Low does not mean safe.")).toBeVisible();
});

test("the page reads again after ten minutes, and a read that fails leaves the last levels up", async ({ page }) => {
  const seen = await openWith(page, files(), { ticking: true });
  const row = page.locator(".av-area").first();
  await expect(row.locator(".av-level")).toHaveCount(3);
  const next = files();
  for (const b of Object.values(today(next.baldy))) set(b, 2, 2);
  seen.docs = next;
  await page.clock.runFor(601e3);
  await expect(row.getByText("Moderate")).toHaveCount(3);
  seen.docs = { ...next, baldy: null };
  const answered = page.waitForResponse((r) => r.url().includes("level/baldy") && r.status() === 404);
  await page.clock.runFor(601e3);
  await answered;
  await page.waitForTimeout(300);
  await expect(row.getByText("Moderate")).toHaveCount(3);
});

test("tomorrow says so when the forecast stops short of it", async ({ page }) => {
  const docs = files();
  for (const d of Object.values(docs)) d.days = d.days.filter((x) => x.day <= DAY);
  await openWith(page, docs);
  await page.getByRole("button", { name: /^Tomorrow/ }).click();
  await expect(page.locator("main h2").first()).toContainText("does not reach the end of tomorrow yet");
});

test("the numbers behind a level are the ones beside their names", async ({ page }) => {
  const docs = files();
  Object.assign(today(docs.baldy).below.behind, { snow_mm: 25.4, rain_mm: 5.08 });
  await openWith(page, docs);
  await page.getByRole("button", { name: "What is behind Baldy area" }).click();
  const why = page.locator("#behind-baldy .av-why");
  await expect(why.locator("tr", { hasText: "New snow that day" }).locator("td").first()).toHaveText("10.0 in (25 mm of water)");
  await expect(why.locator("tr", { hasText: "Rain" }).locator("td").first()).toHaveText("0.20 in");
});

test("the rule's meaning, its record, its limits and the summary are all on the page", async ({ page }) => {
  await openWith(page, files());
  await expect(page.locator(".av-means")).toContainText("a 2 is not a check of the snow");
  await expect(page.locator(".av-short li").first()).toContainText("Most new snow in three days");
  await expect(page.getByText("On the 7 avalanches on record")).toBeVisible();
  await expect(page.getByText("Neither method knows what is under the new snow.")).toBeVisible();
});

test("old files do not turn last week into bare ground", async ({ page }) => {
  const docs = files();
  for (const doc of Object.values(docs)) {
    doc.newest = "2023-02-24T12:00Z";
    for (const d of doc.days) for (const b of Object.values(d.bands)) b.storm = b.model = { level: 0, low: 0, high: 0, why: "old" };
  }
  await openWith(page, docs);
  await page.getByRole("button", { name: "What is behind Baldy area" }).click();
  await expect(page.locator("#behind-baldy .av-week")).not.toContainText("Too little snow");
});

test("one damaged file leaves the other areas up", async ({ page }) => {
  await openWith(page, { ...files(), bigbear: {} });
  await expect(page.locator(".av-area").first().locator(".av-level")).toHaveCount(3, { timeout: 2000 });
});

test("the ten minute redraw leaves the keyboard where it was", async ({ page }) => {
  await openWith(page, files(), { ticking: true });
  const name = page.getByRole("button", { name: "What is behind San Jacinto" });
  await name.focus();
  await page.clock.runFor(601e3);
  await page.waitForTimeout(300);
  await expect(name).toBeFocused({ timeout: 1000 });
});

test("at five in the morning the page opens on the day about to start", async ({ page }) => {
  await open(page, { now: "2023-02-24T13:00:00Z" });
  await expect(page.getByRole("button", { name: "Today, Fri 24 Feb" })).toHaveAttribute("aria-pressed", "true");
  await expect(page.locator(".av-day")).toHaveText("Fri 24 Feb 7 am to Sat 25 Feb 7 am");
});

test("areas that could not be read are named in the headline", async ({ page }) => {
  await open(page, { gone: ["crest", "gorgonio"] });
  await expect(page.locator("main h2").first()).toContainText("nothing is known for Angeles Crest and San Gorgonio Wilderness.");
  await expect(page.locator("body > [role=status]")).toContainText("nothing is known for Angeles Crest");
});

test("large text still fits a small phone", async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 800 });
  await open(page);
  await page.addStyleTag({ content: "html { font-size: 24px; }" });
  expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)).toBeLessThanOrEqual(0);
});

test("an area with one height shows its level first, then why there is one, then the ice", async ({ page }) => {
  await open(page);
  const cells = page.locator(".av-area", { hasText: "Angeles Crest" }).locator("td");
  const seen = await cells.evaluateAll((all) => all.map((td) => [td.getBoundingClientRect(), td.textContent]).sort(([a], [b]) => a.top - b.top || a.left - b.left).map(([, text]) => text));
  expect(seen[0]).toContain("Considerable");
  expect(seen[1]).toContain("No clear treeline here");
  expect(seen[2]).toContain("steep zones");
});
