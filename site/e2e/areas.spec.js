import { expect, test } from "@playwright/test";

import { fixture, open } from "./serve.js";

const DATA = "https://raw.githubusercontent.com/Londopy/snowrose/data/";
const gorgonio = fixture("out/gorgonio/latest.json").peaks.san_gorgonio;

test("a peak in another area loads that area's files", async ({ page }) => {
  const asked = [];
  page.on("request", (request) => {
    if (request.url().startsWith(DATA)) asked.push(request.url().slice(DATA.length));
  });
  const problems = await open(page, { query: "?peak=san_gorgonio" });
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("San Gorgonio Mountain");
  await expect(page.locator(".top .brand")).toContainText("San Gorgonio Wilderness");
  await expect(page.locator("#past table")).toBeVisible();
  expect(asked.filter((file) => file.includes("/baldy/"))).toEqual([]);
  expect(asked).toContain("out/gorgonio/latest.json");
  expect(problems).toEqual([]);
});

test("the peak tabs are the area's own peaks", async ({ page }) => {
  await open(page, { query: "?peak=grinnell" });
  const tabs = page.getByRole("navigation", { name: "Peak" }).getByRole("link");
  await expect(tabs).toHaveText(["San Gorgonio Mountain", "Grinnell Mountain"]);
  await tabs.first().click();
  await expect(page).toHaveURL(/peak=san_gorgonio/);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("San Gorgonio Mountain");
});

test("Back returns to the first area's numbers", async ({ page }) => {
  await open(page, { query: "?peak=baldy" });
  const count = await page.locator("#surface .count").textContent();
  await page.getByRole("link", { name: "All areas" }).click();
  await page.getByRole("link", { name: "San Gorgonio Mountain" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("San Gorgonio Mountain");
  await page.goBack();
  // the second step back must start from the overview, not race the first
  await expect(page).not.toHaveURL(/peak=/);
  await page.goBack();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Mt. Baldy (San Antonio)");
  await expect(page.locator(".top .brand")).toContainText("Baldy area");
  await expect(page.locator("#surface .count")).toHaveText(count);
});

test("the band above 10,500 ft is drawn and can be picked", async ({ page }) => {
  await open(page, { query: "?peak=san_gorgonio" });
  const bands = page.getByRole("group", { name: "Elevation band", exact: true }).getByRole("button");
  await expect(bands.last()).toHaveText("10,500 to 11,500 ft");
  await expect(bands.last()).toHaveAttribute("aria-pressed", "true");
  const steep = gorgonio.has_terrain.findIndex((cells, z) => z >= 32 && cells);
  const zone = page.locator(`#surface .rose [data-zone="${steep}"]`);
  await expect(zone).not.toHaveAttribute("aria-label", /no steep ground/);
  await zone.click();
  await expect(page).toHaveURL(/band=4&aspect=/);
  await expect(page.locator("#zone h3")).toContainText("10,500 to 11,500 ft");
});

test("an area with one peak has no peak tabs", async ({ page }) => {
  await open(page, { query: "?peak=sugarloaf" });
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Sugarloaf Mountain");
  await expect(page.locator("#peaks")).toBeHidden();
  await expect(page.locator("#peaks a")).toHaveCount(0);
});

test("an area with hours but no outlook yet says part of the run is not published", async ({ page }) => {
  await open(page, { query: "?peak=san_gorgonio", replace: { "outlook/gorgonio/latest.json": 404 } });
  await expect(page.getByRole("heading", { name: "Part of the newest run has not been published yet." })).toBeVisible();
  await expect(page.locator(".state")).toContainText("outlook/gorgonio/latest.json has not been published.");
  await expect(page.locator(".top .brand")).toContainText("San Gorgonio Wilderness");
});

test("a second area fits every width", async ({ page }) => {
  await open(page, { query: "?peak=san_gorgonio" });
  await expect(page.locator("#today .row")).toHaveCount(8);
  for (const width of [320, 390, 768, 1280]) {
    await page.setViewportSize({ width, height: 800 });
    const [scroll, inner] = await page.evaluate(() => [document.documentElement.scrollWidth, window.innerWidth]);
    expect(scroll, `at ${width} wide`).toBeLessThanOrEqual(inner);
  }
});
