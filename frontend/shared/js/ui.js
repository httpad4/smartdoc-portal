/* Toasts and confirm dialogs, used by both UIs. */
import { esc } from "./dom.js";

function toastHost() {
  let host = document.querySelector(".toasts");
  if (!host) {
    host = document.createElement("div");
    host.className = "toasts";
    host.setAttribute("role", "status");
    document.body.append(host);
  }
  return host;
}

export function toast(message, kind = "info", ms = 3500) {
  const el = document.createElement("div");
  el.className = `toast${kind === "warn" ? " toast-warn" : ""}`;
  el.textContent = message;
  toastHost().append(el);
  setTimeout(() => el.remove(), ms);
}

/** Resolves true when the person confirms, false on cancel/Escape. */
export function confirmDialog({ title, message, confirmLabel = "Confirm", cancelLabel = "Cancel", host = document.body }) {
  return new Promise((resolve) => {
    const wrap = document.createElement("div");
    wrap.className = "backdrop";
    wrap.innerHTML = `<div class="dialog" role="alertdialog" aria-modal="true" aria-labelledby="dlg-t">
      <h2 id="dlg-t">${esc(title)}</h2><p class="muted">${esc(message)}</p>
      <div class="actions"><button class="btn" data-yes>${esc(confirmLabel)}</button>
      <button class="btn btn-secondary" data-no>${esc(cancelLabel)}</button></div></div>`;
    const previous = document.activeElement;
    const done = (value) => {
      document.removeEventListener("keydown", onKey);
      wrap.remove();
      previous?.focus?.();
      resolve(value);
    };
    const onKey = (e) => {
      if (e.key === "Escape") return done(false);
      if (e.key !== "Tab") return;
      const items = [...wrap.querySelectorAll("button, [href], input, select, textarea, [tabindex]:not([tabindex='-1'])")];
      if (!items.length) return;
      const first = items[0], last = items[items.length - 1];
      if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
    };
    wrap.addEventListener("click", (e) => {
      if (e.target.closest("[data-yes]")) done(true);
      else if (e.target.closest("[data-no]") || e.target === wrap) done(false);
    });
    document.addEventListener("keydown", onKey);
    host.append(wrap);
    wrap.querySelector("[data-yes]").focus();
  });
}
