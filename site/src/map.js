import "maplibre-gl/dist/maplibre-gl.css";

import { LngLatBounds, Map, Marker, NavigationControl, setWorkerUrl } from "maplibre-gl";
import workerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url";

import * as copy from "./copy.js";
import { h } from "./dom.js";
import { paint, pixelAt, readPixel } from "./overlay.js";
import { FILLS, faced, legend, patternsOn } from "./patterns.js";
import terrain from "./terrain.json" with { type: "json" };

setWorkerUrl(workerUrl);

const RELIEF = "https://basemap.nationalmap.gov/arcgis/rest/services/USGSShadedReliefOnly/MapServer/tile/{z}/{y}/{x}";
// below this a peak's 4 km picture is a few pixels across and not worth its download
const PICTURE_ZOOM = 10.5;
const NAMES_ZOOM = 11;

function rgb(value) {
  const hex = value.trim().replace("#", "");
  const full = hex.length === 3 ? [...hex].map((c) => c + c).join("") : hex;
  return [0, 2, 4].map((i) => parseInt(full.slice(i, i + 2), 16));
}

// the sign faces as numbers, read from the page so the map can never drift from the roses
function palette() {
  const style = getComputedStyle(document.documentElement);
  const color = (name) => rgb(style.getPropertyValue(name));
  const fills = Object.fromEntries(Object.entries(FILLS)
    .filter(([id]) => /^p-[slgw]/.test(id))
    .map(([id, fill]) => [id, faced(id, fill, patternsOn())])
    .map(([id, fill]) => [id, { ...fill, back: color(fill.back), ink: fill.ink && color(fill.ink) }]));
  return { fills, slope: [null, ...[1, 2, 3, 4].map((n) => fills[`p-g${n}`].back)] };
}

async function picture(slug) {
  const answer = await fetch(`${import.meta.env.BASE_URL}terrain/${slug}.png`);
  if (!answer.ok) throw new Error(`terrain/${slug}.png: ${answer.status}`);
  // any colour conversion would shift the slope and zone numbers the pixels hold
  const bitmap = await createImageBitmap(await answer.blob(), { colorSpaceConversion: "none", premultiplyAlpha: "none" });
  const canvas = h("canvas", { width: bitmap.width, height: bitmap.height });
  const ctx = canvas.getContext("2d", { willReadFrequently: true });
  ctx.drawImage(bitmap, 0, 0);
  return { canvas, ctx, size: bitmap.width, pixels: ctx.getImageData(0, 0, bitmap.width, bitmap.height).data };
}

const centre = ([[west, north], , [east, south]]) => [(west + east) / 2, (north + south) / 2];

function pin(peak, current) {
  // the name is hidden while the map is far out; the link keeps it
  return h("a", {
    class: "pin", href: peak.href, "aria-label": peak.name, "aria-current": peak.slug === current ? "page" : null,
    // a press on a sign is not a tap on the ground under it
    onclick(event) {
      event.stopPropagation();
      if (!peak.visit) return;
      event.preventDefault();
      peak.visit();
    },
  }, h("span", {}, peak.name));
}

/**
 * Draw a map into box. peaks are { slug, name, href, visit }; current is the peak to open on, or
 * null for all of them. modes are the shadings offered and mode the first one. fills(slug, mode)
 * gives a peak's 40 zone fills or null when there are none to show; read(slug, at, mode) the
 * sentence for a tapped pixel; key(mode) the legend's entries; onMode(mode) hears each change of shading.
 * Returns { update(next), restyle(), focus(), remove() }; update repaints after the page's numbers or peak changed,
 * focus puts the keyboard in the map for a reader who asked for it by hand.
 */
