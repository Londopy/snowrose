import { expect, test } from "@playwright/test";

import { fixture, open } from "./serve.js";

const DATA = "https://raw.githubusercontent.com/Londopy/snowrose/data/";
const NOTICE = "Experimental model run. Not validated against field observations. Not an avalanche forecast.";
const CANNOT_SEE = "The model cannot see cornices, gully cross-loading, rockfall or when cloud arrives.";

test("a run seven hours old greys the page and says how old it is", async ({ page }) => {
  await open(page, { now: "2026-12-09T12:10:00Z" });
  await expect(page.locator("#app")).toHaveAttribute("data-stale", "");
  await expect(page.getByRole("status")).toContainText("The newest model hour ended 7 hours ago. The run may have stopped; read everything below as old.");
  await expect(page.locator("#today h2")).toContainText("Wed 9 Dec");
  await expect(page.locator("#today [data-now-slot]").first()).toHaveAttribute("data-now-slot", "4");
  // the marker falls inside the first run; that run's name must not sit under it
  const row = page.locator("#today .row").first();
  const line = await row.locator(".nowline").boundingBox();
  const name = await row.locator(".run .lab").first().boundingBox();
  if (name) expect(name.x >= line.x + line.width || name.x + name.width <= line.x).toBe(true);
  await expect(page.getByRole("note").getByText(CANNOT_SEE)).toBeVisible();
});

test("a run five hours old is not greyed", async ({ page }) => {
  await open(page, { now: "2026-12-09T10:10:00Z" });
  await expect(page.locator("h1")).toBeVisible();
  await expect(page.locator("#app")).not.toHaveAttribute("data-stale");
  await expect(page.locator(".banner")).toHaveCount(0);
});

test("the marker and the age follow the clock while the page stays open", async ({ page }) => {
  await open(page, { ticking: true });
  await expect(page.locator(".sub")).toContainText("20 minutes ago");
  await page.clock.runFor("45:00");
  await expect(page.locator(".sub")).toContainText("1 hour ago");
  await expect(page.locator("#today [data-now-slot]").first()).toHaveAttribute("data-now-slot", "22");
});

test("an archive hour is shown as it was, under a banner that says so", async ({ page }) => {
  const problems = await open(page, { query: "?at=2026-12-05T15:00Z" });
  await expect(page.locator(".banner")).toContainText("Archive: what the model said at 7 am on 5 December.");
  await expect(page.locator("#app")).not.toHaveAttribute("data-stale");
  await expect(page.locator(".sub")).toContainText("Model hour ended 7 am on 5 December.");
  await expect(page.locator(".sub")).not.toContainText("ago");
  await expect(page.locator("#surface h2")).toHaveText("Surface at 7 am");
  const row = page.locator("#today .row").first();
  await expect(page.locator("#today h2")).toContainText("Sat 5 Dec");
  await expect(row.locator("[data-slot]:not([data-state='-'])")).toHaveCount(7);
  await expect(row.locator(".say")).toContainText("No model hours after 7 am.");
  await expect(page.locator("#today .daylevels")).toHaveCount(0);
  await expect(page.locator("#next")).toContainText("No outlook was kept for this hour.");
  await expect(page.locator("#next .day")).toHaveCount(0);
  await expect(page.locator("#past thead th").last()).toContainText("Fri 4 Dec");
  await expect(page.locator("#past td[data-day='2026-11-21']")).toHaveText("no file for this day");
  await expect(page.locator("#record")).not.toContainText("Last run");
  await expect(page.getByText(NOTICE)).toBeVisible();
  const back = page.locator(".banner").getByRole("link", { name: "Back to the newest run" });
  await back.click();
  await expect(page.locator(".banner")).toHaveCount(0);
  await expect(page.locator("#surface h2")).toHaveText("Surface at 9 pm");
  expect(page.url()).not.toContain("at=");
  // the fixture has no day files before 24 November; the browser logs each one asked for and not found
  expect(problems.filter((line) => !line.includes("404"))).toEqual([]);
  expect(problems).toHaveLength(3);
});

test("an archive hour with a kept outlook shows that outlook, dated", async ({ page }) => {
  await open(page, { query: "?at=2026-12-09T05:00Z&peak=harwood" });
  await expect(page.locator(".banner")).toContainText("Archive: what the model said at 9 pm on 8 December.");
  await expect(page.locator("h1")).toHaveText("Mt. Harwood");
  await expect(page.locator("#next")).toContainText("From the outlook made at 9 pm on 8 December.");
  await expect(page.locator("#next .day")).toHaveCount(2);
  await expect(page.locator("#today .row").first().locator("[data-forecast]")).toHaveCount(3);
  await expect(page.locator("#today .daylevels")).toHaveCount(1);
});

