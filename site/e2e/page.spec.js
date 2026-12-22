import { expect, test } from "@playwright/test";

import { fixture, open } from "./serve.js";

const hour = fixture("out/baldy/latest.json");
const baldy = hour.peaks.baldy;

test("the notice, the center link and the cannot-see line show without a click", async ({ page }) => {
  await open(page);
  await expect(page.getByText(hour.notice)).toBeVisible();
  await expect(page.getByRole("note").getByRole("link", { name: "So Cal Snow Avalanche Center" })).toHaveAttribute("href", "https://socalsnow.org");
  await expect(page.getByRole("note").getByText("The model cannot see cornices, gully cross-loading, rockfall or when cloud arrives.")).toBeVisible();
});

test("the peak, how old its newest hour is, and only bands with steep ground", async ({ page }) => {
  await open(page);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Mt. Baldy (San Antonio)");
  await expect(page.locator(".sub")).toContainText("Newest model hour ended 9 pm on 8 December, 20 minutes ago.");
  const bands = page.getByRole("group", { name: "Elevation band", exact: true }).getByRole("button");
  await expect(bands).toHaveText(["7,500 to 8,500 ft", "8,500 to 9,500 ft", "9,500 to 10,500 ft"]);
  await expect(bands.last()).toHaveAttribute("aria-pressed", "true");
});

test("the surface rose has every zone and counts the ice", async ({ page }) => {
  await open(page);
  const zones = page.locator("#surface .rose [data-zone]");
  await expect(zones).toHaveCount(40);
  for (const z of [0, 7, 12, 27, 32, 39]) {
    const name = await zones.nth(z).getAttribute("aria-label");
    expect(name.includes("no steep ground")).toBe(!baldy.has_terrain[z]);
  }
  await expect(zones.nth(27)).toHaveAttribute("aria-label", "SE, 9,500 to 10,500 ft: Ice");
  await expect(zones.nth(16)).toHaveAttribute("aria-label", "N, 8,500 to 9,500 ft: Wind-affected");
  const steep = baldy.has_terrain.filter(Boolean).length;
  const ice = baldy.surface.filter((s, z) => s === 4 && baldy.has_terrain[z]).length;
  expect([ice, steep]).toEqual([17, 24]);
  await expect(page.locator("#surface .count")).toHaveText("Ice on 17 of 24 zones with steep ground.");
});

test("today has a row per aspect, east first, with forecast hours and the time now marked", async ({ page }) => {
  await open(page);
  const rows = page.locator("#today .row");
  await expect(rows.locator(".aspect")).toHaveText(["E", "SE", "S", "SW", "W", "NW", "N", "NE"]);
  for (const row of await rows.all()) {
    await expect(row.locator("[data-slot]")).toHaveCount(24);
    await expect(row.locator("[data-slot][data-forecast]")).toHaveCount(3);
    await expect(row.locator("[data-slot='20']")).not.toHaveAttribute("data-forecast");
    await expect(row.locator("[data-now-slot]")).toHaveAttribute("data-now-slot", "21");
  }
  await expect(rows.nth(1).locator("[data-slot='9']")).toHaveAttribute("data-state", "6");
  await expect(rows.nth(1).locator(".say")).toHaveText("Ice until about 7 am. Wet from 8 am. Refreezes about 4 pm.");
  await expect(rows.nth(6).locator(".say")).toHaveText("Wind-affected until about 10 pm. Firm from 10 pm.");
});

test("a zone is reached with Tab and chosen with Enter, and its levels are read out", async ({ page }) => {
  await open(page);
  // Tab presses made on the loading plate would use up the loop on a slow machine
  await expect(page.locator("#surface [data-zone]").first()).toBeVisible();
  for (let i = 0; i < 40; i += 1) {
    await page.keyboard.press("Tab");
    if (await page.evaluate(() => document.activeElement.hasAttribute("data-zone"))) break;
  }
  await expect(page.locator(":focus")).toHaveAttribute("data-zone", "24");
  await page.keyboard.press("ArrowRight");
  await page.keyboard.press("ArrowRight");
  await page.keyboard.press("Enter");
  const word = (v) => (v >= 75 ? "strong signal" : v >= 45 ? "elevated" : v >= 20 ? "watch" : "none noted");
  const picked = page.locator("#zone");
  await expect(picked).toContainText("E, 9,500 to 10,500 ft");
  await expect(picked).toContainText(`New snow: ${word(baldy.storm[26])}`);
  await expect(picked).toContainText(`Wind-drifted snow: ${word(baldy.wind[26])}`);
  await expect(picked).toContainText(`Wet snow: ${word(baldy.wet[26])}`);
  await expect(picked).toContainText(`Buried weak layer: ${word(baldy.persistent[26])}`);
  await expect(picked).toContainText("Surface: Ice");
  await expect(page.locator(":focus")).toHaveAttribute("data-zone", "26");
  await expect(page).toHaveURL(/aspect=E/);
});

