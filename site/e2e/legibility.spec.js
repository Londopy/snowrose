import { expect, test } from "@playwright/test";

import { open } from "./serve.js";

// how a fill reads in greyscale: its shapes, and each colour's lightness to a tenth
function readings(page, ids) {
  return page.evaluate((list) => list.map((id) => {
    const lightness = (color) => {
      const [r, g, b] = color.match(/[\d.]+/g).slice(0, 3).map((v) => {
        const c = Number(v) / 255;
        return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
      });
      return (0.2126 * r + 0.7152 * g + 0.0722 * b).toFixed(1);
    };
    return [...document.getElementById(id).children].filter((el) => getComputedStyle(el).display !== "none").map((el) => {
      const style = getComputedStyle(el);
      const paint = el.tagName === "line" ? style.stroke : style.fill;
      return `${el.tagName}:${lightness(paint)}:${el.parentNode.getAttribute("patternTransform") ?? ""}`;
    }).join("|");
  }), ids);
}

const SETS = {
  surface: ["p-s0", "p-s1", "p-s2", "p-s3", "p-s4", "p-s5", "p-s6", "p-flat"],
  levels: ["p-l0", "p-l1", "p-l2", "p-l3", "p-flat"],
  steep: ["p-flat", "p-t1", "p-t2", "p-t3", "p-t4"],
};

for (const scheme of ["light", "dark"]) {
  test(`every fill in a key can be told apart without colour, ${scheme}`, async ({ page }) => {
    await page.emulateMedia({ colorScheme: scheme });
    await open(page);
    await expect(page.locator("h1")).toBeVisible();
    await page.getByRole("button", { name: "Patterns" }).click();
    for (const [name, ids] of Object.entries(SETS)) {
      const seen = await readings(page, ids);
      expect(new Set(seen).size, `${name}: ${seen.join(" / ")}`).toBe(ids.length);
    }
  });
}

test("faces are flat colour on a first visit, and the forecast hours keep their hatch", async ({ page }) => {
  await open(page);
  await expect(page.getByRole("button", { name: "Patterns" })).toHaveAttribute("aria-pressed", "false");
  const shown = (id) => page.evaluate((key) => [...document.getElementById(key).children]
    .filter((el) => getComputedStyle(el).display !== "none").map((el) => el.tagName).join(), id);
  expect(await shown("p-l2")).toBe("rect");
  expect(await shown("p-fc")).toBe("rect,line");
});

test("the Patterns button brings the marks back and the browser remembers it", async ({ page }) => {
  await open(page);
  const button = page.getByRole("button", { name: "Patterns" });
  await button.click();
  await expect(button).toHaveAttribute("aria-pressed", "true");
  await expect(page.locator("#p-l2 line")).toHaveCSS("display", "inline");
  await page.reload();
  await expect(page.getByRole("button", { name: "Patterns" })).toHaveAttribute("aria-pressed", "true");
  await expect(page.locator("#p-l2 line")).toHaveCSS("display", "inline");
});

test("a reader who asked for more contrast starts with patterns on", async ({ page }) => {
  await page.emulateMedia({ contrast: "more" });
  await open(page);
  await expect(page.getByRole("button", { name: "Patterns" })).toHaveAttribute("aria-pressed", "true");
  await expect(page.locator("#p-s2 line")).toHaveCSS("display", "inline");
});

test("the concerns key names ground that is not steep", async ({ page }) => {
  await open(page);
  await expect(page.locator("#concerns .keys .legend").first()).toContainText("No steep ground");
});

test("on a phone the peak tabs keep to one row with the chosen one in view", async ({ page }, info) => {
  test.skip(info.project.name !== "phone");
  await open(page, { query: "?peak=timber" });
  const tabs = page.locator("#peaks a");
  await expect(tabs).toHaveCount(7);
  const tops = await tabs.evaluateAll((list) => list.map((a) => a.offsetTop));
  expect(new Set(tops).size).toBe(1);
  const chosen = await page.locator("#peaks a[aria-current]").boundingBox();
  expect(chosen.x).toBeGreaterThanOrEqual(0);
  expect(chosen.x + chosen.width).toBeLessThanOrEqual(390);
  const sections = await page.locator(".masthead nav a").evaluateAll((list) => list.map((a) => a.offsetTop));
  expect(new Set(sections).size).toBe(1);
});

test("on a phone the 14-day table says the earlier days are to the left", async ({ page }, info) => {
  test.skip(info.project.name !== "phone");
  await open(page);
  await expect(page.locator("#past")).toContainText("Earlier days are to the left.");
});
