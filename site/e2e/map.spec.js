import { expect, test } from "@playwright/test";

import { fixture, open, png } from "./serve.js";

const hour = fixture("out/baldy/latest.json");
const SURFACE = ["No snow", "Powder", "Wind-affected", "Firm", "Ice", "Soft", "Wet"];
// south-east, 8,500 to 9,500 ft: band 2, aspect 3
const ZONE = 2 * 8 + 3;
const judged = png(64, [38, ZONE + 1, 0]);
const unjudged = png(64, [22, 0, 0]);

function watchCode(page) {
  const asked = [];
  page.on("request", (request) => {
    if (/maplibre|\/map\.js/.test(request.url())) asked.push(request.url());
  });
  return asked;
}

async function showPeakMap(page, options = {}) {
  const problems = await open(page, { terrain: judged, ...options });
  await page.locator("#map").scrollIntoViewIfNeeded();
  return problems;
}

const frame = (page) => page.locator("#map .map-frame");
const drawn = (page) => expect(frame(page)).toHaveAttribute("data-pictures", /[1-9]/);

async function tapMiddle(page) {
  // a pointer position is within the window, so the map has to be in it
  await frame(page).scrollIntoViewIfNeeded();
  const box = await frame(page).boundingBox();
  await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2 + 30);
}

test("the overview's areas are on the page before the map's code is asked for", async ({ page }) => {
  let listed = null;
  await page.route(/\/src\/map\.js/, async (route) => {
    listed ??= await page.locator("#areas > li").count();
    await route.continue();
  });
  const asked = watchCode(page);
  const problems = await open(page, { query: "", terrain: judged });
  await expect(page.locator("#areas .stats").first()).toBeVisible();
  await page.locator("#map").scrollIntoViewIfNeeded();
  await expect(page.locator("#map canvas")).toBeVisible();
  expect(listed).toBe(7);
  expect(asked.length).toBeGreaterThan(0);
  await expect(page.locator("#map .pin")).toHaveCount(34);
  // far out a peak is a dot with its name hidden, and still a link with a name
  await expect(page.locator("#map").getByRole("link", { name: "San Jacinto Peak" })).toHaveAttribute("href", "?peak=san_jacinto");
  await expect(page.locator("#map")).toContainText("Shaded relief: USGS The National Map");
  expect(problems).toEqual([]);
});

test("a peak page asks for no map code until the map panel is open and in view", async ({ page }) => {
  const asked = watchCode(page);
  const problems = await open(page, { terrain: judged, panels: "default" });
  await page.locator("#map summary").scrollIntoViewIfNeeded();
  await expect(page.locator("#map summary")).toBeInViewport();
  expect(asked).toEqual([]);
  await page.locator("#map summary").click();
  await expect(page.getByRole("button", { name: "Show the map" })).toHaveCount(0);
  await drawn(page);
  expect(asked.length).toBeGreaterThan(0);
  await expect(page.locator('#map .pin[aria-current="page"]')).toHaveText("Mt. Baldy (San Antonio)");
  expect(problems).toEqual([]);
});

test("tapping the ground reads its zone, slope and state in one sentence", async ({ page }) => {
  await showPeakMap(page);
  await drawn(page);
  await tapMiddle(page);
  await expect(page.locator("#map .map-read")).toHaveText("SE, 8,500 to 9,500 ft, 38 degrees.");
  await expect(page.locator("#map")).toContainText("Only ground within 2 km of a summit is shaded. There, no shading means under 25 degrees.");
  await page.getByRole("button", { name: "Surface", exact: true }).click();
  await tapMiddle(page);
  await expect(page.locator("#map .map-read")).toHaveText(`SE, 8,500 to 9,500 ft, 38 degrees: ${SURFACE[hour.peaks.baldy.surface[ZONE]]}.`);
  await expect(page.locator("#map")).toContainText("Ground with no shading is outside the model, not clear of hazard.");
  await page.getByRole("button", { name: "Wet snow", exact: true }).click();
  await tapMiddle(page);
  await expect(page.locator("#map .map-read")).toHaveText(/^SE, 8,500 to 9,500 ft, 38 degrees: (none noted|watch|elevated|strong signal)\.$/);
});

test("ground outside the zones says the model does not judge it", async ({ page }) => {
  await showPeakMap(page, { terrain: unjudged });
  await drawn(page);
  await page.getByRole("button", { name: "Surface", exact: true }).click();
  await tapMiddle(page);
  await expect(page.locator("#map .map-read")).toHaveText("22 degrees. The model does not judge this ground.");
});