test("ground that is not steep is never read as a level", async ({ page }) => {
  await open(page);
  const flat = page.locator("#concerns .rose [data-zone][aria-disabled='true']");
  await expect(flat).toHaveCount(5 * 16);
  for (const name of await flat.evaluateAll((els) => els.map((el) => el.getAttribute("aria-label")))) {
    expect(name).toContain("no steep ground");
    expect(name).not.toContain("none noted");
  }
});

test("the peak and band live in the address", async ({ page }) => {
  await open(page, { query: "?peak=harwood&band=1" });
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Mt. Harwood");
  const bands = page.getByRole("group", { name: "Elevation band", exact: true }).getByRole("button");
  await expect(bands).toHaveCount(4);
  await expect(bands.nth(1)).toHaveAttribute("aria-pressed", "true");
  await bands.nth(2).click();
  await expect(page).toHaveURL(/band=2/);
  await expect(page.locator("#today h2")).toContainText("8,500 to 9,500 ft");
  await page.getByRole("navigation", { name: "Peak" }).getByRole("link", { name: "Thunder Mountain" }).click();
  await expect(page).toHaveURL(/peak=thunder/);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Thunder Mountain");
});

test("a band with no steep ground in the address falls back to the highest that has some", async ({ page }) => {
  await open(page, { query: "?peak=baldy&band=4" });
  const bands = page.getByRole("group", { name: "Elevation band", exact: true }).getByRole("button");
  await expect(bands.last()).toHaveAttribute("aria-pressed", "true");
  await expect(page.locator("#today h2")).toContainText("9,500 to 10,500 ft");
});

test("nothing fails to load and nothing scrolls sideways at any width", async ({ page }) => {
  const problems = await open(page);
  await expect(page.locator("#today .row")).toHaveCount(8);
  for (const width of [320, 390, 768, 1280]) {
    await page.setViewportSize({ width, height: 800 });
    const [scroll, inner] = await page.evaluate(() => [document.documentElement.scrollWidth, window.innerWidth]);
    expect(scroll, `at ${width} wide`).toBeLessThanOrEqual(inner);
  }
  expect(problems).toEqual([]);
});

test.describe("on a device in another time zone", () => {
  test.use({ timezoneId: "Asia/Tokyo" });

  test("times are still Pacific and the day is still cut at UTC-8", async ({ page }) => {
    await open(page);
    await expect(page.locator(".sub")).toContainText("ended 9 pm on 8 December");
    await expect(page.locator("#today h2")).toContainText("Tue 8 Dec");
    await expect(page.locator("#today .row").first().locator("[data-now-slot]")).toHaveAttribute("data-now-slot", "21");
    await expect(page.locator("#today .axis")).toContainText("midnight");
  });
});

test("a band in the address that is not a whole number falls back to the top band", async ({ page }) => {
  for (const band of ["3x", "3.5", ""]) {
    const problems = await open(page, { query: `?peak=baldy&band=${band}` });
    await expect(page.locator(".bands [aria-pressed=true]")).toContainText("10,500 ft");
    await expect(page.locator("#past table")).toBeVisible();
    expect(problems, band).toEqual([]);
    await page.unrouteAll();
  }
});

test("one Tab from the surface panel's heading reaches a zone of the surface rose", async ({ page }) => {
  await open(page);
  await page.locator("#surface summary").focus();
  await page.keyboard.press("Tab");
  expect(await page.evaluate(() => document.activeElement.dataset.key)).toBe("surface:24");
});

test("a chosen zone with nothing raised reads only its levels", async ({ page }) => {
  await open(page, { query: "?peak=baldy&band=3&aspect=SE" });
  await expect(page.locator("#zone h3")).toBeVisible();
  await expect(page.locator("#zone")).not.toContainText("null");
});

