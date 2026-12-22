import { existsSync } from "node:fs";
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
  await expect(page.getByText("MODEL INDEX - simulated, not a forecast")).toBeVisible();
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
  await page.getByRole("button", { name: "Tomorrow" }).click();
  await expect(page.getByRole("button", { name: "Tomorrow" })).toBeFocused();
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