test("a peak on the map is a link to its page", async ({ page }) => {
  await showPeakMap(page);
  await drawn(page);
  await page.locator('#map .pin[href="?peak=harwood"]').click();
  await expect(page.locator("h1")).toHaveText("Mt. Harwood");
  await expect(page.locator('#map .pin[aria-current="page"]')).toHaveText("Mt. Harwood");
  await expect(page.locator("#map canvas")).toBeVisible();
});

test("a browser without WebGL is told so and keeps every link", async ({ page }) => {
  await page.addInitScript(() => {
    const real = HTMLCanvasElement.prototype.getContext;
    HTMLCanvasElement.prototype.getContext = function getContext(kind, ...rest) {
      return /webgl/.test(kind) ? null : real.call(this, kind, ...rest);
    };
  });
  await showPeakMap(page);
  await expect(page.locator("#map")).toContainText("This browser cannot draw the map.");
  await page.getByRole("link", { name: "Mt. Harwood" }).click();
  await expect(page.locator("h1")).toHaveText("Mt. Harwood");
});

test("relief that cannot be loaded is said, and the slopes are still drawn", async ({ page }) => {
  await showPeakMap(page, { relief: 500 });
  await drawn(page);
  await expect(page.locator("#map")).toContainText("The shaded relief under the map could not be loaded.");
});

test("one finger on the map scrolls the page and leaves the map where it was", async ({ page, isMobile }) => {
  test.skip(!isMobile, "touch only");
  await showPeakMap(page);
  await drawn(page);
  await frame(page).scrollIntoViewIfNeeded();
  // both boxes in one look: the page is still coasting when the finger lifts
  const pinAt = () => page.evaluate(() => {
    const pin = document.querySelector('#map .pin[aria-current="page"]').getBoundingClientRect();
    const box = document.querySelector("#map .map-frame").getBoundingClientRect();
    return [Math.round(pin.x - box.x), Math.round(pin.y - box.y)];
  });
  const before = await pinAt();
  const from = await page.evaluate(() => window.scrollY);
  const box = await frame(page).boundingBox();
  const cdp = await page.context().newCDPSession(page);
  const [x, y] = [box.x + box.width / 2, box.y + 150];
  await cdp.send("Input.dispatchTouchEvent", { type: "touchStart", touchPoints: [{ x, y }] });
  for (let i = 1; i <= 10; i++) await cdp.send("Input.dispatchTouchEvent", { type: "touchMove", touchPoints: [{ x, y: y + i * 20 }] });
  await cdp.send("Input.dispatchTouchEvent", { type: "touchEnd", touchPoints: [] });
  // the finger moves down, so the page goes back up; a map that took the drag would pan instead
  await expect.poll(() => page.evaluate(() => window.scrollY)).toBeLessThan(from - 100);
  // a map that took the drag would have carried its peak 200 px down the frame
  const after = await pinAt();
  expect(Math.abs(after[0] - before[0]) + Math.abs(after[1] - before[1])).toBeLessThan(4);
});

test("where pictures overlap, a tap reads the one drawn on top and names its peak", async ({ page }) => {
  // Baldy's own picture judges nothing here; its neighbours' do
  await showPeakMap(page, { terrain: (slug) => (slug === "baldy" ? unjudged : judged) });
  await expect(frame(page)).toHaveAttribute("data-pictures", /[3-9]/);
  await page.getByRole("button", { name: "Surface", exact: true }).click();
  await tapMiddle(page);
  await expect(page.locator("#map .map-read")).toHaveText(/^(Mt\. Harwood|Dawson Peak|Pine Mountain): SE, 8,500 to 9,500 ft, 38 degrees: \w[\w -]*\.$/);
});

test("the slopes are drawn while the relief is still on its way", async ({ page }) => {
  await showPeakMap(page, { relief: "never" });
  await drawn(page);
  await expect(page.locator('#map .pin[aria-current="page"] span')).toBeVisible();
});

test("an hour that cannot be loaded with the map open breaks nothing", async ({ page }) => {
  const problems = await showPeakMap(page);
  await drawn(page);
  await page.getByRole("button", { name: "Wet snow", exact: true }).click();
  await page.evaluate(() => {
    history.pushState(null, "", "?peak=baldy&at=2026-11-01T00:00Z");
    window.dispatchEvent(new Event("popstate"));
  });
  await expect(page.getByRole("alert")).toBeVisible();
  await page.waitForTimeout(500);
  expect(problems.filter((line) => !/404|failed: /.test(line))).toEqual([]);
});

test("pressing a peak's pin does not read the ground under it", async ({ page }) => {
  await showPeakMap(page);
  await drawn(page);
  await page.evaluate(() => {
    window.readings = [];
    const said = document.querySelector("#map .map-read");
    new MutationObserver(() => window.readings.push(said.textContent)).observe(said, { childList: true, characterData: true, subtree: true });
  });
  await page.locator('#map .pin[href="?peak=harwood"]').click();
  await expect(page.locator("h1")).toHaveText("Mt. Harwood");
  expect((await page.evaluate(() => window.readings)).filter((text) => /degrees/.test(text))).toEqual([]);
});