const EXPLAIN = "Confidence is how many of 20 runs with slightly different weather give the same level. It does not say the model is right.";
const NO_CONFIDENCE = "Confidence is not available for this hour.";

test("a chosen zone says how far the runs agree on each level and on the surface", async ({ page }) => {
  const agree = fixture("ensemble/baldy/latest.json");
  Object.assign(agree.peaks.baldy, { wind: agree.peaks.baldy.wind.with(25, 79), wet: agree.peaks.baldy.wet.with(25, 59) });
  expect(agree.peaks.baldy.surface[25]).toBe(75);
  const problems = await open(page, { query: "?peak=baldy&band=3&aspect=NE", replace: { "ensemble/baldy/latest.json": agree } });
  const zone = page.locator("#zone");
  await expect(zone.locator("li", { hasText: "New snow" })).toContainText("Confidence: high");
  await expect(zone.locator("li", { hasText: "Wind-drifted snow" })).toContainText("Confidence: medium");
  await expect(zone.locator("li", { hasText: "Wet snow" })).toContainText("Confidence: low");
  await expect(zone.locator("li", { hasText: "Buried weak layer" })).toContainText("Confidence: high");
  await expect(zone.locator("p", { hasText: "Surface:" })).toContainText("Confidence: medium");
  await expect(page.locator("#concerns")).toContainText(EXPLAIN);
  await expect(page.locator("#concerns")).not.toContainText(NO_CONFIDENCE);
  expect(problems).toEqual([]);
});

test("agreement from another hour is not shown", async ({ page }) => {
  const other = { ...fixture("ensemble/baldy/latest.json"), valid: "2026-12-09T04:00Z" };
  const problems = await open(page, {
    query: "?peak=baldy&band=3&aspect=NE",
    replace: { "ensemble/baldy/latest.json": other, "ensemble/baldy/outlook.json": 404 },
  });
  await expect(page.locator("#zone")).toContainText("Surface:");
  await expect(page.locator("#concerns")).toContainText(NO_CONFIDENCE);
  await expect(page.locator("#app")).not.toContainText("Confidence:");
  await expect(page.locator("#app")).not.toContainText(EXPLAIN);
  expect(problems.filter((problem) => !problem.includes("404"))).toEqual([]);
});

test("agreement by another model is not shown", async ({ page }) => {
  const agree = fixture("ensemble/baldy/latest.json");
  const other = { ...agree, model: { ...agree.model, params: "0000" } };
  await open(page, { query: "?peak=baldy&band=3&aspect=NE", replace: { "ensemble/baldy/latest.json": other } });
  await expect(page.locator("#concerns")).toContainText(NO_CONFIDENCE);
  await expect(page.locator("#zone")).not.toContainText("Confidence:");
});

test("an area with no ensemble files shows everything else", async ({ page }) => {
  const none = { "ensemble/bigbear/latest.json": 404, "ensemble/bigbear/outlook.json": 404 };
  const problems = await open(page, { query: "?peak=sugarloaf&aspect=N", replace: none });
  await expect(page.locator("#zone")).toContainText("Surface:");
  await expect(page.locator("#concerns")).toContainText(NO_CONFIDENCE);
  await expect(page.locator("#app")).not.toContainText("Confidence:");
  expect(problems.filter((problem) => !problem.includes("404"))).toEqual([]);
});

test("old weather makes every confidence low", async ({ page }) => {
  await open(page, { query: "?peak=baldy&band=3&aspect=E", now: "2026-12-09T12:30:00Z" });
  const zone = page.locator("#zone");
  await expect(zone.locator("li")).toHaveCount(4);
  for (const item of await zone.locator("li").all()) await expect(item).toContainText("Confidence: low");
  await expect(zone.locator("p", { hasText: "Surface:" })).toContainText("Confidence: low");
});

test("a past hour uses that hour's agreement, and says when there is none", async ({ page }) => {
  await open(page, { query: "?peak=baldy&band=3&aspect=E&at=2026-12-09T05:00Z" });
  await expect(page.locator("#zone li", { hasText: "New snow" })).toContainText("Confidence: high");
  await expect(page.locator("#concerns")).toContainText(EXPLAIN);
  await open(page, { query: "?peak=baldy&band=3&aspect=E&at=2026-12-05T15:00Z" });
  await expect(page.locator("#zone")).toContainText("Surface:");
  await expect(page.locator("#concerns")).toContainText(NO_CONFIDENCE);
  await expect(page.locator("#zone")).not.toContainText("Confidence:");
});

