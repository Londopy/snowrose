import { LEVELS } from "./copy.js";
import { h } from "./dom.js";

/** Three boxes filled to the level, so a level reads without colour. */
function pips(word) {
  const n = LEVELS.indexOf(word);
  return h("span", { class: "pips", "aria-hidden": "true" }, [1, 2, 3].map((i) => h("i", { class: i <= n ? "on" : null })));
}

/** A list of problems with their levels; entries are { name, word, where }. */
export function levelList(entries) {
  return h("ul", { class: "levels" }, entries.map(({ name, word, where }) => h("li", { "data-level": LEVELS.indexOf(word) },
    h("span", { class: "problem" }, `${name}:`), " ", pips(word), " ", h("strong", {}, word),
    where ? h("span", { class: "where" }, where) : null)));
}