test("the map's name follows the peak on the page", async ({ page }) => {
  await showPeakMap(page);
  await drawn(page);
  await expect(page.locator("#map canvas")).toHaveAttribute("aria-label", "Map of the ground around Mt. Baldy (San Antonio)");
  await page.locator('#map .pin[href="?peak=harwood"]').click();
  await expect(page.locator("#map canvas")).toHaveAttribute("aria-label", "Map of the ground around Mt. Harwood");
});

test("a map that loads on its own does not take the keyboard", async ({ page }) => {
  await open(page, { terrain: judged });
  await page.locator("#map").scrollIntoViewIfNeeded();
  await drawn(page);
  await expect(page.getByRole("button", { name: "Slope", exact: true })).not.toBeFocused();
});

test("the shading in use is the pressed button, and the ground is redrawn in it", async ({ page }) => {
  await showPeakMap(page);
  await drawn(page);
  await frame(page).scrollIntoViewIfNeeded();
  const box = await frame(page).boundingBox();
  const clip = { x: box.x + box.width / 2 - 10, y: box.y + box.height / 2 + 20, width: 20, height: 20 };
  await expect(page.getByRole("button", { name: "Slope", exact: true })).toHaveAttribute("aria-pressed", "true");
  const slope = await page.screenshot({ clip });
  await page.getByRole("button", { name: "Surface", exact: true }).click();
  await expect(page.getByRole("button", { name: "Surface", exact: true })).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByRole("button", { name: "Slope", exact: true })).toHaveAttribute("aria-pressed", "false");
  await expect.poll(async () => (await page.screenshot({ clip })).equals(slope)).toBe(false);
});

test("the overview without WebGL does not tell the reader to zoom", async ({ page }) => {
  await page.addInitScript(() => {
    const real = HTMLCanvasElement.prototype.getContext;
    HTMLCanvasElement.prototype.getContext = function getContext(kind, ...rest) {
      return /webgl/.test(kind) ? null : real.call(this, kind, ...rest);
    };
  });
  await open(page, { query: "", terrain: judged });
  await page.locator("#map").scrollIntoViewIfNeeded();
  await expect(page.locator("#map")).toContainText("This browser cannot draw the map.");
  await expect(page.locator("#map")).not.toContainText("Zoom in");
});

test("a slope picture that cannot be had is named and asked for once", async ({ page }) => {
  let asked = 0;
  await open(page, { terrain: judged });
  await page.route("**/terrain/harwood.png", (route) => {
    asked += 1;
    return route.fulfill({ status: 404, body: "" });
  });
  await page.locator("#map").scrollIntoViewIfNeeded();
  await drawn(page);
  await expect(page.locator("#map")).toContainText("The slope picture for Mt. Harwood could not be loaded.");
  await page.getByRole("button", { name: "Zoom in" }).click();
  await page.waitForTimeout(800);
  await page.getByRole("button", { name: "Zoom out" }).click();
  await page.waitForTimeout(800);
  // a point on the screen is asked about below, so the map has to be on it
  await frame(page).evaluate((node) => node.scrollIntoView({ block: "center", behavior: "instant" }));
  expect(asked).toBe(1);
});

test("the map's own hints are plain text", async ({ page }) => {
  // the hint for a Mac is the one that names a key
  await page.addInitScript(() => {
    Object.defineProperty(navigator, "userAgent", { get: () => "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36" });
    Object.defineProperty(navigator, "platform", { get: () => "MacIntel" });
  });
  await showPeakMap(page);
  await drawn(page);
  const hints = await page.locator("#map .maplibregl-cooperative-gesture-screen").innerText();
  expect(hints).toMatch(/\S/);
  expect(/^[\x20-\x7e\s]*$/.test(hints)).toBe(true);
});

test("a pin on the overview opens its peak's page", async ({ page }) => {
  await open(page, { query: "", terrain: judged });
  await page.locator("#map").scrollIntoViewIfNeeded();
  await page.locator("#map").getByRole("link", { name: "Mt. Harwood" }).focus();
  await page.keyboard.press("Enter");
  await expect(page.locator("h1")).toHaveText("Mt. Harwood");
});

test("Try again on the overview puts the keyboard in the map", async ({ page }) => {
  let seen = 0;
  await page.route(/\/src\/map\.js/, (route) => (seen++ === 0 ? route.abort("failed") : route.continue()));
  await open(page, { query: "", terrain: judged });
  await page.locator("#map").scrollIntoViewIfNeeded();
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(page.locator("#map canvas")).toBeFocused();
});

