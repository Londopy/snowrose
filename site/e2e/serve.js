import { existsSync, readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

const FIXTURES = fileURLToPath(new URL("../fixtures/", import.meta.url));
const DATA = "https://raw.githubusercontent.com/Londopy/snowrose/data/";
const CORS = { "access-control-allow-origin": "*" };

export const fixture = (file) => JSON.parse(readFileSync(FIXTURES + file, "utf8"));

/**
 * Open the page with the data branch answered from site/fixtures and the clock fixed.
 * `replace` maps a file to a status code or to the JSON to answer with instead; with `ticking` the clock runs on from `now`,
 * and no file is answered until `hold` resolves.
 * Returns the list of console errors and failed requests seen.
 */
export async function open(page, { query = "?peak=baldy", now = "2026-12-09T05:20:00Z", replace = {}, ticking = false, hold = null } = {}) {
  const problems = [];
  page.on("console", (message) => {
    if (message.type() === "error") problems.push(message.text());
  });
  page.on("pageerror", (error) => problems.push(String(error)));
  page.on("requestfailed", (request) => problems.push(`failed: ${request.url()}`));
  await page.route(`${DATA}**`, async (route) => {
    await hold;
    const file = route.request().url().slice(DATA.length);
    if (file in replace) {
      const answer = replace[file];
      if (typeof answer === "number") return route.fulfill({ status: answer, headers: CORS, body: "" });
      return route.fulfill({ json: answer, headers: CORS });
    }
    if (!existsSync(FIXTURES + file)) return route.fulfill({ status: 404, headers: CORS, body: "" });
    return route.fulfill({ path: FIXTURES + file, contentType: "application/json", headers: CORS });
  });
  if (ticking) await page.clock.install({ time: new Date(now) });
  else await page.clock.setFixedTime(new Date(now));
  await page.goto(`/${query}`);
  return problems;
}
