import { expect, test } from "@playwright/test";

import { fixture, open } from "./serve.js";

const HOUR = 3600e3;
const outlook = fixture("outlook/baldy/latest.json");

// what the job would have published had the forecast stopped after so many hours
function cut(hours, precip = []) {
  const short = structuredClone(outlook);
  const f = short.forecast;
  short.hours = hours;
  for (const key of ["valid", "cycle", "lead_h"]) f[key] = f[key].slice(0, hours);
  for (const peak of Object.values(f.peaks)) {
    for (const key of Object.keys(peak)) peak[key] = peak[key].slice(0, hours);
    precip.forEach((mm, i) => {
      peak.precip_mm[i] = mm;
      peak.snow_mm[i] = [0, 0, mm, mm, mm];
    });
  }
  const last = Date.parse(f.valid.at(-1));
  short.days = short.days.filter((day) => Date.parse(day.first_valid) <= last);
  for (const day of short.days) {
    const known = Math.min(24, Math.floor((last - Date.parse(day.first_valid)) / HOUR) + 1);
    for (const peak of Object.values(day.peaks)) peak.surface = peak.surface.map((s) => s.slice(0, known) + "-".repeat(24 - known));
  }
  return short;
}

test("each day of the outlook has its rows, and says where the forecast stops", async ({ page }) => {
  await open(page);
  const days = page.locator("#next .day");
  await expect(days.locator("h3").first()).toHaveText("Wed 9 Dec");
  await expect(days).toHaveCount(2);
  await expect(days.nth(0).locator(".row")).toHaveCount(8);
  await expect(days.nth(0).locator(".row").first().locator(".say")).toHaveText("Ice until about 7 am. Wet from 8 am. Refreezes about 4 pm.");
  await expect(days.nth(1).locator("h3").first()).toHaveText("Thu 10 Dec");
  await expect(days.nth(1).locator(".row").nth(2).locator(".say")).toContainText("No model hours after 4 pm.");
  await expect(days.nth(0).locator("[data-now-slot]")).toHaveCount(0);
  await expect(days.nth(0).locator(".levels")).toContainText("Wet snow:");
});

test("a short outlook leaves the rest blank and says so", async ({ page }) => {
  await open(page, { replace: { "outlook/baldy/latest.json": cut(5, [0, 2, 3]) } });
  const days = page.locator("#next .day");
  await expect(days).toHaveCount(2);
  await expect(days.nth(0).locator(".row").first().locator(".say")).toContainText("No model hours after 2 am.");
  await expect(days.nth(1)).toContainText("No outlook this far ahead.");
  await expect(days.nth(1).locator(".row")).toHaveCount(0);
  const chart = page.locator("#next .chart");
  await expect(chart.getByRole("slider")).toHaveAttribute("max", "4");
  await expect(chart.locator(".beyond").first()).toHaveText("No outlook this far ahead.");
  await expect(chart.locator("rect[data-hour]")).toHaveCount(2);
});

test("the forecast is read hour by hour, with how far ahead each was made", async ({ page }) => {
  await open(page);
  const chart = page.locator("#next .chart");
  await expect(chart).toContainText("No precipitation in this outlook.");
  await expect(chart.locator(".mark")).toHaveText("freezing");
  await expect(chart.locator(".stops")).toHaveText("The outlook stops at 4 pm on Thu 10 Dec.");
  const slider = chart.getByRole("slider", { name: "Forecast hour" });
  await slider.focus();
  for (let i = 0; i < 3; i += 1) await page.keyboard.press("ArrowRight");
  const peak = outlook.forecast.peaks.baldy;
  const temp = Math.round((peak.t_c[3][3] * 9) / 5 + 32);
  const wind = Math.round(peak.wind_ms[3] * 2.236936);
  await expect(chart.locator(".readout")).toHaveText(
    `Wed 9 Dec, midnight to 1 am: ${temp}°F at this band, ridge wind ${wind} mph from NE, cloud 0%, no precipitation. Made 5 hours ahead.`);
});

test("the last 14 days are a column each, and a day with no file says so", async ({ page }) => {
  await open(page, { replace: { "days/baldy/2026-11-30.json": 404 } });
  const table = page.locator("#past table");
  await expect(table.locator("thead th")).toHaveCount(14);
  await expect(table.locator("thead th").first()).toContainText("Tue 24 Nov");
  await expect(table.locator("thead th").last()).toContainText("Mon 7 Dec");
  await expect(table.locator("td[data-day='2026-11-30']")).toHaveText("no file for this day");
  await expect(table.locator("td[data-day='2026-12-01'][data-row='snow']")).toHaveText("51.4 in (131 mm of water)");
  await expect(table.locator("td[data-day='2026-12-01'][data-row='rain']")).toHaveText("0.07 in");
  await expect(table.locator("td[data-day='2026-12-06'][data-row='snow']")).toHaveText("none");
  await expect(table.getByRole("rowheader")).toHaveText(
    ["New snow", "Rain", "Snow level", "Coldest", "Warmest", "Ridge wind, mean", "Ridge wind, strongest", "Froze and thawed"]);
});

