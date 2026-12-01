/* Light / dark mode. The choice is remembered in this browser. */
const KEY = "sd-theme";

export const getTheme = () => (document.documentElement.dataset.theme === "dark" ? "dark" : "light");

export function setTheme(theme) {
  document.documentElement.dataset.theme = theme === "dark" ? "dark" : "light";
  try { localStorage.setItem(KEY, getTheme()); } catch { /* private mode: ignore */ }
  document.dispatchEvent(new CustomEvent("themechange", { detail: getTheme() }));
}

export const toggleTheme = () => setTheme(getTheme() === "dark" ? "light" : "dark");

/** Wire up a segmented control: <div class="seg" data-theme-seg><button data-theme="light">… */
export function bindThemeSegment(container) {
  const sync = () => container.querySelectorAll("[data-theme-value]").forEach((b) =>
    b.setAttribute("aria-pressed", String(b.dataset.themeValue === getTheme())));
  container.addEventListener("click", (e) => {
    const b = e.target.closest("[data-theme-value]");
    if (b) setTheme(b.dataset.themeValue);
  });
  document.addEventListener("themechange", sync);
  sync();
}