test("an archive hour that was never published says so and offers another", async ({ page }) => {
  await open(page, { query: "?at=2026-12-07T03:00Z" });
  await expect(page.getByRole("heading", { name: "Nothing was published for that hour." })).toBeVisible();
  await expect(page.locator(".state")).toContainText("7 pm on 6 December");
  await expect(page.getByText(NOTICE)).toBeVisible();
  await expect(page.getByRole("link", { name: "Back to the newest run" })).toBeVisible();
  await page.getByLabel("Date").fill("2026-12-05");
  await page.getByLabel("Hour ending").selectOption({ label: "7 am" });
  await page.getByRole("button", { name: "Show that hour" }).click();
  await expect(page.locator(".banner")).toContainText("Archive: what the model said at 7 am on 5 December.");
  expect(new URL(page.url()).searchParams.get("at")).toBe("2026-12-05T15:00Z");
});

test("the archive picker runs from the season's start to the newest hour", async ({ page }) => {
  await open(page);
  const date = page.locator("#archive").getByLabel("Date");
  await expect(date).toHaveAttribute("min", "2026-10-31");
  await expect(date).toHaveAttribute("max", "2026-12-08");
  await expect(date).toHaveValue("2026-12-08");
  await expect(page.locator("#archive").getByLabel("Hour ending")).toHaveValue("21");
});

test("an address that names no hour shows the newest run", async ({ page }) => {
  await open(page, { query: "?peak=baldy&at=yesterday" });
  await expect(page.locator("#surface h2")).toHaveText("Surface at 9 pm");
  await expect(page.locator(".banner")).toHaveCount(0);
});

test("with no hour file the page says there is no run yet, names the file and can retry", async ({ page }) => {
  await open(page, { replace: { "out/baldy/latest.json": 404 } });
  await expect(page.getByRole("heading", { name: "No model run yet." })).toBeVisible();
  await expect(page.locator(".state")).toContainText("out/baldy/latest.json has not been published.");
  await expect(page.getByText(NOTICE)).toBeVisible();
  await expect(page.getByRole("note").getByText(CANNOT_SEE)).toBeVisible();
  await page.unrouteAll();
  await page.route(`${DATA}**`, (route) => route.fulfill({
    json: fixture(route.request().url().slice(DATA.length)), headers: { "access-control-allow-origin": "*" },
  }));
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(page.locator("h1")).toHaveText("Mt. Baldy (San Antonio)");
  await expect(page.locator(".state")).toHaveCount(0);
});

test("an hour without its outlook says the run is not all published yet", async ({ page }) => {
  await open(page, { replace: { "outlook/baldy/latest.json": 404 } });
  await expect(page.getByRole("heading", { name: "Part of the newest run has not been published yet." })).toBeVisible();
  await expect(page.locator(".state")).toContainText("outlook/baldy/latest.json has not been published.");
  await expect(page.getByRole("button", { name: "Try again" })).toBeVisible();
});

test("a file the server refuses is named in the error", async ({ page }) => {
  await open(page, { replace: { "outlook/baldy/latest.json": 500 } });
  await expect(page.getByRole("heading", { name: "The model run could not be loaded." })).toBeVisible();
  await expect(page.locator(".state")).toContainText("The server would not give outlook/baldy/latest.json.");
  await expect(page.getByRole("button", { name: "Try again" })).toBeVisible();
});

test("the page says it is loading until the files arrive", async ({ page }) => {
  let release;
  const held = new Promise((resolve) => {
    release = resolve;
  });
  await open(page, { hold: held });
  await expect(page.locator(".state")).toHaveText("Loading the newest model run.");
  await expect(page.getByText(NOTICE)).toBeVisible();
  release();
  await expect(page.locator("h1")).toBeVisible();
});

test("an hour file and an outlook an hour apart both show, each with its own time", async ({ page }) => {
  const hour = fixture("out/baldy/latest.json");
  hour.valid = "2026-12-09T06:00Z";
  const problems = await open(page, { now: "2026-12-09T06:20:00Z", replace: { "out/baldy/latest.json": hour } });
  await expect(page.locator("#surface h2")).toHaveText("Surface at 10 pm");
  await expect(page.locator("#concerns h2")).toHaveText("Concerns at 10 pm");
  await expect(page.locator("#today")).toContainText("Forecast hours are from the outlook made at 9 pm on 8 December.");
  await expect(page.locator("#next")).toContainText("From the outlook made at 9 pm on 8 December.");
  expect(problems).toEqual([]);
});

