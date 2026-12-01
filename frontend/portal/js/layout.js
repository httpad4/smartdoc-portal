/* Shared page frame: enhances the static top header and sidebar already present
   in the HTML. Every signed-in page calls initPage() after the frame has painted. */
import { api, setUnauthorizedHandler } from "../../shared/js/api.js";
import { toggleTheme } from "../../shared/js/theme.js";
import { syncActiveNav } from "./nav.js";

export async function initPage() {
  setUnauthorizedHandler(() => location.replace("login.html"));
  const sidebar = document.getElementById("sidebar");
  const topHeader = document.querySelector(".top-header");

  // Bind controls before the network call so a slow or failed session lookup
  // does not leave the already-visible frame inert. Both the theme toggle and
  // Sign out live in the top header now (FR-28); the delegation still binds
  // both roots so a future sidebar control keeps working without new wiring.
  const onControlClick = async (e) => {
    const act = e.target.closest("[data-act]")?.dataset.act;
    if (act === "theme") toggleTheme();
    if (act === "signout") { await api("/api/auth/logout", { method: "POST" }).catch(() => {}); location.href = "login.html"; }
  };
  for (const root of [topHeader, sidebar]) root?.addEventListener("click", onControlClick);

  const { user } = await api("/api/auth/me");               // 401 sends the visitor to the sign-in page
  if (sidebar) {
    // A deferred module can resume before or after DOMContentLoaded depending
    // on how long it took to load, so handle both timings.
    const markActive = () => syncActiveNav(sidebar, window.location.pathname);
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", markActive, { once: true });
    else markActive();
  }
  return user;
}