test("the steep-ground plate says how much of the ground is 30 to 45 degrees", async ({ page }) => {
  await open(page);
  await expect(page.locator("#steep")).toContainText("60% of the ground near this summit is 30 to 45 degrees; 2% is steeper.");
  await open(page, { query: "?peak=harwood" });
  await expect(page.locator("#steep")).toContainText("67% of the ground near this summit is 30 to 45 degrees; 4% is steeper.");
});

test("the short version reads the picked band from the same files as the timeline", async ({ page }) => {
  await open(page);
  const cards = page.locator("#short .card");
  await expect(cards).toHaveCount(4);
  await expect(cards.nth(0)).toContainText("The snow surface now, 9 pm");
  await expect(cards.nth(0)).toContainText("Ice on 6 of 8 slope directions");
  await expect(cards.nth(0)).toContainText("Slopes facing every direction but north and northeast (all but N, NE).");
  await expect(cards.nth(0)).toContainText("Ice: a refrozen melt crust with little or no new snow on it.");
  await expect(cards.nth(1)).toContainText("Soft or wet on 4 of 4 slope directions");
  await expect(cards.nth(3)).toContainText("Wet snow: watch");
  await expect(cards.nth(3)).toContainText("On slopes facing east, southeast, south, southwest and west (E, SE, S, SW, W).");
  await expect(cards.nth(3)).toContainText("New snow, wind-drifted snow and buried weak layer: none noted.");
  const sunny = await cards.nth(1).textContent();
  await page.locator(".bands button").first().click();
  await expect(page.locator("#short")).toContainText("Lower slopes (7,500 to 8,500 ft). Change the height above.");
  await expect(cards.nth(1)).not.toHaveText(sunny);
});

test("the short version's thaw hours are the timeline's own", async ({ page }) => {
  await open(page);
  // every sun-facing row says wet from 8 am or 9 am, and the card gives that span
  for (const name of ["E", "SE", "S"]) await expect(page.locator("#today .row", { has: page.locator(`[data-key="today:${name}"]`) })).toContainText("Wet from 8 am.");
  await expect(page.locator("#today .row", { has: page.locator('[data-key="today:SW"]') })).toContainText("Wet from 9 am.");
  await expect(page.locator("#short .card").nth(1)).toContainText("Wet from between 8 am and 9 am.");
});

test("the glossary is closed until asked for and defines each surface word", async ({ page }) => {
  await open(page);
  const glossary = page.locator(".gloss");
  await expect(glossary.locator("dl")).toBeHidden();
  await glossary.locator("summary").click();
  await expect(glossary.locator("dt")).toHaveText(["Powder.", "Wind-affected.", "Firm.", "Ice.", "Soft.", "Wet.", "No snow."]);
});

const OPEN = ["surface", "today"];
const SHUT = ["concerns", "next", "past", "map", "steep", "archive"];

test("a first visit finds the surface and today open and the rest closed, each with its line", async ({ page }) => {
  await open(page, { panels: "default" });
  for (const id of OPEN) await expect(page.locator(`#${id}`)).toHaveAttribute("open", "");
  for (const id of SHUT) await expect(page.locator(`#${id}`)).not.toHaveAttribute("open");
  await expect(page.locator("#concerns .take")).toHaveText("New snow, wind-drifted snow, wet snow and buried weak layer: none noted.");
  await expect(page.locator("#next .take")).toHaveText("Wed 9 Dec: Wet snow: watch. Thu 10 Dec to 4 pm: Wet snow: watch.");
  await expect(page.locator("#past .take")).toContainText("of new snow on Tue 1 Dec. Coldest 15°F on");
  await expect(page.locator("#steep .take")).toHaveText("The largest share faces NE, 8,500 to 9,500 ft.");
  await expect(page.locator("#next .rows").first()).toBeHidden();
  await expect(page.locator("#record")).toBeVisible();
  await expect(page.locator("#record")).toContainText("How it has done");
});

test("a panel opens from the keyboard and the browser remembers it", async ({ page }) => {
  await open(page, { panels: "default" });
  await page.locator("#next summary").focus();
  await page.keyboard.press("Enter");
  await expect(page.locator("#next .rows").first()).toBeVisible();
  await page.locator("#today summary").click();
  await expect(page.locator("#today .rows")).toBeHidden();
  await page.reload();
  await expect(page.locator("#next .rows").first()).toBeVisible();
  await expect(page.locator("#today")).not.toHaveAttribute("open");
  // a redraw for another band leaves the panels as they are
  await page.locator(".bands button").first().click();
  await expect(page.locator("#next")).toHaveAttribute("open", "");
  await expect(page.locator("#today")).not.toHaveAttribute("open");
});

