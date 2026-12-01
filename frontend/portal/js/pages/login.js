// Relative imports keep this module working when the page is previewed with a
// static server; FastAPI resolves the same paths through the /shared mount.
import { api, ApiError } from "../../../shared/js/api.js";
import { clearFieldError, setFieldError, submitButton } from "../../../shared/js/forms.js";
import { initAuthPage } from "../auth-page.js";

initAuthPage();
const form = document.getElementById("login-form");

// Already signed in? Go straight to the dashboard.
api("/api/auth/me").then(() => location.replace("batches.html")).catch(() => {});
api("/api/auth/config").then((c) => { document.getElementById("register-row").hidden = !c.registration_open; }).catch(() => {});

form.addEventListener("submit", async (e) => {
  e.preventDefault();
  clearFieldError(form);
  const username = form.elements.username.value.trim();
  if (!username || !form.elements.password.value) {
    return setFieldError(form, "Enter your username and password.");
  }
  const button = submitButton(form);
  button.disabled = true;
  try {
    await api("/api/auth/login", { method: "POST", body: {
      username, password: form.elements.password.value, remember: form.elements.remember.checked } });
    location.href = "batches.html";
  } catch (err) {
    setFieldError(form, err instanceof ApiError && err.status === 429
      ? `Too many attempts. Try again in ${err.retryAfter || 60} seconds.` : err.message);
    button.disabled = false;
  }
});
