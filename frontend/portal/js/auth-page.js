/* Shared setup for the signed-out portal pages (sign in, register, forgot, reset). */
import { wordmark } from "../../shared/js/dom.js";
import { mountAuthArt } from "./auth-art.js";
import { mountLoginArt } from "./login-art.js";

export function initAuthPage() {
  // Sign-in uses its own kiosk illustration; forgot/reset keep the shared art.
  const art = document.getElementById("aside-art");
  if (art?.dataset.art === "signin") mountLoginArt("aside-art");
  else mountAuthArt();                  // no-op on pages without the illustration
  const brand = document.getElementById("brand");
  if (brand) brand.innerHTML = wordmark();
}
