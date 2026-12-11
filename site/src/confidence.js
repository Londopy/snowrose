// weather older than this is old whatever the runs make of it; the page greys at the same age
const OLD_H = 6;
// past a day ahead the forecast itself is the larger doubt
const DAY_H = 24;

/**
 * The word for how far the runs agree. agree is the percent of them on the published level,
 * lagH the age of the newest weather, leadH how far ahead the level is, lines the file's percentages.
 */
export function confidence(agree, { lagH, leadH, lines }) {
  if (lagH > OLD_H || agree < lines.medium) return "low";
  return agree >= lines.high && leadH <= DAY_H ? "high" : "medium";
}

/** Several zones are as sure as the least sure of them. */
export const weakest = (shares, zones) => Math.min(...zones.map((z) => shares[z]));
