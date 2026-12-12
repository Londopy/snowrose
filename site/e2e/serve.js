import { existsSync, readFileSync } from "node:fs";
import { crc32, deflateSync } from "node:zlib";
import { fileURLToPath } from "node:url";

const FIXTURES = fileURLToPath(new URL("../fixtures/", import.meta.url));
const DATA = "https://raw.githubusercontent.com/Londopy/snowrose/data/";
const PANELS = ["plan", "surface", "today", "concerns", "next", "past", "map", "steep", "archive"];
const CORS = { "access-control-allow-origin": "*" };

export const fixture = (file) => JSON.parse(readFileSync(FIXTURES + file, "utf8"));

/**
 * Open the page with the data branch answered from site/fixtures and the clock fixed.
 * `replace` maps a file to a status code or to the JSON to answer with instead; with `ticking` the clock runs on from `now`,
 * and no file is answered until `hold` resolves.
 * Every panel starts open and the 14-day table is shown, as a reader who opened them all would find it, unless `panels` is "default".
 * Returns the list of console errors and failed requests seen.
 */
export async function open(page, { query = "?peak=baldy", now = "2026-12-09T05:20:00Z", replace = {}, ticking = false, hold = null, relief = 200, terrain = null, panels = "open" } = {}) {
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
  // the shaded relief is another site's; no test may reach it
  await page.route("https://basemap.nationalmap.gov/**", (route) => {
    // a tile that never arrives: the request is left open
    if (relief === "never") return undefined;
    return relief === 200
      ? route.fulfill({ body: png(1, [200, 200, 200]), contentType: "image/png", headers: CORS })
      : route.fulfill({ status: relief, headers: CORS, body: "" });
  });
  if (terrain) {
    await page.route("**/terrain/*.png", (route) => {
      const slug = route.request().url().match(/terrain\/(.+)\.png/)[1];
      return route.fulfill({ body: typeof terrain === "function" ? terrain(slug) : terrain, contentType: "image/png" });
    });
  }
  if (panels === "open") {
    await page.addInitScript((ids) => {
      if (!localStorage.getItem("snowrose:panels")) localStorage.setItem("snowrose:panels", JSON.stringify(Object.fromEntries(ids.map((id) => [id, true]))));
      if (!localStorage.getItem("snowrose:table")) localStorage.setItem("snowrose:table", "true");
    }, PANELS);
  }
  if (ticking) await page.clock.install({ time: new Date(now) });
  else await page.clock.setFixedTime(new Date(now));
  await page.goto(`/${query}`);
  return problems;
}

function chunk(type, data) {
  const body = Buffer.concat([Buffer.from(type), data]);
  const out = Buffer.alloc(body.length + 8);
  out.writeUInt32BE(data.length, 0);
  body.copy(out, 4);
  out.writeUInt32BE(crc32(body), body.length + 4);
  return out;
}

/** A square PNG of one colour, for a terrain picture whose every pixel is known. */
export function png(size, [r, g, b]) {
  const head = Buffer.alloc(13);
  head.writeUInt32BE(size, 0);
  head.writeUInt32BE(size, 4);
  head.set([8, 2, 0, 0, 0], 8);
  const row = Buffer.concat([Buffer.from([0]), Buffer.from(Array(size).fill([r, g, b]).flat())]);
  return Buffer.concat([
    Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]),
    chunk("IHDR", head), chunk("IDAT", deflateSync(Buffer.concat(Array(size).fill(row)))), chunk("IEND", Buffer.alloc(0)),
  ]);
}