test("with no snow anywhere the rows say so and the notice stays", async ({ page }) => {
  const hour = fixture("out/baldy/latest.json");
  const outlook = fixture("outlook/baldy/latest.json");
  for (const peak of Object.values(hour.peaks)) {
    peak.surface = peak.surface.map(() => 0);
    peak.swe_mm = peak.swe_mm.map(() => 0);
  }
  for (const day of outlook.days) {
    for (const peak of Object.values(day.peaks)) peak.surface = peak.surface.map((s) => s.replace(/\d/g, "0"));
  }
  const problems = await open(page, { replace: { "out/baldy/latest.json": hour, "outlook/baldy/latest.json": outlook } });
  await expect(page.locator("#today .row .say").first()).toHaveText("No snow in the model.");
  await expect(page.locator("#surface .count")).toHaveText("Ice on 0 of 24 zones with steep ground.");
  await expect(page.getByRole("note").getByText(CANNOT_SEE)).toBeVisible();
  expect(problems).toEqual([]);
});

test("nothing moves for a reader who asked for reduced motion", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await open(page, { now: "2026-12-09T12:10:00Z" });
  await page.getByRole("group", { name: "Elevation band", exact: true }).getByRole("button").nth(1).click();
  await page.getByRole("link", { name: "Last 14 days" }).click();
  expect(await page.evaluate(() => document.getAnimations().length)).toBe(0);
  expect(await page.evaluate(() => getComputedStyle(document.documentElement).scrollBehavior)).toBe("auto");
});

test("the states fit a narrow phone", async ({ page }) => {
  for (const query of ["?at=2026-12-05T15:00Z", "?at=2026-12-07T03:00Z"]) {
    await open(page, { query });
    await page.setViewportSize({ width: 320, height: 700 });
    await expect(page.getByRole("link", { name: "Back to the newest run" }).first()).toBeVisible();
    const [scroll, inner] = await page.evaluate(() => [document.documentElement.scrollWidth, window.innerWidth]);
    expect(scroll, query).toBeLessThanOrEqual(inner);
    await page.unrouteAll();
  }
});

test("the minute tick leaves the reader where they were", async ({ page }) => {
  // no smooth scrolling, so the page is not still moving from the clicks when the position is read
  await page.emulateMedia({ reducedMotion: "reduce" });
  await open(page, { ticking: true, query: "?peak=baldy&band=3&aspect=SE" });
  await page.locator(".bands button").nth(1).click();
  await page.locator("#archive input").fill("2026-12-01");
  await page.locator("#archive select").selectOption("7");
  await page.evaluate(() => {
    window.changes = 0;
    new MutationObserver((list) => { window.changes += list.length; })
      .observe(document.getElementById("zone"), { childList: true, subtree: true });
  });
  const before = await page.evaluate(() => {
    window.scrollTo({ top: 2500, behavior: "instant" });
    return window.scrollY;
  });
  await page.clock.runFor("01:01");
  await expect(page.locator(".sub")).toContainText("21 minutes ago");
  expect(await page.evaluate(() => window.scrollY)).toBe(before);
  await expect(page.locator("#archive input")).toHaveValue("2026-12-01");
  await expect(page.locator("#archive select")).toHaveValue("7");
  expect(await page.evaluate(() => window.changes)).toBe(0);
});

test("clearing the zone keeps focus in the readout", async ({ page }) => {
  await open(page, { query: "?peak=baldy&band=3&aspect=SE" });
  await page.getByRole("button", { name: "Clear the zone" }).click();
  expect(await page.evaluate(() => document.activeElement.closest("#zone") !== null)).toBe(true);
});

test("an archive hour that arrives after Back does not replace the newest run", async ({ page }) => {
  let release;
  const gate = new Promise((resolve) => (release = resolve));
  const problems = await open(page, { ticking: true });
  await expect(page.locator(".head .sub")).toContainText("20 minutes ago");
  await page.route("**/out/baldy/2026-12-05/15.json", async (route) => {
    await gate;
    await route.fallback();
  });
  await page.evaluate(() => {
    history.pushState(null, "", "?peak=baldy&at=2026-12-05T15:00Z");
    dispatchEvent(new PopStateEvent("popstate"));
  });
  await page.goBack();
  await expect(page.locator(".head .sub")).toContainText("20 minutes ago");
  release();
  await page.clock.runFor(61_000);
  await expect(page.locator(".head .sub")).toContainText("21 minutes ago");
  await expect(page.locator("#app")).not.toHaveAttribute("data-stale");
  // the archive hour's other files are cut off when the test ends, or have just come back; the fixture has none before 24 November
  expect(problems.filter((problem) => !problem.startsWith("failed: ") && !problem.includes("404"))).toEqual([]);
});