test("a raised concern on a chosen zone opens to the numbers behind it", async ({ page }) => {
  const hour = fixture("out/baldy/latest.json");
  hour.peaks.baldy.wind[29] = 50;
  const yesterday = fixture("days/baldy/2026-12-07.json").peaks.baldy.weather;
  const today = outlook.days[0].peaks.baldy.weather;
  const top = yesterday.wind_max_ms > today.wind_max_ms ? yesterday : today;
  expect(top.wind_from_deg).toBe(41);
  await open(page, { query: "?peak=baldy&band=3&aspect=SW", replace: { "out/baldy/latest.json": hour } });
  const zone = page.locator("#zone");
  await expect(zone).toContainText("Wind-drifted snow: elevated");
  await expect(zone).toContainText(`Strongest ridge wind, last 2 days: ${Math.round(top.wind_max_ms * 2.236936)} mph`);
  await expect(zone).toContainText("It blew from: NE");
  await expect(zone).toContainText("This aspect: on the lee side");
  await expect(zone.locator("li", { hasText: "Wind-drifted snow" }).locator(".why")).toHaveCount(1);
  await expect(zone.locator("li", { hasText: "New snow" }).locator(".why")).toHaveCount(0);
  await expect(zone).toContainText("Numbers behind a raised level are for Tue 8 Dec, including its forecast hours after 9 pm.");
});

test("on a stale page the numbers behind a level are for the hour's own day", async ({ page }) => {
  const hour = fixture("out/baldy/latest.json");
  hour.peaks.baldy.wind[29] = 50;
  const yesterday = fixture("days/baldy/2026-12-07.json").peaks.baldy.weather;
  const today = outlook.days[0].peaks.baldy.weather;
  const top = yesterday.wind_max_ms > today.wind_max_ms ? yesterday : today;
  await open(page, { query: "?peak=baldy&band=3&aspect=SW", now: "2026-12-10T11:00:00Z", replace: { "out/baldy/latest.json": hour } });
  const zone = page.locator("#zone");
  await expect(zone).toContainText(`Strongest ridge wind, last 2 days: ${Math.round(top.wind_max_ms * 2.236936)} mph`);
  await expect(zone).toContainText("Numbers behind a raised level are for Tue 8 Dec");
});

test("the slider runs under the hours the chart draws", async ({ page }) => {
  for (const hours of [43, 5]) {
    await open(page, { replace: hours === 43 ? {} : { "outlook/baldy/latest.json": cut(hours) } });
    const plot = await page.locator(".chart .plot").first().boundingBox();
    const slider = await page.locator(".chart input").boundingBox();
    const at = (i) => plot.x + ((i + 0.5) / 48) * plot.width;
    const half = 12;
    expect(Math.abs(slider.x + half - at(0)), `${hours} hours, first`).toBeLessThan(3);
    expect(Math.abs(slider.x + slider.width - half - at(hours - 1)), `${hours} hours, last`).toBeLessThan(3);
    await page.unrouteAll();
  }
});

test("the steep-ground rose gives each zone's share of the peak's steep ground", async ({ page }) => {
  await open(page);
  const cells = outlook.peaks.baldy.cells;
  const share = Math.round((cells[17] / cells.reduce((a, b) => a + b)) * 100);
  const zones = page.locator("#steep .rose [data-zone]");
  await expect(zones).toHaveCount(40);
  await expect(zones.nth(17)).toHaveAttribute("aria-label", `NE, 8,500 to 9,500 ft: ${share}% of this peak's steep ground`);
  await expect(zones.nth(0)).toHaveAttribute("aria-label", "N, 6,600 to 7,500 ft: no steep ground");
  await expect(page.locator("#steep")).toContainText("The largest share faces NE, 8,500 to 9,500 ft.");
});

