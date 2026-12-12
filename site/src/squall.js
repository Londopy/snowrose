const FLAG = "snowrose:squall";
const still = () => matchMedia("(prefers-reduced-motion: reduce)").matches;

// left %, size px, seconds to fall, share of the fall already done: the flakes of the Kickstep hero, falling faster
const FLAKES = [
  [3, 5, 1.5, 0.1], [8, 3, 2.1, 0.45], [13, 6, 1.3, 0.3], [18, 4, 1.9, 0.7], [23, 3, 2.4, 0.2], [28, 5, 1.6, 0.55],
  [33, 4, 2.0, 0.05], [38, 6, 1.4, 0.4], [43, 3, 2.3, 0.8], [48, 5, 1.7, 0.25], [53, 4, 1.5, 0.6], [58, 3, 2.2, 0.15],
  [63, 6, 1.3, 0.5], [68, 4, 1.8, 0.35], [73, 3, 2.4, 0.65], [78, 5, 1.6, 0.0], [83, 4, 2.0, 0.75], [88, 6, 1.4, 0.2],
  [93, 3, 2.1, 0.5], [97, 5, 1.7, 0.3], [10, 4, 1.8, 0.85], [45, 3, 2.0, 0.9], [70, 5, 1.5, 0.95], [25, 6, 1.6, 0.8],
];

function curtain(kind) {
  const node = document.createElement("div");
  node.className = `squall ${kind}`;
  node.setAttribute("aria-hidden", "true");
  // three passes of the table, each shifted, fill a whole window
  for (let pass = 0; pass < 3; pass += 1) {
    for (const [left, size, fall, done] of FLAKES) {
      const flake = document.createElement("i");
      const at = (done + pass / 3) % 1;
      flake.style.cssText = `left:${(left + pass * 1.7) % 100}%;width:${size}px;height:${size}px;animation-duration:${fall}s;animation-delay:-${(fall * at).toFixed(2)}s`;
      node.append(flake);
    }
  }
  document.body.append(node);
  return node;
}

/** On the overview: a link into an area draws the snow in over the page as it leaves. */
export function leaveThrough(link) {
  if (still()) return;
  try {
    sessionStorage.setItem(FLAG, "1");
  } catch (err) {
    if (!(err instanceof DOMException)) throw err;
    return;
  }
  curtain("gather");
}

/** On a peak's page: if the reader came through the snow, it blows clear. */
export function arriveThrough() {
  let came;
  try {
    came = sessionStorage.getItem(FLAG);
    sessionStorage.removeItem(FLAG);
  } catch (err) {
    if (!(err instanceof DOMException)) throw err;
  }
  if (!came || still()) return;
  const node = curtain("clear");
  node.addEventListener("animationend", (event) => {
    if (event.target === node) node.remove();
  });
}

// a page brought back by the back button must not come back under the snow
window.addEventListener("pageshow", (event) => {
  if (event.persisted) document.querySelectorAll(".squall").forEach((node) => node.remove());
});