test("Open all and Close all do what they say", async ({ page }) => {
  await open(page, { panels: "default" });
  await page.getByRole("button", { name: "Open all" }).click();
  for (const id of [...OPEN, ...SHUT]) await expect(page.locator(`#${id}`)).toHaveAttribute("open", "");
  await page.getByRole("button", { name: "Close all" }).click();
  for (const id of [...OPEN, ...SHUT]) await expect(page.locator(`#${id}`)).not.toHaveAttribute("open");
  await expect(page.locator("#short .card")).toHaveCount(4);
  await page.reload();
  await expect(page.locator("#surface")).not.toHaveAttribute("open");
});

test("a link to a closed panel opens it", async ({ page }) => {
  await open(page, { query: "?peak=baldy#next", panels: "default" });
  await expect(page.locator("#next .rows").first()).toBeVisible();
  await page.locator(".masthead nav").getByRole("link", { name: "Last 14 days" }).click();
  await expect(page.locator("#past .days")).toBeVisible();
  await page.locator("#past summary").click();
  await expect(page.locator("#past .days")).toBeHidden();
  // the same link again: the hash does not change, the panel still opens
  await page.locator(".masthead nav").getByRole("link", { name: "Last 14 days" }).click();
  await expect(page.locator("#past .days")).toBeVisible();
});

test("a zone picked on the surface rose is read beside it, with a way to its levels", async ({ page }) => {
  await open(page, { panels: "default" });
  await expect(page.locator("#zone-brief")).toContainText("Pick a zone on any rose");
  await page.locator('#surface [data-zone="27"]').click();
  const zone = hour.peaks.baldy;
  await expect(page.locator("#zone-brief")).toContainText(`SE, 9,500 to 10,500 ft. Surface: ${["No snow", "Powder", "Wind-affected", "Firm", "Ice", "Soft", "Wet"][zone.surface[27]]}. Snow on the ground: ${(zone.swe_mm[27] / 25.4).toFixed(1)} in of water.`);
  await expect(page.locator("#zone-brief")).toHaveAttribute("aria-live", "polite");
  // a live region speaks only when it is the same node whose words changed
  await page.locator("#zone-brief").evaluate((node) => {
    window.brief = node;
  });
  await page.locator('#surface [data-zone="28"]').click();
  await expect(page.locator("#zone-brief")).toContainText("S, 9,500 to 10,500 ft.");
  expect(await page.evaluate(() => window.brief === document.getElementById("zone-brief"))).toBe(true);
  await page.locator('#surface [data-zone="27"]').click();
  await page.locator("#zone-brief a").click();
  await expect(page.locator("#zone h3")).toBeVisible();
  await expect(page.locator("#zone h3")).toHaveText("SE, 9,500 to 10,500 ft");
});

test("Plan with this sits under the short version, open on a first visit, and decides nothing", async ({ page }) => {
  await open(page, { panels: "default" });
  const plan = page.locator("#plan");
  await expect(plan).toHaveAttribute("open", "");
  expect(await page.evaluate(() => {
    const before = (a, b) => Boolean(document.getElementById(a).compareDocumentPosition(document.getElementById(b)) & Node.DOCUMENT_POSITION_FOLLOWING);
    return before("short", "plan") && before("plan", "surface");
  })).toBe(true);
  await expect(plan).toContainText("This page does not tell you whether to go. That call is yours.");
  await expect(plan.locator("h3")).toHaveText([
    "What to expect, by time of day", "What that means", "Check before you leave", "On the trail, the model is wrong for today if",
  ]);
  const first = await plan.locator(".planblock").first().locator("li").first().textContent();
  await expect(plan.locator(".take")).toHaveText(first);
  await expect(plan.locator(".planblock").first()).toContainText(
    "8 am to 5 pm: wet on slopes facing east, southeast, south, southwest and west (E, SE, S, SW, W), ice, firm or wind-affected on the other steep slopes.");
  await expect(plan.locator(".planblock").first()).toContainText("Air at this height:");
  await expect(plan).toContainText("Ice. A slip on ice is hard to stop.");
  await expect(plan).toContainText("Wet snow: watch on slopes facing east, southeast, south, southwest and west (E, SE, S, SW, W).");
  await expect(plan.getByRole("link", { name: "So Cal Snow Avalanche Center" })).toHaveAttribute("href", "https://socalsnow.org");
  await expect(plan).toContainText("This page's newest hour ended 9 pm, 20 minutes ago.");
  await expect(plan).toContainText("cracks shoot out from your steps");
  await expect(page.locator(".masthead nav").getByRole("link", { name: "Plan", exact: true })).toHaveAttribute("href", "#plan");
});

