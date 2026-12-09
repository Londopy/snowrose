import { LEVELS } from "./copy.js";

/** The word for a problem index, from the lines the outlook file carries. */
export function level(value, lines) {
  return LEVELS[(value >= lines.watch) + (value >= lines.elevated) + (value >= lines.strong)];
}

/** Zone lists in the files are band-major. */
export const zone = (band, aspect) => band * 8 + aspect;