test("the overview's map opening by itself leaves the keyboard where it was", async ({ page }) => {
  await open(page, { query: "", terrain: judged });
  await page.locator("#map").scrollIntoViewIfNeeded();
  await expect(page.locator("#map canvas")).toBeVisible();
  await page.waitForTimeout(300);
  expect(await page.evaluate(() => document.activeElement === document.body)).toBe(true);
});

test("a slope picture lost to a dropped connection is asked for again", async ({ page }) => {
  let asked = 0;
  await open(page, { terrain: judged });
  await page.route("**/terrain/harwood.png", (route) => {
    asked += 1;
    return asked === 1 ? route.abort("failed") : route.fulfill({ body: judged, contentType: "image/png" });
  });
  await page.locator("#map").scrollIntoViewIfNeeded();
  await expect(page.locator("#map")).toContainText("The slope picture for Mt. Harwood could not be loaded.");
  await page.getByRole("button", { name: "Zoom out" }).click();
  await expect.poll(() => asked).toBe(2);
  await expect(page.locator("#map")).not.toContainText("could not be loaded");
});

test("a neighbour's sign with the keyboard on it is drawn on top", async ({ page }) => {
  await showPeakMap(page);
  await drawn(page);
  await page.getByRole("button", { name: "Zoom out" }).click();
  await page.waitForTimeout(800);
  // a point on the screen is asked about below, so the map has to be on it
  await frame(page).evaluate((node) => node.scrollIntoView({ block: "center", behavior: "instant" }));
  await page.locator('#map .pin[aria-current="page"]').focus();
  await page.keyboard.press("Tab");
  const harwood = page.locator('#map .pin[href="?peak=harwood"]');
  await expect(harwood).toBeFocused();
  const covered = await harwood.evaluate((pin) => {
    const name = pin.querySelector("span");
    const box = name.getBoundingClientRect();
    return [0.03, 0.25, 0.5, 0.75, 0.97].filter((part) => document.elementFromPoint(box.x + box.width * part, box.y + box.height / 2) !== name).length;
  });
  expect(covered).toBe(0);
});

test("the page's own peak keeps its name on top where the signs overlap", async ({ page }) => {
  await showPeakMap(page);
  await drawn(page);
  await page.getByRole("button", { name: "Zoom out" }).click();
  await page.waitForTimeout(800);
  // a point on the screen is asked about below, so the map has to be on it
  await frame(page).evaluate((node) => node.scrollIntoView({ block: "center", behavior: "instant" }));
  const where = await page.evaluate(() => {
    const own = document.querySelector('#map .pin[aria-current="page"] span').getBoundingClientRect();
    const other = document.querySelector('#map .pin[href="?peak=harwood"] span').getBoundingClientRect();
    const x = [Math.max(own.left, other.left), Math.min(own.right, other.right)];
    const y = [Math.max(own.top, other.top), Math.min(own.bottom, other.bottom)];
    const name = document.querySelector('#map .pin[aria-current="page"] span');
    const middle = [(x[0] + x[1]) / 2, (y[0] + y[1]) / 2];
    return { overlap: [x[1] - x[0], y[1] - y[0]], top: document.elementFromPoint(...middle) === name };
  });
  // the two signs must really overlap for the check to mean anything
  expect(where.overlap[0]).toBeGreaterThan(4);
  expect(where.overlap[1]).toBeGreaterThan(4);
  expect(where.top).toBe(true);
});

test("a reader who moved on while the map's code came keeps their place", async ({ page }) => {
  let release;
  const held = new Promise((resolve) => {
    release = resolve;
  });
  await page.route(/\/src\/map\.js/, async (route) => {
    await held;
    await route.continue();
  });
  await open(page, { terrain: judged });
  await page.locator("#map").scrollIntoViewIfNeeded();
  const elsewhere = page.getByRole("navigation", { name: "Peak" }).getByRole("link").first();
  await elsewhere.focus();
  release();
  await drawn(page);
  await expect(elsewhere).toBeFocused();
});

test("the map can be shaded by estimated snow depth, and a tap reads the range", async ({ page }) => {
  await showPeakMap(page);
  await drawn(page);
  await page.getByRole("button", { name: "Snow depth", exact: true }).click();
  await expect(page.getByRole("button", { name: "Snow depth", exact: true })).toHaveAttribute("aria-pressed", "true");
  await expect(page.locator("#map")).toContainText("Under 6 in");
  await expect(page.locator("#map")).toContainText("A rough range worked out from the snow water in the model.");
  await tapMiddle(page);
  await expect(page.locator("#map .map-read")).toHaveText(/^SE, 8,500 to 9,500 ft, 38 degrees: snow depth (none|a trace at most|about [\d.]+( in)?( to [\d.]+)? (in|ft))\.$/);
});
