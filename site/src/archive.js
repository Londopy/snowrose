import { archive as text } from "./copy.js";
import { h } from "./dom.js";
import { clock, hourOf, instantOf } from "./time.js";

const HOURS = 24;
// any winter day gives the 24 hour names
const NAMED = "2026-01-01";

/** A form that picks the hour ending at a Pacific date and time; onPick hears it as "YYYY-MM-DDTHH:00Z". */
export function picker({ min, max, at, onPick }) {
  const chosen = hourOf(at);
  const date = h("input", { type: "date", name: "day", required: "", min, max, value: chosen.day, "data-key": "archive:day" });
  const hour = h("select", { name: "hour", "data-key": "archive:hour" }, Array.from({ length: HOURS }, (_, k) => h("option", {
    value: k, selected: k === chosen.hour ? "" : null,
  }, clock(instantOf(NAMED, k)))));
  return h("form", {
    class: "picker",
    onsubmit: (event) => {
      event.preventDefault();
      onPick(instantOf(date.value, Number(hour.value)));
    },
  },
  h("label", {}, h("span", {}, text.date), date),
  h("label", {}, h("span", {}, text.hour), hour),
  h("button", { type: "submit", class: "plain", "data-key": "archive:show" }, text.show));
}
