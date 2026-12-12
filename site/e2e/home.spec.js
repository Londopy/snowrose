import { expect, test } from "@playwright/test";

import { fixture, open } from "./serve.js";

const overview = fixture("overview.json");
const NAMES = ["Baldy area", "Cucamonga / Icehouse", "Wrightwood / Blue Ridge", "Angeles Crest", "San Gorgonio Wilderness", "Big Bear", "San Jacinto"];

const home = (page, options = {}) => open(page, { query: "", ...options });
const area = (page, name) => page.locator("#areas > li").filter({ has: page.getByRole("heading", { name, exact: true }) });

test("the seven areas are listed in order under the notice", async ({ page }) => {
  const problems = await home(page);
  await expect(page.locator("#areas h2")).toHaveText(NAMES);
  await expect(page.getByText(overview.notice)).toBeVisible();
  await expect(page.getByRole("note").getByRole("link", { name: "So Cal Snow Avalanche Center" })).toHaveAttribute("href", "https://socalsnow.org");
  await expect(page.getByRole("note").getByText("The model cannot see cornices, gully cross-loading, rockfall or when cloud arrives.")).toBeVisible();
  await expect(page.locator("#areas .stats").first()).toBeVisible();
  expect(problems).toEqual([]);
});

test("an area gives its numbers by name, and the header says how old the newest hour is", async ({ page }) => {
  await home(page);
  const crest = area(page, "Angeles Crest");
  await expect(page.locator("#home-newest")).toHaveText("Newest model hour ended 9 pm on 8 December, 20 minutes ago.");
  // an area on the newest hour does not repeat it
  await expect(crest.locator(".sub")).toHaveCount(0);
  await expect(crest.locator(".stats div")).toHaveText([
    "New snow, last 3 daysNone",
    "Last storm snow levelabout 8,200 ft",
    "Coldest last night, 9,000 ft19°F",
    "Ridge wind28 mph from N",
  ]);
  await expect(crest.locator(".ice p")).toHaveText("Ice on 92 of 160 steep zones");
  await expect(crest.locator(".tag")).toHaveText(["Concerns: none noted"]);
  await expect(crest).not.toHaveAttribute("data-old");
});

test("the ice bar is as long as the share of steep zones with ice", async ({ page }) => {
  await home(page);
  const [bar, track] = await area(page, "Angeles Crest").locator(".meter").evaluate((el) => [el.firstElementChild.getBoundingClientRect().width, el.getBoundingClientRect().width]);
  expect(bar / track).toBeCloseTo(92 / 160, 2);
});

test("a concern names its level and the peak it is highest on", async ({ page }) => {
  const crest = { ...overview.areas.crest, new_snow_mm: 4, concerns: [{ problem: "wind", level: 2, peak: "throop" }] };
  await home(page, { replace: { "overview.json": { ...overview, areas: { ...overview.areas, crest } } } });
  const card = area(page, "Angeles Crest");
  await expect(card.locator(".stats dd").first()).toHaveText("1.6 in (4 mm of water)");
  await expect(card.locator(".tag")).toHaveText(["Wind-drifted snow: elevated on Throop Peak"]);
});