test("an archive hour's short version speaks of that day and stops at its last hour", async ({ page }) => {
  await open(page, { query: "?at=2026-12-05T15:00Z" });
  const cards = page.locator("#short .card");
  await expect(cards.nth(0)).toContainText("The snow surface at 7 am");
  await expect(cards.nth(1)).toContainText("Slopes the sun reaches, on Sat 5 Dec");
  await expect(cards.nth(1)).toContainText("No model hours after 7 am.");
  await expect(page.locator("#short")).not.toContainText("today");
  // the plan speaks of that day too, and offers nothing to check or watch for on a day that is over
  const plan = page.locator("#plan");
  await expect(plan.locator("h3")).toHaveText(["What to expect, by time of day", "What that means"]);
  await expect(plan).toContainText("No model hours after 7 am.");
  await expect(plan).not.toContainText("today");
  // no kept outlook for this hour: the gap is said plainly, and the whole day's weather is not shown under a part day
  await expect(plan).toContainText("Levels for the whole day were not kept for this hour.");
  await expect(plan).not.toContainText("undefined");
  await expect(plan).not.toContainText("Air at this height");
});

test("with no file for today the short version says so and guesses nothing", async ({ page }) => {
  await open(page, { now: "2026-12-12T05:20:00Z" });
  const cards = page.locator("#short .card");
  await expect(cards.nth(0)).toContainText("Newest model hour, 9 pm on Tue 8 Dec");
  await expect(cards.nth(0)).not.toContainText("Right now");
  await expect(cards.nth(1)).toContainText("The newest run does not reach today.");
  await expect(cards.nth(3)).toContainText("The newest run does not reach today.");
  await expect(cards.nth(1).locator(".steps")).toHaveCount(0);
  const plan = page.locator("#plan");
  await expect(plan.locator(".take")).toHaveText("The newest run does not reach today.");
  await expect(plan.locator("h3")).toHaveText(["Check before you leave"]);
  await expect(plan).toContainText("This page's newest hour ended 3 days ago. Read all of it as old.");
});

test("a hash the browser cannot decode does not stop the clock", async ({ page }) => {
  const problems = await open(page, { query: "?peak=baldy#%E0%A4%A", ticking: true });
  await expect(page.locator(".sub")).toContainText("20 minutes ago");
  await page.clock.runFor("01:00");
  await expect(page.locator(".sub")).toContainText("21 minutes ago");
  expect(problems).toEqual([]);
});

test("Got it moves the notice from the top to the foot of the page, where it stays on later visits", async ({ page }) => {
  await open(page);
  const notice = page.locator(".notice");
  await expect(notice).toBeVisible();
  expect(await notice.evaluate((node) => node.nextElementSibling !== null)).toBe(true);
  await notice.getByRole("button", { name: "Got it" }).click();
  await expect(notice.getByRole("button")).toHaveCount(0);
  await expect(notice).toHaveClass(/read/);
  expect(await notice.evaluate((node) => node.nextElementSibling)).toBe(null);
  // the keyboard is left on the page, not dropped with the button
  expect(await page.evaluate(() => document.activeElement.id)).toBe("main");
  await expect(page.getByText(NOTICE)).toBeVisible();
  await expect(notice.getByRole("link", { name: "So Cal Snow Avalanche Center" })).toBeVisible();
  await expect(page.getByRole("note").getByText(CANNOT_SEE)).toBeVisible();
  await page.reload();
  await expect(page.locator(".notice.read")).toBeVisible();
  expect(await page.locator(".notice").evaluate((node) => node.nextElementSibling)).toBe(null);
  await page.goto("/");
  await expect(page.locator(".notice.read")).toContainText(NOTICE);
});

test("the minute tick leaves the keyboard on the plan's forecast link", async ({ page }) => {
  await open(page, { ticking: true });
  const link = page.locator("#plan").getByRole("link", { name: "So Cal Snow Avalanche Center" });
  await link.focus();
  await page.clock.runFor("01:01");
  await expect(link).toBeFocused();
});

test("a week after Got it the notice is back at the top with its button", async ({ page }) => {
  await open(page);
  await page.locator(".notice").getByRole("button", { name: "Got it" }).click();
  await open(page, { now: "2026-12-16T05:00:00Z" });
  await expect(page.locator(".notice.read")).toBeVisible();
  await open(page, { now: "2026-12-16T05:30:00Z" });
  await expect(page.locator(".notice")).not.toHaveClass(/read/);
  await expect(page.locator(".notice").getByRole("button", { name: "Got it" })).toBeVisible();
  expect(await page.locator(".notice").evaluate((node) => node.nextElementSibling !== null)).toBe(true);
});