export function showMap(box, options) {
  let { current, mode } = options;
  const said = h("p", { class: "map-read", role: "status" }, copy.map.tap);
  const note = h("p", { class: "hint" });
  const lost = h("p", { class: "hint" });
  const keys = h("div", { class: "map-key" });
  const frame = h("div", { class: "map-frame" });
  const buttons = options.modes.map((key) => h("button", {
    type: "button", "aria-pressed": String(key === mode), "data-key": `map:${key}`, onclick: () => shade(key),
  }, copy.map.modes[key]));
  const choice = h("div", { class: "modes", role: "group", "aria-label": copy.map.shade },
    h("span", { class: "label", "aria-hidden": "true" }, copy.map.shade), buttons);
  const far = current ? [] : [h("p", { class: "hint" }, copy.map.far)];
  box.replaceChildren(...(options.modes.length > 1 ? [choice] : []), frame, said, keys, note, lost, ...far);

  let map;
  try {
    map = new Map({
      container: frame,
      style: {
        version: 8,
        sources: { relief: { type: "raster", tiles: [RELIEF], tileSize: 256, maxzoom: 16, attribution: copy.map.credit } },
        layers: [{ id: "relief", type: "raster", source: "relief" }],
      },
      bounds: bounds(),
      fitBoundsOptions: { padding: current ? 8 : 36 },
      maxBounds: [[-120.5, 32.3], [-114.5, 36]],
      minZoom: 7,
      maxZoom: 15.5,
      cooperativeGestures: true,
      locale: copy.map.gestures,
      dragRotate: false,
      pitchWithRotate: false,
      touchPitch: false,
    });
  } catch {
    const sorry = h("p", { tabindex: "-1" }, copy.map.noWebgl);
    box.replaceChildren(sorry);
    return { update() {}, restyle() {}, focus: () => sorry.focus(), remove() {} };
  }
  map.touchZoomRotate.disableRotation();
  map.addControl(new NavigationControl({ showCompass: false }), "top-right");
  map.getCanvas().setAttribute("aria-label", options.label);

  let colors = palette();
  const pictures = {};
  const missing = [];
  const pins = options.peaks.map((peak) => new Marker({ element: pin(peak, current), anchor: "bottom" })
    .setLngLat(centre(terrain[peak.slug].corners)).addTo(map));

  function bounds() {
    const corners = current ? terrain[current].corners : options.peaks.map((peak) => centre(terrain[peak.slug].corners));
    return corners.reduce((all, corner) => all.extend(corner), new LngLatBounds());
  }

  function repaint(slug) {
    const { canvas, ctx, size, pixels } = pictures[slug];
    const zones = mode === "slope" ? null : options.fills(slug, mode);
    const shown = mode === "slope" || zones ? paint(pixels, size, mode, zones, colors) : new Uint8ClampedArray(pixels.length);
    ctx.putImageData(new ImageData(shown, size), 0, 0);
    // a still canvas is read again only when it is played
    const source = map.getSource(`t-${slug}`);
    source.play();
    source.pause();
    map.triggerRepaint();
    canvas.dataset.mode = mode;
  }

  async function add(slug) {
    pictures[slug] = null;
    const { name } = options.peaks.find((peak) => peak.slug === slug);
    let made;
    try {
      made = await picture(slug);
    } catch (error) {
      // a dropped connection is asked again at the next move; a picture that is not there is not
      if (error instanceof TypeError) delete pictures[slug];
      if (!missing.includes(name)) missing.push(name);
      lost.textContent = copy.map.noPicture(missing);
      return;
    }
    if (!map.style) return;
    pictures[slug] = made;
    if (missing.includes(name)) {
      missing.splice(missing.indexOf(name), 1);
      lost.textContent = missing.length ? copy.map.noPicture(missing) : "";
    }
    map.addSource(`t-${slug}`, { type: "canvas", canvas: made.canvas, coordinates: terrain[slug].corners, animate: false });
    map.addLayer({
      id: `t-${slug}`, type: "raster", source: `t-${slug}`,
      // solid: a see-through picture would darken wherever two peaks' pictures overlap, and a zone's white must not pass for bare relief
      paint: { "raster-resampling": "nearest", "raster-fade-duration": 0 },
    });
    repaint(slug);
    onTop();
    frame.dataset.pictures = Object.values(pictures).filter(Boolean).length;
  }

  // where zone circles overlap, the peak the page is on is the one read
  function onTop() {
    if (current && pictures[current]) map.moveLayer(`t-${current}`);
  }

  // only the pictures in view, and only once the map is close enough to show them
  function look() {
    frame.classList.toggle("near", map.getZoom() >= NAMES_ZOOM);
    if (map.getZoom() < PICTURE_ZOOM) return;
    const seen = map.getBounds();
    for (const { slug } of options.peaks) {
      const [[west, north], , [east, south]] = terrain[slug].corners;
      if (!(slug in pictures) && seen.intersects([[west, south], [east, north]])) add(slug);
    }
  }

  function key() {
    const entries = mode === "slope" ? copy.map.slopeBins.map((label, i) => [`p-g${i + 1}`, label]) : options.key(mode);
    keys.replaceChildren(legend(entries), h("p", { class: "hint" }, mode === "slope" ? copy.map.gentle : copy.map.outside),
      mode === "depth" ? h("p", { class: "hint" }, copy.short.depth.note) : null);
  }

  function shade(next) {
    mode = next;
    options.onMode?.(mode);
    buttons.forEach((button, i) => button.setAttribute("aria-pressed", String(options.modes[i] === mode)));
    for (const slug of Object.keys(pictures)) if (pictures[slug]) repaint(slug);
    key();
    said.textContent = copy.map.tap;
  }

  // pictures overlap; a place is read from the topmost one that shades it, which is the one seen
  function tap({ lngLat }) {
    const hits = map.getStyle().layers
      .filter(({ id }) => id.startsWith("t-"))
      .reverse()
      .map(({ id }) => {
        const slug = id.slice(2);
        const { size, pixels } = pictures[slug];
        const { x, y } = pixelAt(terrain[slug].corners, size, lngLat.lng, lngLat.lat);
        return { slug, at: readPixel(pixels, size, x, y) };
      })
      .filter(({ at }) => at);
    const hit = hits.find(({ at }) => at.zone != null) ?? hits[0];
    if (!hit) said.textContent = copy.map.away;
    else {
      const text = options.read(hit.slug, hit.at, mode);
      const other = current && hit.slug !== current && hit.at.zone != null;
      said.textContent = other ? copy.map.of(options.peaks.find((peak) => peak.slug === hit.slug).name, text) : text;
    }
  }

  // not "load", which waits for every relief tile to arrive or fail
  map.once("style.load", look);
  map.on("moveend", look);
  map.on("click", tap);
  map.on("error", (event) => {
    if (event.sourceId === "relief") note.textContent = copy.map.noRelief;
  });
  key();

  return {
    restyle() {
      colors = palette();
      for (const slug of Object.keys(pictures)) if (pictures[slug]) repaint(slug);
    },
    update(next) {
      Object.assign(options, next);
      map.getCanvas().setAttribute("aria-label", options.label);
      if (next.current && next.current !== current) {
        current = next.current;
        pins.forEach((marker, i) => {
          const here = options.peaks[i].slug === current;
          if (here) marker.getElement().setAttribute("aria-current", "page");
          else marker.getElement().removeAttribute("aria-current");
        });
        map.fitBounds(bounds(), { padding: 8, animate: !matchMedia("(prefers-reduced-motion: reduce)").matches });
        onTop();
      }
      shade(mode);
    },
    focus() {
      // a reader who moved on while the code came keeps their place
      if (document.activeElement !== document.body && !box.contains(document.activeElement)) return;
      (buttons.find((button) => button.isConnected && button.getAttribute("aria-pressed") === "true") ?? map.getCanvas()).focus({ preventScroll: true });
    },
    remove() {
      map.remove();
    },
  };
}