test("each area links to its first peak and lists every peak", async ({ page }) => {
  await home(page);
  await expect(page.locator("#areas .peaklist a")).toHaveCount(34);
  const gorgonio = area(page, "San Gorgonio Wilderness");
  await expect(gorgonio.getByRole("heading").getByRole("link")).toHaveAttribute("href", "?peak=san_gorgonio");
  await expect(gorgonio.locator(".peaklist a")).toHaveCount(11);
  await gorgonio.getByRole("link", { name: "Grinnell Mountain" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Grinnell Mountain");
});

test("an area more than 6 hours old is greyed and says its age", async ({ page }) => {
  const concerns = [{ problem: "wet", level: 2, peak: "san_jacinto" }];
  const jacinto = { ...overview.areas.jacinto, valid: "2026-12-08T22:00Z", concerns };
  await home(page, { replace: { "overview.json": { ...overview, areas: { ...overview.areas, jacinto } } } });
  const old = area(page, "San Jacinto");
  await expect(old).toHaveAttribute("data-old", "");
  await expect(old.locator(".sub")).toHaveText("Newest model hour ended 2 pm on 8 December, 7 hours ago. Read these as old.");
  await expect(area(page, "Big Bear")).not.toHaveAttribute("data-old");
  // an old level keeps its words and gives up its colour
  await expect(old.locator(".tag")).toContainText("Wet snow: elevated");
  const face = (tag) => tag.evaluate((node) => getComputedStyle(node).backgroundColor);
  expect(await face(old.locator(".tag"))).toBe(await face(area(page, "Big Bear").locator(".tag")));
});

test("an area with no hours says there is no run yet and keeps its peaks", async ({ page }) => {
  await home(page, { replace: { "overview.json": { ...overview, areas: { ...overview.areas, bigbear: { valid: null } } } } });
  const empty = area(page, "Big Bear");
  await expect(empty.locator(".sub")).toHaveText("No model run yet.");
  await expect(empty.locator(".stats")).toHaveCount(0);
  await expect(empty.getByRole("link", { name: "Sugarloaf Mountain" })).toBeVisible();
});

test("with no overview file the page says so and every peak is still a link", async ({ page }) => {
  await home(page, { replace: { "overview.json": 404 } });
  await expect(page.getByRole("alert")).toContainText("The model run could not be loaded.");
  await expect(page.getByRole("alert")).toContainText("overview.json has not been published.");
  await expect(page.getByRole("button", { name: "Try again" })).toBeVisible();
  await expect(page.locator("#areas .peaklist a")).toHaveCount(34);
  await expect(page.locator("#areas .stats")).toHaveCount(0);
  await expect(page.getByText(overview.notice)).toBeVisible();
});

test("the peaks are there before the numbers arrive", async ({ page }) => {
  let release;
  const hold = new Promise((resolve) => {
    release = resolve;
  });
  await home(page, { hold });
  await expect(page.locator("#areas .peaklist a")).toHaveCount(34);
  await expect(page.getByRole("status")).toHaveText("Loading the newest model run.");
  release();
  await expect(page.locator("#areas .stats")).toHaveCount(7);
  await expect(page.getByRole("status")).toHaveCount(0);
});

test("the overview fits every width", async ({ page }) => {
  await home(page);
  await expect(page.locator("#areas .stats")).toHaveCount(7);
  for (const width of [320, 390, 768, 1280]) {
    await page.setViewportSize({ width, height: 800 });
    const [scroll, inner] = await page.evaluate(() => [document.documentElement.scrollWidth, window.innerWidth]);
    expect(scroll, `at ${width} wide`).toBeLessThanOrEqual(inner);
  }
});

test("the address of a peak that does not exist opens the overview", async ({ page }) => {
  await home(page, { query: "?peak=nosuch" });
  await expect(page.locator("#areas h2")).toHaveCount(7);
});

test("an area whose numbers cannot be read says so and the others keep theirs", async ({ page }) => {
  const { jacinto, ...rest } = overview.areas;
  const areas = { ...rest, crest: { valid: "2026-12-09T05:00Z" }, bigbear: { ...overview.areas.bigbear, valid: "soon" } };
  const problems = await home(page, { replace: { "overview.json": { ...overview, areas } } });
  await expect(area(page, "Baldy area").locator(".stats div")).toHaveCount(4);
  for (const name of ["Angeles Crest", "Big Bear", "San Jacinto"]) {
    await expect(area(page, name).locator(".sub")).toHaveText("This area's numbers could not be read.");
    await expect(area(page, name).locator(".stats")).toHaveCount(0);
  }
  await expect(page.locator("#areas .peaklist a")).toHaveCount(34);
  expect(problems).toEqual([]);
});

test("an overview file with no areas still lists every peak", async ({ page }) => {
  const problems = await home(page, { replace: { "overview.json": { notice: overview.notice } } });
  await expect(page.locator("#areas .sub")).toHaveText(Array(7).fill("This area's numbers could not be read."));
  await expect(page.locator("#areas .peaklist a")).toHaveCount(34);
  expect(problems).toEqual([]);
});

test("the ages count up and a focused peak link keeps focus", async ({ page }) => {
  await home(page, { ticking: true });
  const link = page.getByRole("link", { name: "Grinnell Mountain" });
  await expect(link).toBeVisible();
  await link.focus();
  await page.clock.runFor(61_000);
  await expect(page.locator("#home-newest")).toHaveText("Newest model hour ended 9 pm on 8 December, 21 minutes ago.");
  await expect(link).toBeFocused();
});

test("going into an area from the overview arrives through a squall that clears", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "no-preference" });
  await home(page);
  await page.locator('#areas a[href^="?peak="]').first().click();
  await expect(page.locator(".squall")).toBeAttached();
  await expect(page.locator(".head h1")).toBeVisible();
  await expect(page.locator(".squall")).toHaveCount(0);
});

test("a peak page opened directly, or with reduced motion, has no squall", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "no-preference" });
  await page.addInitScript(() => {
    window.squalls = 0;
    new MutationObserver((list) => {
      for (const { addedNodes } of list) for (const node of addedNodes) if (node.classList?.contains("squall")) window.squalls += 1;
    }).observe(document.documentElement, { childList: true, subtree: true });
  });
  await home(page, { query: "?peak=baldy" });
  await expect(page.locator(".head h1")).toBeVisible();
  expect(await page.evaluate(() => window.squalls)).toBe(0);
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/");
  await page.locator('#areas a[href^="?peak="]').first().click();
  await expect(page.locator(".head h1")).toBeVisible();
  expect(await page.evaluate(() => window.squalls)).toBe(0);
});
