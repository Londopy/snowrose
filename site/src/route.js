import areas from "./areas.json" with { type: "json" };

const AT = /^\d{4}-\d{2}-\d{2}T\d{2}:00Z$/;
// links from before there was an overview carried no peak
const FIRST = areas[0].peaks[0].slug;
const AREA_OF = new Map(areas.flatMap(({ area, peaks }) => peaks.map((peak) => [peak.slug, area])));

/** The area a peak belongs to, or null. A peak's slug is its own across all areas. */
export const areaOf = (slug) => AREA_OF.get(slug) ?? null;

/** What an address asks for: the overview, or a peak, with the archive hour "YYYY-MM-DDTHH:00Z" or null for the newest run. */
export function parse(search) {
  const asked = new URLSearchParams(search);
  const time = asked.get("at") ?? "";
  const at = AT.test(time) && !Number.isNaN(Date.parse(time)) ? time : null;
  const peak = asked.get("peak") ?? (at ? FIRST : null);
  const area = areaOf(peak);
  return area ? { view: "peak", area, peak, at } : { view: "home" };
}
