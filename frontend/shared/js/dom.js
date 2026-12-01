/* Small DOM and formatting helpers shared by both UIs. */
export const $ = (selector, root = document) => root.querySelector(selector);
export const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];

const ENTITIES = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
/** Escape text before putting it into innerHTML. Always use this for server data. */
export const esc = (value) => String(value ?? "").replace(/[&<>"']/g, (c) => ENTITIES[c]);

// Inline-SVG <use> URLs resolve against the page URL, not this module. Every
// current page (portal/*.html and kiosk/index.html) sits one level below the
// frontend root, so ../shared/... works under both FastAPI and Live Server.
const ICONS = "../shared/img/icons.svg";

export const icon = (name, extra = "") =>
  `<svg class="icon ${extra}" aria-hidden="true"><use href="${ICONS}#${name}"/></svg>`;

export const wordmark = () =>
  `<span class="wordmark"><svg class="logo-mark" aria-hidden="true"><use href="${ICONS}#logo"/></svg><span>Smart<em>Doc</em></span></span>`;

/** Server times are UTC like "2026-09-28 09:14:00". */
export const parseServerDate = (ts) => new Date(String(ts).replace(" ", "T") + "Z");
export const fmtDateTime = (ts) => parseServerDate(ts).toLocaleString(undefined,
  { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
export const fmtDate = (ts) => parseServerDate(ts).toLocaleDateString(undefined,
  { year: "numeric", month: "short", day: "numeric" });

export const debounce = (fn, ms = 300) => {
  let t;
  return (...args) => { clearTimeout(t); t = setTimeout(() => fn(...args), ms); };
};

export const fmtScore = (score, max) => `${Number(score)} / ${Number(max)}`;
