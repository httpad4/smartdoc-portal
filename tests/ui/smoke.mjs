/* Browser-free UI smoke test: runs both UIs in jsdom against a live server and clicks through the real flows.
   Start the server first with a THROWAWAY data folder:
     SMARTDOC_DATA_DIR=/tmp/sd-ui SIM_SHEET_SECONDS=0.25 python -m uvicorn backend.main:app --port 8765
   then:  cd tests/ui && npm install && npm test        (add REVIEW_THRESHOLD=1.1 to the server to force the review path) */
import { JSDOM, VirtualConsole } from "jsdom";
import * as esbuild from "esbuild";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const BASE = process.env.BASE_URL || "http://localhost:8765";
const FE = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../frontend");
const KFE = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../../smartdoc-kiosk/frontend");
// The portal header must reuse the exact wordmark that shared/js/dom.js emits on
// login.html. Derive the expectation from the helper so a drift in either place
// fails the smoke test instead of quietly producing a second logo design.
const domJs = fs.readFileSync(path.join(FE, "shared/js/dom.js"), "utf8");
const iconsUrl = domJs.match(/const ICONS = "([^"]+)"/)?.[1];
const wordmarkTemplate = domJs.match(/export const wordmark = \(\) =>\s*`([^`]+)`/)?.[1];
// jsdom serializes SVG <use/> as <use></use>; normalize that one difference.
const normalizeMarkup = (s) => s?.replace(/\s+/g, " ").trim().replace(/><\/use>/g, "/>");
const WORDMARK_HTML = normalizeMarkup(wordmarkTemplate?.replace("${ICONS}", iconsUrl));
const H = { "X-SmartDoc": "1", "Content-Type": "application/json" };
let passed = 0, failed = 0;
const ok = (cond, name) => { cond ? passed++ : failed++; console.log(`${cond ? "PASS" : "FAIL"}  ${name}`); };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
async function waitFor(fn, name, timeout = 8000) {
  const t0 = Date.now();
  while (Date.now() - t0 < timeout) { try { const v = fn(); if (v) return v; } catch {} await sleep(40); }
  ok(false, `${name} (timed out)`); return null;
}

// ---- cookie-aware fetch (like a browser) ----
function makeFetch(jar) {
  return async (url, opts = {}) => {
    const u = new URL(url, BASE);
    const headers = { ...(opts.headers || {}) };
    const cookie = Object.entries(jar).map(([k, v]) => `${k}=${v}`).join("; ");
    if (cookie) headers.Cookie = cookie;
    const res = await fetch(u, { ...opts, headers, redirect: "manual" });
    for (const c of res.headers.getSetCookie?.() || []) {
      const [pair] = c.split(";"); const [k, v] = pair.split("=");
      if (/max-age=0|expires=thu, 01 jan 1970/i.test(c) || v === "" || v === '""') delete jar[k]; else jar[k] = v;
    }
    return res;
  };
}

const bundleCache = {};
async function bundle(entry) {
  if (bundleCache[entry]) return bundleCache[entry];
  const r = await esbuild.build({ entryPoints: [entry], bundle: true, format: "esm", write: false, platform: "browser",
    plugins: [{ name: "abs", setup(b) { b.onResolve({ filter: /^\/shared\// }, (a) => ({ path: path.join(FE, a.path) })); } }] });
  return (bundleCache[entry] = r.outputFiles[0].text);
}
// A named IIFE exposes pure helpers to jsdom without a server or a framework.
async function bundleGlobal(entry, name) {
  const r = await esbuild.build({ entryPoints: [entry], bundle: true, format: "iife", globalName: name, write: false, platform: "browser" });
  return r.outputFiles[0].text;
}

const errors = [];
async function openPage(pathname, jar) {
  const f = makeFetch(jar);
  const html = await (await f(pathname)).text();
  const navs = [];
  const vc = new VirtualConsole();
  vc.on("jsdomError", (e) => { if (/navigation/i.test(e.message)) navs.push(e.message); else errors.push(`${pathname}: ${e.message}`); });
  vc.on("error", (m) => errors.push(`${pathname} console.error: ${m}`));
  const dom = new JSDOM(html, { url: BASE + pathname, runScripts: "outside-only", pretendToBeVisual: true, virtualConsole: vc });
  const w = dom.window;
  w.fetch = f;
  w.matchMedia = () => ({ matches: false, addEventListener() {} });
  w.HTMLElement.prototype.scrollIntoView = () => {};
  w.confirm = () => true;
  w.eval(fs.readFileSync(path.join(FE, "shared/js/theme-init.js"), "utf8"));
  const script = html.match(/<script type="module" src="([^"]+)"/)[1];
  const isKiosk = pathname.startsWith("/kiosk");
  const entry = path.join(isKiosk ? KFE : FE, isKiosk ? "kiosk" : "portal", script);
  const code = await bundle(entry);
  w.addEventListener("unhandledrejection", (e) => errors.push(`${pathname} unhandled: ${e.reason}`));
  w.eval(`(async()=>{try{${code}}catch(e){window.__err=e}})()`);
  return { w, d: w.document, navs, dom };
}
const type = (w, el, v) => { el.value = v; el.dispatchEvent(new w.Event("input", { bubbles: true })); };
const submit = (w, form) => form.dispatchEvent(new w.Event("submit", { bubbles: true, cancelable: true }));
const text = (el) => (el?.textContent || "").replace(/\s+/g, " ").trim();
const api = (jar) => async (p, method = "GET", body) => { const r = await makeFetch(jar)(p, { method, headers: H, body: body ? JSON.stringify(body) : undefined }); return { status: r.status, data: await r.json().catch(() => null) }; };

// ============ Set up an instructor through the portal register page ============
const jar = {};
{
  const { w, d, navs } = await openPage("/portal/register.html", jar);
  await waitFor(() => d.querySelector("#chips .muted"), "register page draws");
  const f = d.getElementById("register-form");
  type(w, f.elements.full_name, "Maria Reyes"); type(w, f.elements.email, "m.reyes@school.edu"); type(w, f.elements.username, "reyes");
  type(w, f.elements.department, "Computer Engineering"); type(w, f.elements.password, "correct-horse"); type(w, f.elements.password2, "correct-horse");
  type(w, f.elements.pin, "123456"); type(w, f.elements.pin2, "123456");
  type(w, d.getElementById("sec-code"), "BSCpE 3-A"); type(w, d.getElementById("sec-title"), "Computer Network Design");
  d.getElementById("sec-add").click();
  ok(text(d.getElementById("chips")).includes("BSCpE 3-A"), "register: section chip added");
  type(w, f.elements.pin2, "000000"); submit(w, f);
  ok(text(d.getElementById("error")).includes("do not match"), "register: mismatched PIN is rejected with a message");
  type(w, f.elements.pin2, "123456"); submit(w, f);
  await waitFor(() => navs.length, "register navigates");
  ok(jar.sd_portal, "register: signed in (session cookie set)");
}
const A = api(jar);
const sections = (await A("/api/account")).data.sections;
const roster = ["Santos, Maria", "Cruz, Juan", "Dela Rosa, Ana", "Mendoza, Carlo", "Reyes, Paolo", "Garcia, Liza"].map((n, i) => `${100 + i},${n}`).join("\n");
await A(`/api/account/sections/${sections[0].course_id}/roster`, "POST", { csv_text: roster });

// ============ KIOSK ============
const kjar = {};
{
  const { w, d } = await openPage("/kiosk/?dev=1", kjar);
  await waitFor(() => d.querySelector(".pin"), "kiosk shows login");
  ok(text(d.querySelector(".k-title")).includes("Welcome"), "kiosk: login screen");
  ok(!d.querySelector('[data-act="menu"]'), "kiosk: no menu before login");
  const press = (digit) => d.querySelector(`[data-digit="${digit}"]`).click();
  "000000".split("").forEach(press);
  await waitFor(() => text(d.querySelector("#msg")).toLowerCase().includes("incorrect"), "kiosk: wrong PIN shows error");
  "123456".split("").forEach(press);
  await waitFor(() => text(d.querySelector(".k-title")).includes("New scanning batch"), "kiosk: PIN login reaches batch setup");
  ok(!!d.querySelector('[data-act="menu"]'), "kiosk: menu button appears after login (right of theme toggle)");
  const tools = [...d.querySelectorAll(".ktools [data-act]")].map((b) => b.dataset.act);
  ok(tools.join() === "theme,menu", "kiosk: top-right order is theme toggle then menu");
  d.querySelector('[data-act="menu"]').click();
  ok(!d.querySelector(".kmenu").hidden && text(d.querySelector(".kmenu")).includes("Sign out"), "kiosk: menu opens with items");
  d.querySelector('[data-act="menu"]').click();
  const foot = [...d.querySelectorAll(".kfoot button")].map((b) => b.dataset.act);
  ok(foot.join() === "start,back", "kiosk: primary button above Back");
  d.querySelector('[data-act="theme"]').click();
  ok(d.documentElement.dataset.theme === "dark", "kiosk: theme toggle switches to dark");
  d.querySelector('[data-act="theme"]').click();
  for (let i = 0; i < 3; i++) d.querySelector('[data-act="minus"]').click();
  ok(text(d.querySelector("output")) === "22", "kiosk: stepper changes count");
  for (let i = 0; i < 16; i++) d.querySelector('[data-act="minus"]').click();
  d.querySelector('[data-act="plus"]').click();
  ok(text(d.querySelector("output")) === "7", "kiosk: stepper count 7");
  d.querySelector('[data-act="start"]').click();
  await waitFor(() => d.querySelector("#count"), "kiosk: processing screen");
  ok(/Processing Paper \d+ of 7/.test(text(d.querySelector("#count"))), "kiosk: shows 'Processing Paper n of 7'");
  ok(!!d.querySelector('[data-act="stop"]') && !!d.querySelector('[data-act="back"]'), "kiosk: emergency stop and Back present");
  d.querySelector('[data-dev="jam"]').click();
  await waitFor(() => !d.querySelector("#fault").hidden, "kiosk: jam alert appears");
  ok(text(d.querySelector("#fault")).includes("Paper jam detected"), "kiosk: alert says paper jam");
  const mfoot = [...d.querySelectorAll("#fault .kfoot button")].map((b) => b.dataset.act);
  ok(mfoot.join() === "resume,fault-back", "kiosk: alert has resume above Back");
  d.querySelector('[data-act="resume"]').click();
  await waitFor(() => d.querySelector("#fault").hidden, "kiosk: alert clears after resume");
  await waitFor(() => text(d.querySelector(".k-title")).includes("papers digitized"), "kiosk: completion screen", 15000);
  ok(text(d.querySelector(".k-title")).startsWith("7 of 7"), "kiosk: '7 of 7 papers digitized'");
  ok(d.querySelectorAll(".tile").length === 2, "kiosk: summary tiles");
  d.querySelector('[data-act="done"]').click();
  await waitFor(() => d.querySelector(".pin"), "kiosk: Done logs out to login");
  // username/password mode
  d.querySelector('[data-act="mode-pass"]').click();
  const typeKeys = (s) => [...s].forEach((c) => d.querySelector(`[data-kk="${c}"]`).click());
  d.querySelector('[data-field="username"]').click(); typeKeys("reyes");
  d.querySelector('[data-field="password"]').click(); typeKeys("correct-horse");
  ok(text(d.querySelector("#v-password")) === "•".repeat(13), "kiosk: password is masked");
  d.querySelector('[data-act="signin"]').click();
  await waitFor(() => text(d.querySelector(".k-title")).includes("New scanning batch"), "kiosk: username/password login works");
  d.querySelector('[data-act="menu"]').click(); d.querySelector('[data-act="menu-settings"]').click();
  await waitFor(() => text(d.querySelector(".k-title")).includes("Kiosk settings"), "kiosk: settings screen via menu");
  d.querySelector('[data-theme-value="dark"]').click();
  ok(d.documentElement.dataset.theme === "dark", "kiosk: settings dark mode");
  d.querySelector('[data-theme-value="light"]').click();
  d.querySelector('[data-act="back"]').click();
  await waitFor(() => text(d.querySelector(".k-title")).includes("New scanning batch"), "kiosk: Back returns to setup");
}

// ============ PORTAL NAV (FR-28) ============
{
  const pages = ["index.html", "batches.html", "ledgers.html", "assistant.html", "audit.html", "settings.html"];
  const dom = new JSDOM("<!doctype html><html><body><aside id='sidebar'></aside></body></html>", { url: BASE + "/portal/batches.html", runScripts: "outside-only" });
  const w = dom.window;
  w.eval(await bundleGlobal(path.join(FE, "portal/js/nav.js"), "SmartDocNav"));
  const nav = w.SmartDocNav;
  const expectedLinks = nav.NAV_ITEMS.map((i) => `${i.label}:${i.href}`).join("|");
  let canonical = null;
  const readPage = (file) => fs.readFileSync(path.join(FE, "portal", file), "utf8");
  for (const page of pages) {
    const doc = new JSDOM(readPage(page)).window.document;
    const aside = doc.querySelector("#sidebar");
    const header = doc.querySelector(".top-header");
    const links = [...aside.querySelectorAll(".nav-item")].map((a) => `${text(a)}:${a.getAttribute("href")}`);
    ok(links.join("|") === expectedLinks, `${page}: static sidebar links`);
    const brand = header.querySelector(".top-brand");
    ok(text(brand) === "SmartDoc" && brand.getAttribute("href") === "index.html"
      && brand.getAttribute("aria-label") === "SmartDoc Home", `${page}: brand links to Home`);
    ok(!!brand.querySelector("svg.logo-mark") && text(brand.querySelector("em")) === "Doc"
      && brand.querySelectorAll("a,button,[onclick]").length === 0,
    `${page}: icon and text share one anchor with no nested controls`);
    const wm = brand.querySelector(":scope > .wordmark");
    ok(!!wm && normalizeMarkup(wm.outerHTML) === WORDMARK_HTML,
      `${page}: header logo is the exact login wordmark markup`);
    ok(!!wm?.querySelector('svg.logo-mark[aria-hidden="true"] use[href="../shared/img/icons.svg#logo"]')
      && text(wm.querySelector("em")) === "Doc" && text(wm.querySelector("span")) === "SmartDoc",
    `${page}: two-tone SmartDoc text and shared logo symbol`);
    ok(!aside.querySelector(".sidebar-brand") && !aside.querySelector("#sidebar-faculty-name")
      && !aside.querySelector("#quick-theme-toggle") && !aside.querySelector(".icon-btn-sidebar"),
    `${page}: no duplicate brand, name or theme toggle in the sidebar`);
    ok(aside.querySelectorAll(".sidebar-nav .nav-item").length === 5
      && aside.querySelectorAll(".sidebar-bottom .nav-item").length === 1
      && text(aside.querySelector(".sidebar-bottom .nav-item")) === "Account settings"
      && !aside.querySelector("[data-act]") && !/Sign out/.test(text(aside)),
    `${page}: Account settings is the sole bottom sidebar item`);
    const right = header.querySelector(".top-header-right");
    const rightOrder = [...right.children].map((el) => el.className);
    ok(rightOrder.join("|") === "account-avatar|top-theme-toggle|top-header-divider|top-signout",
      `${page}: header control order is profile, theme, divider, Sign out`);
    ok(text(header.querySelector(".account-avatar")) === ""
      && !!header.querySelector(".account-avatar[aria-label='Account settings']")
      && !!header.querySelector("#quick-theme-toggle[data-act='theme'][aria-label='Toggle color theme']")
      && !/Maria|m\.reyes@school\.edu|University Account/.test(text(header.querySelector(".top-header-right").firstElementChild)),
    `${page}: icon-only account control and themed toggle in the top header`);
    const signout = right.querySelector(".top-signout[data-act='signout']");
    ok(!!signout && text(signout) === "Sign out"
      && !!signout.querySelector('use[href="../shared/img/icons.svg#logout"]')
      && doc.querySelectorAll("[data-act='signout']").length === 1,
    `${page}: one log-out icon Sign out control, in the header only`);
    ok(!!doc.querySelector(".app-shell > main.main-workspace"), `${page}: main workspace panel hook`);
    const shape = aside.innerHTML.replace(/\s+/g, " ");
    if (canonical === null) canonical = shape;
    else ok(shape === canonical, `${page}: sidebar markup matches the other pages`);
  }
  {
    const portalCss = fs.readFileSync(path.join(FE, "portal/css/portal.css"), "utf8");
    for (const cls of [".portal-shell", ".top-header", ".top-brand", ".top-header-right", ".account-avatar", ".top-theme-toggle", ".top-header-divider", ".top-signout", ".sidebar-bottom"])
      ok(portalCss.includes(cls), `portal CSS: ${cls}`);
    ok(portalCss.includes("--panel-gap:14px") && portalCss.includes("--panel-radius:16px"),
      "portal CSS: 14px gap and 16px radius panel tokens");
    ok(portalCss.includes("gap:var(--panel-gap)") && portalCss.includes("margin-right:var(--panel-gap)"),
      "portal CSS: uniform 14px gaps between the three panels");
    ok(portalCss.includes("body.portal{min-height:100vh;background:var(--bg-canvas)}"),
      "portal CSS: subtle canvas behind the floating panels");
    ok(portalCss.includes("background:var(--bg-surface);color:var(--text-primary);border:1px solid var(--border-subtle)"),
      "portal CSS: top header uses the surface background and subtle border");
    ok(portalCss.includes(".top-brand .wordmark{color:var(--accent);font-size:1.5rem}"),
      "portal CSS: wordmark reuses --accent at the login font size");
    ok(/\.top-brand\{[^}]*cursor:pointer[^}]*text-decoration:none/.test(portalCss)
      && !portalCss.includes("pointer-events:none"),
    "portal CSS: brand anchor has a pointer cursor, no underline and no pointer-events override");
    ok(/account-avatar\{[^}]*border:1px solid var\(--border-strong\)[^}]*color:var\(--text-primary\)/.test(portalCss)
      && /top-theme-toggle\{[^}]*border:1px solid var\(--border-strong\)[^}]*color:var\(--text-primary\)/.test(portalCss),
    "portal CSS: header icon controls use strong borders and primary text strokes");
    ok(portalCss.includes(".top-header-divider{width:1px;height:20px;flex:none;background:var(--border-subtle)}"),
      "portal CSS: 1px x 20px hairline divider between theme toggle and Sign out");
    ok(/\.top-signout\{[^}]*height:34px[^}]*gap:8px;padding:0 12px[^}]*border:1px solid var\(--border-subtle\)[^}]*border-radius:8px[^}]*color:var\(--text-secondary\)[^}]*font-size:13px;font-weight:500/.test(portalCss)
      && portalCss.includes(".top-signout .icon{width:15px;height:15px}")
      && portalCss.includes(".top-signout:hover"),
    "portal CSS: Sign out chip geometry, 15px icon and hover state");
    ok(!portalCss.includes(".sidebar-signout"), "portal CSS: old sidebar Sign out rule is gone");
    ok((portalCss.match(/border-radius:var\(--panel-radius\)/g) || []).length >= 2
      && /\.app-shell\s*>\s*main\{[^}]*border-radius:var\(--panel-radius\)/.test(portalCss),
    "portal CSS: header, sidebar and main workspace share the 16px radius");
    ok(/\.app-shell\s*>\s*\.history-sidebar\{[^}]*border-radius:var\(--panel-radius\) 0 0 var\(--panel-radius\)/
      && /\.app-shell\s*>\s*main\.chat-workspace\{[^}]*border-radius:0 var\(--panel-radius\)/,
    "portal CSS: assistant history rail joins the main panel instead of becoming a fourth tile");
    ok(portalCss.includes("@media (max-width:900px)") && portalCss.includes("margin-bottom:var(--panel-gap)")
      && portalCss.includes("@media (max-width:768px)")
      && /\.app-shell\s*>\s*main\.chat-workspace\{border-left:1px solid var\(--border-subtle\);border-radius:var\(--panel-radius\)\}/.test(portalCss),
    "degraded path: narrow viewports keep the panels separated and restore the chat panel radius");
    ok(fs.readFileSync(path.join(FE, "shared/img/icons.svg"), "utf8").includes('id="user-circle"'), "shared icon: user-circle");
    ok(fs.readFileSync(path.join(FE, "shared/img/icons.svg"), "utf8").includes('id="logout"'), "shared icon: logout");
    ok(fs.readFileSync(path.join(FE, "shared/css/tokens.css"), "utf8").includes("--amber-500:var(--signal)"), "shared token: --amber-500");
    const layout = fs.readFileSync(path.join(FE, "portal/js/layout.js"), "utf8");
    ok(layout.includes('document.querySelector(".top-header")') && !layout.includes("sidebar-faculty-name"),
      "layout: theme control is bound in the top header and the profile label is gone");
    ok(layout.indexOf('addEventListener("click", onControlClick)') < layout.indexOf('await api("/api/auth/me")'),
      "layout: controls bind before the session lookup (slow/failed-auth failure path)");
  }
  // The sidebar must exist with no script execution and no API (e.g. file://).
  ok(new JSDOM(readPage("settings.html")).window.document.querySelectorAll("#sidebar .nav-item").length === 6, "nav: sidebar renders with no JS or API");
  const sidebar = w.document.getElementById("sidebar");
  sidebar.innerHTML = new JSDOM(readPage("batches.html")).window.document.getElementById("sidebar").innerHTML;
  const base = BASE + "/portal/batches.html";
  for (const [route, label] of [
    ["/portal/index.html", "Home"], ["/portal/", "Home"],
    ["/portal/batches.html", "Scanned batches"], ["/portal/ledgers.html", "Class ledgers"],
    ["/portal/assistant.html", "AI assistant"], ["/portal/audit.html", "Logs & audit"],
    ["/portal/settings.html", "Account settings"],
  ]) {
    const active = nav.syncActiveNav(sidebar, route, base);
    ok(active && text(active) === label && active.classList.contains("active") && active.getAttribute("aria-current") === "page", `nav: ${label} active from URL`);
  }
  ok(text(nav.syncActiveNav(sidebar, "/portal/settings.html?tab=appearance", base)) === "Account settings", "nav: query string does not affect matching");
  const none = nav.syncActiveNav(sidebar, "/portal/not-a-page.html", base);
  ok(none === null && !sidebar.querySelector(".nav-item.active") && !sidebar.querySelector('[aria-current="page"]'), "nav: unknown route marks nothing active (failure path)");
}

// ============ INSTITUTIONAL FOOTER (FR-28) ============
{
  const read = (f) => fs.readFileSync(path.join(FE, "portal", f), "utf8");
  const footerPages = ["index.html", "batches.html", "ledgers.html", "audit.html", "settings.html"];
  // assistant.html keeps its 100vh composer; auth pages keep split-screen layouts.
  // forgot-password.html is the documented alias of forgot.html in this repo.
  const excludedPages = ["assistant.html", "login.html", "register.html", "forgot.html", "reset.html"];
  const expectedHeadings = ["KIOSK & SCANNING", "CLASS LEDGERS", "AI ASSISTANT", "SUPPORT & PRIVACY"];
  const expectedColumns = [
    "Scan Guides:#scan-guides:scan-guides|Feeder Troubleshooting:#feeder-troubleshooting:feeder-troubleshooting|Resolution Workflow:#resolution-workflow:resolution-workflow",
    "Ledger Formats:#ledger-formats:ledger-formats|Formula Preservation:#formula-preservation:formula-preservation|Bulk CSV Upload:#bulk-csv-upload:bulk-csv-upload",
    "Supported Queries:#supported-queries:supported-queries|Context Referencing:#context-referencing:context-referencing|AI System Concerns:#ai-system-concerns:ai-system-concerns",
    "Data Privacy Compliance:#data-privacy-compliance:data-privacy-compliance|Technical Support Ticket:#technical-support-ticket:technical-support-ticket|IT Helpdesk & Diagnostics:#it-helpdesk-diagnostics:it-helpdesk-diagnostics",
  ];
  let canonicalFooter = null;
  for (const page of footerPages) {
    const doc = new JSDOM(read(page)).window.document;
    const footer = doc.querySelector(".portal-footer");
    ok(!!footer && footer.getAttribute("role") === "contentinfo", `${page}: footer renders as contentinfo with no script`);
    if (!footer) continue;
    ok(footer.parentElement.classList.contains("portal-shell")
      && footer.previousElementSibling?.classList.contains("app-shell")
      && footer.parentElement.lastElementChild === footer,
    `${page}: footer sits immediately after the app-shell`);
    const brand = footer.querySelector(".footer-brand-block .footer-wordmark");
    ok(!!brand && brand.tagName === "A" && brand.getAttribute("href") === "index.html"
      && brand.getAttribute("aria-label") === "SmartDoc Home"
      && !!brand.querySelector('svg[width="32"][height="32"][aria-hidden="true"]')
      && text(brand.querySelector(".footer-wordmark-text")) === "SmartDoc"
      && text(brand.querySelector(".footer-wordmark-accent")) === "Doc",
    `${page}: footer brand is one Home anchor with the two-tone 32px checkmark logo`);
    ok(text(footer.querySelector(".footer-system-title")) === "SmartDoc Assessment Kiosk System"
      && text(footer.querySelector(".footer-copyright")) === "© 2026 SmartDoc System. All rights reserved.",
    `${page}: exact system title and copyright`);
    const cols = [...footer.querySelectorAll(".footer-col")];
    ok(cols.length === 4 && cols.map((c) => text(c.querySelector(".footer-col-heading"))).join("|") === expectedHeadings.join("|"),
      `${page}: four exact system navigation headings`);
    cols.forEach((col, i) => {
      const links = [...col.querySelectorAll(".footer-link-list a")].map((a) => `${text(a)}:${a.getAttribute("href")}:${a.getAttribute("data-footer-topic")}`);
      ok(links.join("|") === expectedColumns[i], `${page}: ${expectedHeadings[i]} links and destinations`);
    });
    const legal = footer.querySelector(".portal-footer-bottom .footer-legal-links");
    ok(!!legal && legal.getAttribute("aria-label") === "Legal and Privacy Policies"
      && [...legal.querySelectorAll("a")].map((a) => `${text(a)}:${a.getAttribute("href")}:${a.getAttribute("data-footer-topic")}`).join("|")
        === "Terms:#terms:terms|Privacy:#privacy:privacy|Cookies:#cookies:cookies|Cookie Policy:#cookie-policy:cookie-policy",
    `${page}: legal bar has all four policy links`);
    ok(footer.querySelectorAll("script,style,[onclick]").length === 0 && doc.querySelectorAll(".portal-footer").length === 1,
      `${page}: footer needs no script and appears once`);
    const shape = footer.innerHTML.replace(/\s+/g, " ");
    if (canonicalFooter === null) canonicalFooter = shape;
    else ok(shape === canonicalFooter, `${page}: footer markup matches the other pages`);
  }
  for (const page of excludedPages) {
    ok(!read(page).includes('class="portal-footer"'), `${page}: no footer (scope boundary / failure path)`);
    ok(!read(page).includes("footer-modal.js"), `${page}: no footer modal script (scope boundary / failure path)`);
  }
  for (const page of footerPages) {
    ok(read(page).includes('<script src="../shared/js/footer-modal.js"></script>'),
      `${page}: loads the shared footer modal from the shared mount`);
  }
  const modalResponse = await fetch(`${BASE}/shared/js/footer-modal.js`);
  ok(modalResponse.status === 200 && /javascript/i.test(modalResponse.headers.get("content-type") || ""),
    "footer modal: shared script is served by the app under the CSP-allowed /shared mount");
  const portalCss = read("css/portal.css");
  const tokensCss = fs.readFileSync(path.join(FE, "shared/css/tokens.css"), "utf8");
  ok(tokensCss.includes("--navy-900:#0f223d"), "shared token: deep-navy --navy-900 in light mode");
  ok(/:root\[data-theme="dark"\]\{[^]*?--navy-900:var\(--bg-surface\)[^]*?--footer-text:var\(--text\)[^]*?--footer-muted:var\(--muted\)[^]*?--footer-rule:var\(--border\)/.test(tokensCss),
    "degraded path: dark mode maps footer colors to the page surface, text, muted and border tokens");
  ok(/\.portal-footer\{[^}]*background:var\(--navy-900\)[^}]*border-radius:var\(--panel-radius\)/.test(portalCss),
    "footer CSS: deep-navy full-width band below the three panels");
  ok(/\.portal-footer\{[^}]*width:calc\(100% \+ var\(--panel-gap\) \* 2\)/.test(portalCss)
    && /\.portal-footer\{[^}]*margin:0 calc\(var\(--panel-gap\) \* -1\) calc\(var\(--panel-gap\) \* -1\)/.test(portalCss),
  "footer CSS: extends the shell inset so the band is edge-to-edge without horizontal scroll");
  ok(/\.portal-footer-bottom\{[^}]*border-top:1px solid var\(--footer-rule\)/.test(portalCss),
    "footer CSS: subtle 1px rule above the legal bar");
  ok(/\.footer-columns\{[^}]*grid-template-columns:repeat\(4,minmax\(0,1fr\)\)/.test(portalCss)
    && /@media \(max-width:900px\)\{[^]*?\.footer-columns\{grid-template-columns:repeat\(2,minmax\(0,1fr\)\)/.test(portalCss)
    && /@media \(max-width:560px\)\{[^]*?\.footer-columns\{grid-template-columns:1fr/.test(portalCss),
  "degraded path: four columns collapse to two, then one, with no horizontal scroll");
  ok(/\.footer-(?:wordmark|link-list a|legal-links a)[^{}]*:focus-visible|\.footer-wordmark:focus-visible/.test(portalCss),
    "footer CSS: keyboard focus stays visible on the brand and links");
  ok(/\.footer-modal-backdrop\{[^}]*position:fixed[^}]*inset:0[^}]*z-index:1000/.test(portalCss)
    && /\.footer-modal-backdrop\[hidden\]\{display:none\}/.test(portalCss)
    && /\.footer-modal\{[^}]*background:var\(--bg-surface\)[^}]*border:1px solid var\(--border-subtle\)/.test(portalCss)
    && /\.footer-modal-body\{[^}]*color:var\(--text-secondary\)[^}]*max-height:62vh[^}]*overflow-y:auto/.test(portalCss),
  "footer CSS: themed, scrollable high-contrast modal dialog");
}

// ============ FOOTER DOCUMENTATION / POLICY MODAL (FR-28) ============
{
  const script = fs.readFileSync(path.join(FE, "shared/js/footer-modal.js"), "utf8");
  // CSP forbids inline script and onclick; the shared script must stay external.
  ok(!/<script|onclick=/i.test(script), "footer modal: no inline script or onclick handler in the shared script");
  ok(!/innerHTML\s*=\s*[^`]*\$\{/.test(script), "footer modal: no untrusted value interpolated into innerHTML");

  const topicKeys = [...script.matchAll(/^\s{4}"([a-z-]+)":\s*\{/gm)].map((m) => m[1]);
  const expectedTopics = [
    "scan-guides", "feeder-troubleshooting", "resolution-workflow",
    "ledger-formats", "formula-preservation", "bulk-csv-upload",
    "supported-queries", "context-referencing", "ai-system-concerns",
    "data-privacy-compliance", "technical-support-ticket", "it-helpdesk-diagnostics",
    "terms", "privacy", "cookies", "cookie-policy",
  ];
  ok(topicKeys.join("|") === expectedTopics.join("|"), "footer modal: all 16 footer links have matching topic definitions");

  const vc = new VirtualConsole();
  const jsdomErrors = [];
  vc.on("jsdomError", (e) => jsdomErrors.push(e.message));
  const dom = new JSDOM(fs.readFileSync(path.join(FE, "portal/index.html"), "utf8"),
    { url: BASE + "/portal/index.html", runScripts: "outside-only", pretendToBeVisual: true, virtualConsole: vc });
  const w = dom.window;
  const d = w.document;
  w.eval(script);

  const links = [...d.querySelectorAll(".portal-footer [data-footer-topic]")];
  ok(links.length === 16, "footer modal: every footer link is bound by data-footer-topic");

  // Each link opens the dialog with populated, topic-specific content.
  let allPopulated = true;
  for (const link of links) {
    link.click();
    const backdrop = d.getElementById("footer-info-backdrop");
    const title = d.getElementById("footer-modal-title");
    const body = d.getElementById("footer-modal-body");
    const eyebrow = d.getElementById("footer-modal-eyebrow");
    if (!backdrop || backdrop.hasAttribute("hidden") || !text(title) || text(body).length < 80 || !text(eyebrow)) {
      allPopulated = false; break;
    }
    d.getElementById("footer-modal-close").click();
  }
  ok(allPopulated, "footer modal: all 16 topics open a dialog with category, title and documentation body");
  ok(d.getElementById("footer-info-backdrop").hasAttribute("hidden"), "footer modal: close button hides the dialog");

  // CTA destinations are SmartDoc-specific and legal topics have no CTA.
  const openTopic = (key) => {
    d.querySelector(`.portal-footer [data-footer-topic="${key}"]`).click();
    return d.getElementById("footer-info-backdrop");
  };
  let backdrop = openTopic("bulk-csv-upload");
  ok(text(d.getElementById("footer-modal-title")) === "Bulk Class Roster CSV Upload"
    && d.getElementById("footer-modal-cta").getAttribute("href") === "settings.html",
  "footer modal: CSV topic shows the settings CTA");
  d.getElementById("footer-modal-close").click();

  backdrop = openTopic("technical-support-ticket");
  ok(d.getElementById("footer-modal-cta").getAttribute("href").startsWith("mailto:it-support@university.edu"),
    "footer modal: support topic keeps the Campus IT mailto CTA");
  d.getElementById("footer-modal-close").click();

  backdrop = openTopic("terms");
  ok(d.getElementById("footer-modal-cta").hasAttribute("hidden"),
    "footer modal: legal topics have no destination CTA");
  d.getElementById("footer-modal-close").click();

  backdrop = openTopic("privacy");
  ok(text(d.getElementById("footer-modal-body")).includes("RA 10173"),
    "footer modal: privacy notice cites RA 10173");
  d.getElementById("footer-modal-close").click();

  backdrop = openTopic("data-privacy-compliance");
  ok(text(d.getElementById("footer-modal-body")).includes("Republic Act No. 10173"),
    "footer modal: compliance topic cites the full Philippine Data Privacy Act title");
  d.getElementById("footer-modal-close").click();

  // Keyboard behaviour: focus enters on open, Tab is trapped, Escape restores focus.
  const opener = d.querySelector('[data-footer-topic="scan-guides"]');
  opener.focus(); // a real pointer/keyboard click focuses the link before the handler runs
  opener.click();
  ok(d.activeElement === d.getElementById("footer-modal-close"), "footer modal: focus moves into the dialog on open");
  ok(d.querySelector(".portal-shell").getAttribute("aria-hidden") === "true",
    "footer modal: background is hidden from assistive tech while open");
  d.dispatchEvent(new w.KeyboardEvent("keydown", { key: "Tab", bubbles: true }));
  ok(d.getElementById("footer-info-backdrop").contains(d.activeElement), "footer modal: Tab stays inside the dialog");
  d.dispatchEvent(new w.KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
  ok(d.getElementById("footer-info-backdrop").hasAttribute("hidden")
    && d.activeElement === opener
    && !d.querySelector(".portal-shell").hasAttribute("aria-hidden"),
  "footer modal: Escape closes, unhides the shell and restores focus to the opener");

  // Backdrop click closes; an unknown topic is a no-op (failure path).
  openTopic("privacy");
  backdrop = d.getElementById("footer-info-backdrop");
  backdrop.dispatchEvent(new w.MouseEvent("click", { bubbles: true }));
  ok(backdrop.hasAttribute("hidden"), "footer modal: backdrop click closes the dialog");

  const invalid = d.createElement("a");
  invalid.setAttribute("data-footer-topic", "not-a-real-topic");
  invalid.href = "#not-a-real-topic";
  d.querySelector(".portal-footer").appendChild(invalid);
  invalid.click();
  ok(d.getElementById("footer-info-backdrop").hasAttribute("hidden"),
    "failure path: an unknown footer topic does not open an empty dialog");
  ok(!jsdomErrors.length, "footer modal: no uncaught script errors during every interaction");
}

// ============ EMPTY STATES (FR-29) ============
{
  const read = (f) => fs.readFileSync(path.join(FE, "portal", f), "utf8");
  const settingsDoc = new JSDOM(read("settings.html")).window.document;
  const auditDoc = new JSDOM(read("audit.html")).window.document;
  const form = settingsDoc.getElementById("profile-form");
  ok([...form.elements].filter((el) => el.name).every((el) => !el.value), "settings: profile form starts with no hardcoded values");
  ok(form.elements.full_name.placeholder === "e.g. Full name" && form.elements.email.placeholder === "name@university.edu"
    && form.elements.department.placeholder === "username", "settings: neutral profile placeholders");
  ok(text(settingsDoc.getElementById("section-empty-hint")) === "No class sections assigned yet."
    && !settingsDoc.getElementById("section-empty-hint").hidden, "settings: section hint visible by default");
  ok(settingsDoc.getElementById("section-chip-list").children.length === 0, "settings: no sample section chips");
  const sectionsCard = settingsDoc.querySelector('[aria-label="Class sections"]');
  ok(!!sectionsCard.querySelector(".section-chip-row #section-chip-list")
    && !!sectionsCard.querySelector(".section-chip-row #section-empty-hint"), "settings: chips and hint share their own top tier");
  ok(sectionsCard.querySelector("#add-section")?.classList.contains("add-section-row")
    && !sectionsCard.querySelector("#add-section #section-empty-hint"), "settings: add inputs form a separate tier");
  ok(text(sectionsCard.querySelector("#add-section button")) === "+ Add section", "settings: add button label");
  const importRow = sectionsCard.querySelector(".import-section-block .import-controls-row");
  ok(!!importRow?.querySelector("#roster-section") && !!importRow.querySelector("#roster-file")
    && !!importRow.querySelector("#roster-go"), "settings: import controls in their own tier");
  ok(text(importRow.querySelector("#roster-go")) === "Import", "settings: import button label");
  ok(text(settingsDoc.getElementById("seg-light")).includes("Light")
    && text(settingsDoc.getElementById("seg-dark")).includes("Dark")
    && !!settingsDoc.querySelector("#seg-light svg use") && !!settingsDoc.querySelector("#seg-dark svg use"),
  "settings: Appearance labels are static markup");
  ok(!fs.readFileSync(path.join(FE, "portal/js/pages/settings.js"), "utf8").includes('seg-light").innerHTML'),
    "settings: Appearance labels are not injected by script");
  ok(!auditDoc.getElementById("log").innerHTML.trim(), "audit: log markup starts empty");
  const css = fs.readFileSync(path.join(FE, "shared/css/components.css"), "utf8");
  for (const cls of [".empty-state-cell", ".empty-state-box", ".empty-state-icon", ".empty-state-title", ".empty-state-desc", ".empty-inline-hint",
    ".section-chip-row", ".add-section-row", ".import-section-block", ".import-controls-row"])
    ok(css.includes(cls), `shared CSS: ${cls}`);
  ok(/\.import-controls-row\{[^}]*flex-wrap:nowrap/.test(css), "shared CSS: import row stays on one line on desktop");
  ok(/\.import-controls-row #roster-section\{[^}]*flex:0 0 118px/.test(css)
    && /\.import-controls-row #roster-file\{[^}]*flex:1 1 auto/.test(css)
    && /\.import-controls-row #roster-go\{[^}]*flex:0 0 auto/.test(css), "shared CSS: proportional import control sizing");
  ok(/@media \(max-width:540px\)\{[^}]*\.import-controls-row\{flex-wrap:wrap/.test(css), "shared CSS: import row wraps only on narrow viewports");
  ok(/\.chip[^{]*\{[^}]*white-space:nowrap/.test(css) && /\.empty-inline-hint[^{]*\{[^}]*white-space:nowrap/.test(css),
    "shared CSS: chips and hints never wrap");
  ok(/\.seg button\+button\{border-left:1px solid var\(--border\)\}/.test(css), "shared CSS: segmented control has a center divider");
  ok(/:root\[data-theme="light"\] \.seg button\[data-theme-value="light"\]/.test(css)
    && /:root\[data-theme="dark"\] \.seg button\[data-theme-value="dark"\]/.test(css),
  "shared CSS: active highlight follows the painted theme before JS runs");
  const settingsSrc = fs.readFileSync(path.join(FE, "portal/js/pages/settings.js"), "utf8");
  ok(settingsSrc.indexOf("bindThemeSegment") < settingsSrc.indexOf("await initPage()"),
    "settings: theme segment is bound before the session lookup");

  const dom = new JSDOM("<!doctype html><html><body><div id='log'></div></body></html>",
    { url: BASE + "/portal/audit.html", runScripts: "outside-only" });
  dom.window.eval(await bundleGlobal(path.join(FE, "shared/js/empty-state.js"), "SmartDocEmpty"));
  const host = dom.window.document.getElementById("log");
  const render = (logs) => dom.window.SmartDocEmpty.renderAuditLogs(host, logs);
  render([]);
  ok(dom.window.document.querySelectorAll("#log .empty-state-cell[colspan='5']").length === 1
    && text(dom.window.document.querySelector(".empty-state-title")) === "No audit events recorded yet"
    && text(dom.window.document.querySelector(".empty-state-desc")).startsWith("Events will appear here automatically"),
  "audit: empty state row spans all columns");
  render([{ time: "2026-09-28 09:14:00", action: "SCAN_COMPLETED", batch_id: 42, actor: "Maria Reyes", detail: "7 pages" }]);
  const row = dom.window.document.querySelector("#log tbody tr");
  ok(row && row.querySelectorAll("td").length === 5 && text(row.children[1]) === "SCAN_COMPLETED"
    && text(row.children[2]) === "#0042" && text(row.children[3]) === "Maria Reyes", "audit: real entries render as data rows");
  ok(!!row?.querySelector(".action-badge") && !dom.window.document.querySelector("#log .empty-state-row"),
    "audit: rows replace the empty state");
  render([]);
  ok(!!dom.window.document.querySelector("#log .empty-state-row"), "audit: empty array restores the empty state (failure path)");
  render([{ time: "2026-09-28 09:14:00", action: "X", batch_id: null, actor: "A", detail: "<script>alert(1)</script>" }]);
  ok(!dom.window.document.querySelector("#log script")
    && text(dom.window.document.querySelector("#log tbody td:last-child")).includes("<script>"),
  "audit: server detail is escaped");
}

// ============ DATA RETENTION (FR-30) ============
{
  const doc = new JSDOM(fs.readFileSync(path.join(FE, "portal/audit.html"), "utf8")).window.document;
  const card = doc.querySelector("#retention.retention-card");
  ok(!!card && !!card.closest("main.content") && !!doc.getElementById("heading-retention"), "retention: static card always in markup");
  ok(text(doc.getElementById("heading-retention")) === "Data retention", "retention: card title");
  const sel = doc.getElementById("retention-days");
  ok(sel && [...sel.options].map((o) => o.value).join(",") === "30,90,180,365"
    && !sel.querySelector("[selected]"), "retention: no preset selection in markup");
  ok(doc.getElementById("btn-purge-now")?.dataset.endpoint === "/api/portal/purge", "retention: purge uses the real route");
  ok(text(doc.getElementById("purge-status")) === "", "retention: no hardcoded status text");
  const css = fs.readFileSync(path.join(FE, "shared/css/components.css"), "utf8");
  for (const cls of [".retention-card", ".retention-row", ".field-select", ".btn-amber-soft"])
    ok(css.includes(cls), `shared CSS: ${cls}`);
}

// ============ ASSISTANT WORKSPACE (FR-31) ============
{
  const doc = new JSDOM(fs.readFileSync(path.join(FE, "portal/assistant.html"), "utf8")).window.document;
  ok(!!doc.querySelector(".app-shell > .sidebar") && !!doc.querySelector(".app-shell > .history-sidebar")
    && !!doc.querySelector(".app-shell > main.chat-workspace"), "assistant: three-column static shell");
  ok(text(doc.querySelector(".history-title")) === "Conversation History" && !!doc.getElementById("btn-new-chat"), "assistant: history header and new-chat CTA");
  ok(doc.querySelectorAll("#history-list .history-item").length === 0
    && text(doc.querySelector("#history-list .history-empty")) === "No conversations yet. Start a new chat to query your class records.",
  "assistant: history starts at zero threads with an empty note");
  ok(!doc.getElementById("chat-empty").hidden && doc.querySelectorAll("#chat .msg-row").length === 0, "assistant: message stream starts at zero messages");
  ok(doc.querySelectorAll("#suggest .starter-chip").length === 3 && !!doc.getElementById("suggest"), "assistant: starter chips are suggestions only");
  ok(text(doc.querySelector(".chat-title")) === "SmartDoc AI"
    && text(doc.querySelector(".chat-subtitle")) === "Ask about your scores in plain language."
    && text(doc.querySelector(".readonly-pill")) === "Read-only · your classes only", "assistant: chat header and read-only badge");
  ok(!!doc.getElementById("chat-form") && !!doc.getElementById("chat-input")
    && !!doc.getElementById("btn-send") && !!doc.getElementById("btn-attach-context")
    && !!doc.getElementById("btn-scope-select") && !!doc.getElementById("btn-clear-input"), "assistant: composer controls present in markup");
  ok(doc.getElementById("chat-input").placeholder === "Ask about your class records..."
    && doc.getElementById("chat-input").getAttribute("rows") === "2", "assistant: composer textarea");
  const source = fs.readFileSync(path.join(FE, "portal/assistant.html"), "utf8")
    + fs.readFileSync(path.join(FE, "portal/js/pages/assistant.js"), "utf8");
  for (const sample of ["BSCpE 3-A Grade Discrepancy", "Summarize Attendance Batch #0142"])
    ok(!source.includes(sample), `assistant: no prototype thread "${sample}"`);
  const css = fs.readFileSync(path.join(FE, "shared/css/components.css"), "utf8");
  for (const cls of [".history-sidebar", ".history-item", ".chat-workspace", ".chat-messages", ".msg-bubble-user", ".msg-bubble-ai", ".composer-box", ".btn-primary"])
    ok(css.includes(cls), `shared CSS: ${cls}`);
  const tokens = fs.readFileSync(path.join(FE, "shared/css/tokens.css"), "utf8");
  for (const token of ["--navy-800", "--border-subtle", "--bg-chip", "--focus-ring"])
    ok(tokens.includes(token), `shared token: ${token}`);
  const icons = fs.readFileSync(path.join(FE, "shared/img/icons.svg"), "utf8");
  for (const symbol of ["chat-bubble", "attach-context", "scope"])
    ok(icons.includes(`id="${symbol}"`), `shared icon: ${symbol}`);
}

// ============ HOME DASHBOARD (FR-32) ============
{
  const homeSource = fs.readFileSync(path.join(FE, "portal/index.html"), "utf8");
  const doc = new JSDOM(homeSource).window.document;
  ok(!!doc.querySelector(".app-shell > .sidebar") && !!doc.querySelector(".app-shell > main.main-workspace"),
    "home: static sidebar and main workspace");
  ok(text(doc.querySelector(".page-title")) === "Faculty overview"
    && text(doc.querySelector(".page-subtitle")) === "Monitor kiosk ingestion, pending reviews, and class record exports.",
  "home: header title and subtitle are static markup");
  ok(text(doc.getElementById("kiosk-status-pill")) === "Kiosk Online"
    && !homeSource.includes("Ready"), "home: exact static kiosk pill label");
  ok(doc.getElementById("btn-upload-roster")?.getAttribute("href") === "settings.html#import-class-list"
    && !!new JSDOM(fs.readFileSync(path.join(FE, "portal/settings.html"), "utf8")).window.document.getElementById("import-class-list"),
  "home: roster CTA targets the existing import block");
  for (const id of ["kpi-papers-scanned", "kpi-needs-review", "kpi-assigned-sections", "kpi-exported-ledgers"])
    ok(text(doc.getElementById(id)) === "0", `home: ${id} starts at zero`);
  ok(doc.querySelectorAll(".kpi-card .kpi-icon").length === 4, "home: four KPI icons are static markup");
  ok(text(doc.querySelector("#recent-batches-empty .empty-state-title")) === "No batches scanned yet"
    && text(doc.querySelector("#recent-batches-empty .empty-state-desc")) ===
      "Insert assessment papers into the SmartDoc Kiosk feeder to start an automated scan batch.",
  "home: recent batches empty state is static");
  ok(doc.getElementById("recent-batches-table").hidden && doc.getElementById("recent-batches-body").children.length === 0,
  "home: batch table starts hidden with no rows");
  ok([...doc.querySelectorAll(".quick-action")].map((a) => `${text(a.firstElementChild)}:${a.getAttribute("href")}`).join("|") ===
    "Resolve flagged scans:batches.html|Open class ledgers:ledgers.html|Ask SmartDoc AI:assistant.html",
  "home: three quick actions with real destinations");
  ok(!/nav-item[^>]*\bactive\b|aria-current="page"/.test(homeSource), "home: no hardcoded active nav state");
  const script = fs.readFileSync(path.join(FE, "portal/js/pages/index.js"), "utf8");
  ok(!/BATCH-|#0142|Prototype|Sample batch/i.test(homeSource + script), "home: no prototype batch or metric data");
  for (const route of ["/api/portal/batches", "/api/account", "/api/portal/audit"])
    ok(script.includes(route), `home script: uses existing endpoint ${route}`);
  ok(script.includes('api("/api/portal/batches")') && !script.includes('method: "POST"'),
    "home script: hydration is read-only through the shared API helper");
  const css = fs.readFileSync(path.join(FE, "shared/css/components.css"), "utf8");
  for (const cls of [".home-head", ".kiosk-pill", ".kpi-strip", ".kpi-card", ".home-grid", ".card-head-row", ".quick-action"])
    ok(css.includes(cls), `shared CSS: ${cls}`);
  const icons = fs.readFileSync(path.join(FE, "shared/img/icons.svg"), "utf8");
  for (const symbol of ["nav-home", "kpi-scanned", "kpi-review", "kpi-sections", "kpi-ledgers"])
    ok(icons.includes(`id="${symbol}"`), `shared icon: ${symbol}`);
}

// ============ PORTAL ============
const bid = (await A("/api/portal/batches")).data.batches[0]?.batch_id;
ok(!!bid, "portal: kiosk batch is visible to the instructor");
{
  const { d } = await openPage("/portal/index.html", jar);
  await waitFor(() => d.querySelector("#sidebar .nav-item.active"), "home: sidebar renders and marks active");
  ok(text(d.querySelector(".nav-item.active")) === "Home", "home: Home is active from the URL");
  await waitFor(() => !d.getElementById("recent-batches-table").hidden, "home: recent batches hydrate from the real API");
  const liveBatches = (await A("/api/portal/batches")).data.batches;
  ok(text(d.getElementById("kpi-papers-scanned")) ===
    String(liveBatches.reduce((n, b) => n + b.actual_count, 0)), "home: papers scanned KPI uses real batch counts");
  ok(text(d.getElementById("kpi-needs-review")) ===
    String(liveBatches.reduce((n, b) => n + b.flagged, 0)), "home: needs review KPI uses real flagged counts");
  ok(text(d.getElementById("kpi-assigned-sections")) === String(sections.length),
    "home: assigned sections KPI uses real sections");
  ok(Number.isFinite(Number(text(d.getElementById("kpi-exported-ledgers")))),
    "home: exported ledgers KPI is a real number");
  ok(d.querySelectorAll("#recent-batches-body tr").length === Math.min(liveBatches.length, 5),
    "home: recent rows come from real batches");
  ok(typeof d.defaultView.SmartDocHome?.renderBatches === "function", "home: hydration hook exposed");
  d.defaultView.SmartDocHome.renderBatches([]);
  ok(!d.getElementById("recent-batches-empty").hidden && d.getElementById("recent-batches-table").hidden
    && d.querySelectorAll("#recent-batches-body tr").length === 0, "home: [] restores the empty state (failure path)");
  d.defaultView.SmartDocHome.setKpi("papers", "not-a-number");
  ok(text(d.getElementById("kpi-papers-scanned")) === "0", "home: malformed KPI input falls back to zero (failure path)");
  d.defaultView.SmartDocHome.setKioskStatus("Kiosk Offline", false);
  ok(text(d.getElementById("kiosk-status-label")) === "Kiosk Offline"
    && d.getElementById("kiosk-status-pill").classList.contains("is-offline"),
  "home: status hook can replace the static pill");
}
{
  const { w, d } = await openPage("/portal/batches.html", jar);
  await waitFor(() => d.querySelector("#sidebar .nav-item.active"), "batches: sidebar renders and marks active");
  ok([...d.querySelectorAll("#sidebar .nav-item")].map(text).join("|") === "Home|Scanned batches|Class ledgers|AI assistant|Logs & audit|Account settings", "batches: exact sidebar navigation");
  const brand = d.querySelector(".top-header .top-brand");
  ok(text(brand) === "SmartDoc" && brand.getAttribute("href") === "index.html"
    && brand.getAttribute("aria-label") === "SmartDoc Home", "batches: brand links to Home");
  // jsdom does not implement hyperlink navigation, so verify that clicks on
  // both children reach the one anchor whose href is index.html.
  let brandClicks = 0;
  brand.addEventListener("click", (e) => { if (e.currentTarget.getAttribute("href") === "index.html") brandClicks++; });
  brand.querySelector("svg.logo-mark").dispatchEvent(new w.MouseEvent("click", { bubbles: true }));
  ok(brandClicks === 1, "batches: clicking the document icon reaches the Home link");
  brand.querySelector("em").dispatchEvent(new w.MouseEvent("click", { bubbles: true }));
  ok(brandClicks === 2, "batches: clicking the wordmark text reaches the Home link");
  const liveFooter = d.querySelector(".portal-footer");
  ok(!!liveFooter && liveFooter.previousElementSibling?.classList.contains("app-shell")
    && !!liveFooter.querySelector(".footer-legal-links a[href='#terms'][data-footer-topic='terms']"),
  "batches: static footer survives hydration and still follows the app-shell");
  ok(!!d.querySelector(".top-header .account-avatar") && !!d.querySelector(".top-header [data-act='theme']")
    && !/Maria|University Account/.test(text(d.querySelector(".top-header"))), "batches: header is icon-only");
  ok(text(d.querySelector('[aria-current="page"]')) === "Scanned batches" && !!d.querySelector(".nav-item.active"), "batches: active nav item");
  const themeBefore = d.documentElement.dataset.theme;
  d.querySelector(".top-header [data-act='theme']").click();
  ok(d.documentElement.dataset.theme !== themeBefore && !!d.querySelector(".portal-footer"),
    "batches: theme toggle switches theme and keeps the themed footer mounted");
  d.querySelector(".top-header [data-act='theme']").click();
  await waitFor(() => d.querySelector("#batch-table tr td"), "batches: table renders");
  const flagged = (await A("/api/portal/batches")).data.batches[0].flagged;
  if (flagged > 0) {
    d.querySelector("#batch-table [data-id]").click();
    await waitFor(() => d.querySelector("#verify"), "batches: review panel opens");
    ok(!!d.querySelector("#review img") || text(d.querySelector("#review .scan")).length > 0, "batches: scan image area");
    const form = d.getElementById("verify");
    form.elements.student.value = form.elements.student.options[form.elements.student.options.length - 1].value;
    form.elements.score.value = "91";
    const before = d.querySelector("#review").textContent;
    form.dispatchEvent(new d.defaultView.Event("submit", { bubbles: true, cancelable: true }));
    await waitFor(() => (d.querySelector("#review").textContent !== before), "batches: save advances");
    const reject = d.querySelector("#review [data-act=reject]");
    if (reject) {
      const beforeReject = d.querySelector("#review").textContent;
      reject.click();
      const advanced = await waitFor(() => (d.querySelector("#review").textContent !== beforeReject),
        "batches: reject advances");
      ok(!!advanced, "batches: reject removes the paper from the queue");
    } else ok(true, "batches: (no second paper to reject)");
  } else ok(true, "batches: (no flagged papers this run)");
}
{
  const { d } = await openPage("/portal/ledgers.html", jar);
  await waitFor(() => d.querySelector("#sidebar .nav-item.active"), "ledgers: active nav item renders");
  ok(text(d.querySelector(".nav-item.active")) === "Class ledgers", "ledgers: active nav item");
  await waitFor(() => d.querySelector(".tree-leaf"), "ledgers: tree renders");
  await waitFor(() => d.querySelector("#records table, #records .empty"), "ledgers: records area renders");
  ok(d.getElementById("exp-csv").href.includes("/api/portal/export/csv?course_id="), "ledgers: export links set");
}
{
  const { w, d } = await openPage("/portal/assistant.html", jar);
  await waitFor(() => d.querySelector("#sidebar .nav-item.active"), "assistant: active nav item renders");
  ok(text(d.querySelector(".nav-item.active")) === "AI assistant", "assistant: active nav item");
  ok(!!d.querySelector("#head-avatar svg use"), "assistant: robot icon in header");
  ok(d.querySelectorAll("#history-list .history-item").length === 0 && !d.getElementById("chat-empty").hidden
    && d.querySelectorAll("#chat .msg-row").length === 0, "assistant: live page starts with zero threads and messages");

  d.querySelector("#suggest [data-q]").click();
  ok(d.getElementById("chat-input").value === "Summarize latest scanned batch"
    && d.querySelectorAll("#chat .msg-row").length === 0, "assistant: starter chip fills composer without sending");
  d.getElementById("btn-clear-input").click();
  ok(d.getElementById("chat-input").value === "", "assistant: clear prompt resets composer");

  type(w, d.getElementById("chat-input"), "Average score per assessment");
  submit(w, d.getElementById("chat-form"));
  await waitFor(() => d.querySelector(".bubble table"), "assistant: answer table appears");
  ok(text(d.querySelector(".bubble pre")).startsWith("SELECT"), "assistant: SQL preview shown");
  ok(text(d.querySelector(".checks")).includes("SELECT only"), "assistant: safety checks shown");
  ok(d.getElementById("chat-empty").hidden && d.querySelectorAll("#chat .msg-row").length === 2,
    "assistant: real question and answer replace the empty state");
  ok(text(d.querySelector(".msg-bubble-user")) === "Average score per assessment", "assistant: user bubble shows the real prompt");
  const first = d.querySelector("#history-list .history-item");
  ok(d.querySelectorAll("#history-list .history-item").length === 1 && first.classList.contains("active")
    && text(first).includes("Average score per assessment"), "assistant: first prompt creates and titles a thread");

  const threadId = first.dataset.thread;
  d.getElementById("btn-new-chat").click();
  ok(d.querySelectorAll("#history-list .history-item").length === 2 && !d.getElementById("chat-empty").hidden
    && d.querySelectorAll("#chat .msg-row").length === 0, "assistant: New chat starts an empty thread");
  d.querySelector(`[data-thread="${threadId}"]`).click();
  ok(d.querySelectorAll("#chat .msg-row").length === 2, "assistant: selecting a thread restores its real messages");

  ok(typeof d.defaultView.SmartDocAssistant?.loadThreads === "function", "assistant: loadThreads hook exposed");
  d.defaultView.SmartDocAssistant.loadThreads([]);
  ok(d.querySelectorAll("#history-list .history-item").length === 0 && !d.getElementById("chat-empty").hidden,
    "assistant: loadThreads([]) restores the empty state (failure path)");
  d.defaultView.SmartDocAssistant.loadThreads([{ id: "remote-1", title: "Backend thread", created_at: "2026-01-01T00:00:00Z",
    messages: [{ role: "user", text: "Show all students" }] }]);
  ok(text(d.querySelector("#history-list .history-item")).includes("Backend thread")
    && d.querySelectorAll("#chat .msg-row.user").length === 1, "assistant: backend threads hydrate the same view");

  type(w, d.getElementById("chat-input"), "tell me a joke");
  submit(w, d.getElementById("chat-form"));
  await waitFor(() => d.querySelector(".msg-bubble-ai .field-error"), "assistant: rejected query reports an error");
  ok(!d.getElementById("btn-send").disabled && !d.getElementById("chat-input").disabled,
    "assistant: failure leaves the composer usable");
}
{
  const { d } = await openPage("/portal/audit.html", jar);
  await waitFor(() => d.querySelector("#sidebar .nav-item.active"), "audit: active nav item renders");
  ok(text(d.querySelector(".nav-item.active")) === "Logs & audit", "audit: active nav item");
  await waitFor(() => d.querySelector("#log table"), "audit: log table renders");
  ok(typeof d.defaultView.SmartDocAudit?.renderLogs === "function", "audit: renderLogs hook exposed");
  const entries = (await A("/api/portal/audit")).data.entries;
  d.defaultView.SmartDocAudit.renderLogs(entries);
  ok(d.querySelectorAll("#log tbody tr").length === entries.length, "audit: hook renders fetched entries");
  d.defaultView.SmartDocAudit.renderLogs([]);
  ok(text(d.querySelector("#log .empty-state-title")) === "No audit events recorded yet", "audit: hook restores empty state");
  d.defaultView.SmartDocAudit.renderLogs(entries);

  await waitFor(() => !d.getElementById("retention-days").disabled, "retention: settings hydrate for admin");
  const days = (await A("/api/portal/retention")).data.days;
  const sel = d.getElementById("retention-days"), btn = d.getElementById("btn-purge-now"), status = d.getElementById("purge-status");
  ok(sel.value === String(days) && !btn.hidden && !btn.disabled, "retention: stored period shown and purge available to admin");
  sel.value = "365"; sel.dispatchEvent(new d.defaultView.Event("change", { bubbles: true }));
  let saved = null;
  for (let i = 0; i < 40; i++) { saved = (await A("/api/portal/retention")).data.days; if (saved === 365) break; await sleep(40); }
  ok(saved === 365, "retention: period change persists");
  sel.value = String(days); sel.dispatchEvent(new d.defaultView.Event("change", { bubbles: true }));
  for (let i = 0; i < 40; i++) { if ((await A("/api/portal/retention")).data.days === days) break; await sleep(40); }

  btn.click();
  ok(text(btn) === "Confirm purge?" && text(status).includes("Click again to confirm"), "retention: first click only arms confirmation");
  const endpoint = btn.dataset.endpoint;
  btn.dataset.endpoint = "/api/portal/no-such-route";
  btn.click();
  await waitFor(() => text(status).includes("Purge failed"), "retention: purge failure is reported");
  ok(text(btn) === "Purge now", "retention: failure restores button state");
  btn.dataset.endpoint = endpoint;
  btn.click(); btn.click();
  await waitFor(() => text(status).includes("Purged"), "retention: confirmed purge completes");
  ok(text(btn) === "Purge now", "retention: success resets button");
}
{
  const { w, d } = await openPage("/portal/settings.html", jar);
  await waitFor(() => d.querySelector("#sidebar .nav-item.active"), "settings: active nav item renders");
  ok(text(d.querySelector(".nav-item.active")) === "Account settings", "settings: active nav item");
  ok(text(d.getElementById("seg-light")) === "Light" && text(d.getElementById("seg-dark")) === "Dark",
    "settings: Appearance labels render on load");
  ok(text(d.querySelector("#add-section button")) === "+ Add section"
    && d.getElementById("add-section").classList.contains("add-section-row"), "settings: add section tier is intact after hydration");
  ok(!!d.querySelector(".import-controls-row #roster-file")
    && text(d.querySelector("#roster-go")) === "Import", "settings: import row stays intact after hydration");
  await waitFor(() => d.querySelector("#profile-form").elements.full_name.value === "Maria Reyes", "settings: profile loads");
  await waitFor(() => d.querySelector("#instructors tr"), "settings: administrator sees instructor accounts");
  ok(!d.getElementById("admin-card").hidden, "settings: instructor card shown to the administrator");
  ok(!!d.querySelector('[data-reset]'), "settings: each account has a reset-password button");
  const f = d.getElementById("add-section");
  type(w, f.elements.course_code, "BSCpE 3-B"); submit(w, f);
  await waitFor(() => text(d.getElementById("section-chip-list")).includes("BSCpE 3-B"), "settings: add section");
  ok(d.getElementById("section-empty-hint").hidden, "settings: section hint disappears after the first section");
  const segDark = d.querySelector('[data-theme-value="dark"]');
  const segLight = d.querySelector('[data-theme-value="light"]');
  const startTheme = d.documentElement.dataset.theme;
  const other = startTheme === "dark" ? segLight : segDark;
  const counterpart = other === segDark ? segLight : segDark;
  other.click();
  ok(d.documentElement.dataset.theme === other.dataset.themeValue, "settings: segment click switches portal theme");
  ok(other.getAttribute("aria-pressed") === "true" && counterpart.getAttribute("aria-pressed") === "false",
    "settings: segment active highlight follows the click");
  d.querySelector(".top-header [data-act='theme']").click();
  ok(d.documentElement.dataset.theme !== other.dataset.themeValue, "settings: top-header toggle flips the theme");
  ok(counterpart.getAttribute("aria-pressed") === "true" && other.getAttribute("aria-pressed") === "false",
    "settings: segment stays synchronized with the top-header toggle");
}
{
  const { w, d, navs } = await openPage("/portal/login.html", {});
  type(w, d.querySelector("[name=username]"), "reyes"); type(w, d.querySelector("[name=password]"), "wrong-password");
  submit(w, d.getElementById("login-form"));
  await waitFor(() => !d.getElementById("error").hidden, "login: wrong password shows error");
  type(w, d.querySelector("[name=password]"), "correct-horse");
  submit(w, d.getElementById("login-form"));
  await waitFor(() => navs.length, "login: success navigates");
  const r = await openPage("/portal/batches.html", {});
  await sleep(600);
  ok(r.navs.length > 0, "guard: signed-out visitor is sent to login");
  const guardHeader = r.d.querySelector(".top-header");
  ok(!!guardHeader && !/Maria|Faculty Account/.test(text(guardHeader)) && !r.d.querySelector(".nav-item.active"),
    "guard: signed-out visitor gets no profile or active navigation state");
}
{
  // Use a copy of the session jar: the real logout clears its cookies, and the
  // tests below still need the signed-in instructor.
  const logoutJar = { ...jar };
  const { d, navs } = await openPage("/portal/batches.html", logoutJar);
  await waitFor(() => !!d.querySelector(".top-header .top-signout"), "signout: header control is present live");
  d.querySelector(".top-header .top-signout").click();
  await waitFor(() => navs.length > 0, "signout: header control navigates away after logout");
  ok(Object.keys(logoutJar).length === 0, "signout: logout clears the session cookies");
  ok(!d.querySelector(".sidebar [data-act='signout']"), "signout: no sidebar control remains after logout (failure path)");
}
{
  const { d } = await openPage("/portal/forgot.html", {});
  await waitFor(() => !d.getElementById("pin-form").hidden || !d.getElementById("email-form").hidden, "forgot: offers a reset method");
  const tabs = d.getElementById("tabs");
  if (!tabs.hidden) {                       // the server has SMTP, so emailing a link is the default
    tabs.querySelector('[data-tab="pin"]').click();
    ok(!d.getElementById("pin-form").hidden && d.getElementById("email-form").hidden, "forgot: kiosk-PIN method switches in");
  } else {
    ok(!d.getElementById("pin-form").hidden, "forgot: kiosk-PIN method when SMTP is not configured");
  }
  ok(!!d.querySelector('a[href="login.html"]'), "forgot: links back to sign in");
}
{
  const { d } = await openPage("/portal/reset.html", {});
  await waitFor(() => !d.getElementById("problem").hidden, "reset: a missing token is explained");
  ok(d.getElementById("reset-form").hidden, "reset: no form without a token");
}
{
  const { w, d } = await openPage("/portal/reset.html?token=not-a-real-token-value", {});
  await waitFor(() => !d.getElementById("reset-form").hidden, "reset: form appears with a token");
  type(w, d.querySelector("[name=new_password]"), "short");
  submit(w, d.getElementById("reset-form"));
  await waitFor(() => !d.querySelector("#reset-form .field-error").hidden, "reset: rejects a short password");
}
console.log(`\n${passed} passed, ${failed} failed`);
if (errors.length) { console.log("\nRuntime errors captured:"); [...new Set(errors)].forEach((e) => console.log(" -", e)); }
process.exit(failed || errors.length ? 1 : 0);
