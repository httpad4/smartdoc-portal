/* Portal navigation definitions and URL-driven active state (FR-28).
   The markup itself is static in each page so it renders before any script or
   API call; these definitions are the reference used by the UI smoke test. */
export const NAV_ITEMS = Object.freeze([
  { id: "home", label: "Home", href: "index.html", icon: "nav-home" },
  { id: "batches", label: "Scanned batches", href: "batches.html", icon: "nav-batches" },
  { id: "ledgers", label: "Class ledgers", href: "ledgers.html", icon: "nav-ledgers" },
  { id: "assistant", label: "AI assistant", href: "assistant.html", icon: "robot" },
  { id: "audit", label: "Logs & audit", href: "audit.html", icon: "nav-audit" },
  { id: "settings", label: "Account settings", href: "settings.html", icon: "nav-settings" },
]);

/**
 * Mark the link whose file matches the current path. Comparing file names (not
 * full paths) keeps the same logic under FastAPI and a static preview server.
 * `base` is injectable so the mapping can be tested without a live location.
 */
export function syncActiveNav(root, pathname, base) {
  const fileOf = (value) => String(value || "").split(/[?#]/)[0].split("/").pop();
  // A directory URL such as /portal/ serves index.html, so treat an empty
  // filename as Home rather than falling back to the old first destination.
  const current = fileOf(pathname) || "index.html";
  const from = base ?? (typeof window === "undefined" ? "http://localhost/portal/" : window.location.href);
  let active = null;
  root.querySelectorAll(".nav-item").forEach((item) => {
    let target = "";
    try { target = fileOf(new URL(item.getAttribute("href"), from).pathname); }
    catch { /* a malformed href is simply not the current destination */ }
    const match = target === current;
    item.classList.toggle("active", match);
    if (match) {
      item.setAttribute("aria-current", "page");
      active = item;
    } else {
      item.removeAttribute("aria-current");
    }
  });
  return active;
}
