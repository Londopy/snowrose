const SVG = "http://www.w3.org/2000/svg";

function build(el, attrs, kids) {
  for (const [name, value] of Object.entries(attrs)) {
    if (value == null || value === false) continue;
    if (name.startsWith("on")) el.addEventListener(name.slice(2), value);
    else el.setAttribute(name, value === true ? "" : value);
  }
  el.append(...kids.flat().filter((kid) => kid != null && kid !== false));
  return el;
}

/** An HTML element. Attributes set to null or false are left off; on* attributes are listeners. */
export const h = (tag, attrs = {}, ...kids) => build(document.createElement(tag), attrs, kids);

/** An SVG element, with the same rules. */
export const s = (tag, attrs = {}, ...kids) => build(document.createElementNS(SVG, tag), attrs, kids);
