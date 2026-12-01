/* Shared setup for the signed-out portal pages (sign in, register, forgot, reset). */
import { wordmark } from "../../shared/js/dom.js";
import { mountAuthArt } from "./auth-art.js";

export function initAuthPage() {
  mountAuthArt();                       // no-op on pages without the illustration
  const brand = document.getElementById("brand");
  if (brand) brand.innerHTML = wordmark();
}