test("the record links both reports and says how the last run went", async ({ page }) => {
  await open(page);
  const record = page.locator("#record");
  await expect(record.getByRole("link", { name: "Read the hindcast report" }))
    .toHaveAttribute("href", "https://github.com/Londopy/snowrose/blob/main/docs/hindcast.md");
  await expect(record.getByRole("link", { name: "Read the snow cover report" }))
    .toHaveAttribute("href", "https://github.com/Londopy/snowrose/blob/main/docs/snowcover.md");
  await expect(record).toContainText("Last run 9:28 pm on 8 December. Newest hour ended 9 pm on 8 December. Outlook 43 hours.");
  await expect(record).not.toContainText("null");
  await expect(record).toContainText("Model: socal_snowpack 204ff71372ec, socal_snow 0.1.0, params b92c093f9cfb, ingest 33d60952fc4a.");
});

test("a run that failed is said in its own words, and a missing status is said too", async ({ page }) => {
  const status = fixture("status.json");
  Object.assign(status.areas.baldy, { error: "HTTPError: 503 Service Unavailable", outlook_h: null });
  await open(page, { replace: { "status.json": status } });
  await expect(page.locator("#record")).toContainText("The last run stopped with an error: HTTPError: 503 Service Unavailable");
  await expect(page.locator("#record")).toContainText("The outlook was not updated.");
  await page.unrouteAll();
  await open(page, { replace: { "status.json": 500 } });
  await expect(page.locator("#record")).toContainText("The run status could not be read.");
});

test("the longer page still fits every width", async ({ page }) => {
  const problems = await open(page);
  await expect(page.locator("#record a").first()).toBeVisible();
  for (const width of [320, 390, 768, 1280]) {
    await page.setViewportSize({ width, height: 800 });
    const [scroll, inner] = await page.evaluate(() => [document.documentElement.scrollWidth, window.innerWidth]);
    expect(scroll, `at ${width} wide`).toBeLessThanOrEqual(inner);
  }
  expect(problems).toEqual([]);
});

function agreeing(percent) {
  const doc = fixture("ensemble/baldy/outlook.json");
  for (const day of doc.days) {
    for (const peak of Object.values(day.peaks)) for (const key of Object.keys(peak)) peak[key] = Array(40).fill(percent);
  }
  return doc;
}

test("a day's levels say how far the runs agree, and never high past a day ahead", async ({ page }) => {
  await open(page, { replace: { "ensemble/baldy/outlook.json": agreeing(100) } });
  const today = page.locator("#today .daylevels li");
  await expect(today).toHaveCount(4);
  for (const item of await today.all()) await expect(item).toContainText("Confidence: high");
  const later = page.locator("#next .daylevels li");
  await expect(later).toHaveCount(8);
  for (const item of await later.all()) await expect(item).toContainText("Confidence: medium");
});

test("a day the runs split on is low", async ({ page }) => {
  await open(page, { replace: { "ensemble/baldy/outlook.json": agreeing(59) } });
  await expect(page.locator("#today .daylevels li").first()).toContainText("Confidence: low");
  await expect(page.locator("#next .daylevels li").first()).toContainText("Confidence: low");
});

test("day agreement for another outlook is not shown", async ({ page }) => {
  await open(page, { replace: { "ensemble/baldy/outlook.json": { ...agreeing(100), issued: "2026-12-09T04:00Z" } } });
  await expect(page.locator("#today .daylevels li")).toHaveCount(4);
  await expect(page.locator("#today")).not.toContainText("Confidence:");
  await expect(page.locator("#next")).not.toContainText("Confidence:");
});

test("an outlook that has not been renewed for hours is low, however the runs agree", async ({ page }) => {
  const issued = "2026-12-08T21:00Z";
  await open(page, {
    replace: {
      "outlook/baldy/latest.json": { ...fixture("outlook/baldy/latest.json"), issued },
      "ensemble/baldy/outlook.json": { ...agreeing(100), issued },
    },
  });
  const today = page.locator("#today .daylevels li");
  await expect(today).toHaveCount(4);
  for (const item of await today.all()) await expect(item).toContainText("Confidence: low");
});

test("a day's confidence is that of the least sure aspect at its level", async ({ page }) => {
  const doc = agreeing(100);
  const wet = outlook.days[0].peaks.baldy.wet;
  const top = Math.max(...wet.slice(24, 32));
  expect(top).toBeGreaterThanOrEqual(20);
  const at = 24 + wet.slice(24, 32).indexOf(top);
  doc.days[0].peaks.baldy.wet[at] = 61;
  await open(page, { query: "?peak=baldy&band=3", replace: { "ensemble/baldy/outlook.json": doc } });
  await expect(page.locator("#today .daylevels li", { hasText: "Wet snow" })).toContainText("Confidence: medium");
  await expect(page.locator("#today .daylevels li", { hasText: "New snow" })).toContainText("Confidence: high");
});