test("the plan follows the picked band", async ({ page }) => {
  await open(page);
  const expectBlock = page.locator("#plan .planblock").first();
  const upper = await expectBlock.textContent();
  await page.locator(".bands button").first().click();
  await expect(expectBlock).not.toHaveText(upper);
});

test("a panel closed by hand stays closed when the page is drawn again", async ({ page }) => {
  await open(page, { panels: "default", ticking: true });
  await page.locator(".masthead nav").getByRole("link", { name: "Next days" }).click();
  await expect(page.locator("#next")).toHaveAttribute("open", "");
  await page.locator("#next > summary").click();
  await expect(page.locator("#next")).not.toHaveAttribute("open");
  // the ten-minute refresh draws everything again, with the hash still in the address
  const again = page.waitForResponse((response) => response.url().endsWith("out/baldy/latest.json"));
  await page.clock.runFor("10:00");
  await again;
  await expect(page.locator(".sub")).toContainText("30 minutes ago");
  await expect(page.locator("#next")).not.toHaveAttribute("open");
});

test("with motion on, each day's snow stays inside its own column", async ({ page }) => {
  await open(page);
  await page.emulateMedia({ reducedMotion: "no-preference" });
  const col = page.locator("#past li.dcol").first();
  const [outer, inner] = [await col.boundingBox(), await col.locator(".snow").boundingBox()];
  expect(inner.y).toBeGreaterThanOrEqual(outer.y);
  expect(inner.y + inner.height).toBeLessThanOrEqual(outer.y + outer.height + 1);
});

test("the last 14 days are bars first, with the table behind a button the browser remembers", async ({ page }) => {
  await open(page, { panels: "default" });
  await page.locator("#past summary").click();
  const strip = page.getByRole("region", { name: "Last 14 days at this band, as bars" });
  await expect(strip.locator("li.dcol")).toHaveCount(14);
  const storm = strip.locator("li[data-day='2026-12-01']");
  await expect(storm).toContainText("New snow: 51.4 in");
  await expect(storm).toContainText("Warmest / coldest, \u00b0F: 32\u00b0 / 22\u00b0");
  await expect(storm).toContainText("Strongest ridge wind, mph from: 50 S");
  await expect(page.locator("#past table")).toBeHidden();
  const button = page.getByRole("button", { name: "Show as table" });
  await expect(button).toHaveAttribute("aria-expanded", "false");
  await button.click();
  await expect(button).toHaveAttribute("aria-expanded", "true");
  await expect(page.locator("#past td[data-day='2026-12-01'][data-row='rain']")).toBeVisible();
  // the open panel and the shown table both come back
  await page.reload();
  await expect(page.locator("#past table")).toBeVisible();
});

test("each glossary word is set off from its meaning by a space", async ({ page }) => {
  await open(page);
  await expect(page.locator("#short .gloss dl")).toContainText("Powder. Dry new snow from a recent snowfall.");
});

test("the short version opens on how much snow there is, for sun and shade", async ({ page }) => {
  await open(page);
  const depth = page.locator("#short .depth");
  await expect(depth.locator("h3")).toHaveText("How much snow now, 9 pm");
  await expect(depth.locator("dt")).toHaveText(["Slopes the sun reaches", "Slopes in shade"]);
  for (const amount of await depth.locator("dd").allTextContents()) expect(amount).toMatch(/^(none|a trace at most|none to about [\d.]+ (in|ft)|about [\d.]+( in)?( to [\d.]+)? (in|ft))$/);
  await expect(depth).toContainText("A rough range worked out from the snow water in the model.");
  const upper = await depth.locator("dl").textContent();
  await page.locator(".bands button").first().click();
  await expect(depth.locator("dl")).not.toHaveText(upper);
});
