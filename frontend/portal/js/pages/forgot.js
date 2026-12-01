/* Forgot password: reset by emailed link or by kiosk PIN. */
import { api } from "../../../shared/js/api.js";
import { setFieldError, submitButton } from "../../../shared/js/forms.js";
import { toast } from "../../../shared/js/ui.js";
import { initAuthPage } from "../auth-page.js";

initAuthPage();

const tabs = document.getElementById("tabs");
const emailForm = document.getElementById("email-form");
const pinForm = document.getElementById("pin-form");

function select(tab) {
  for (const b of tabs.querySelectorAll("[role=tab]")) b.setAttribute("aria-selected", String(b.dataset.tab === tab));
  emailForm.hidden = tab !== "email";
  pinForm.hidden = tab !== "pin";
}

tabs.addEventListener("click", (e) => {
  const b = e.target.closest("[role=tab]");
  if (b) select(b.dataset.tab);
});

/* The emailed link only exists when the server has SMTP set up; the PIN path always works. */
api("/api/auth/config")
  .then((c) => {
    if (c.email_reset) { tabs.hidden = false; select("email"); }
    else select("pin");
  })
  .catch(() => select("pin"));

emailForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  setFieldError(emailForm, "");
  const button = submitButton(emailForm);
  button.disabled = true;
  try {
    await api("/api/auth/reset/request", { method: "POST", body: { identifier: emailForm.elements.identifier.value.trim() } });
    emailForm.innerHTML = `<p class="login-note">If that account exists, a reset link is on its way. Check your inbox and spam folder — the link expires soon, so use it straight away.</p>`;
  } catch (err) {
    setFieldError(emailForm, err.message);
    button.disabled = false;
  }
});

pinForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  setFieldError(pinForm, "");
  const f = pinForm.elements;
  if (!/^\d{6}$/.test(f.pin.value)) return setFieldError(pinForm, "The kiosk PIN must be exactly 6 digits.");
  if (f.new_password.value.length < 8) return setFieldError(pinForm, "The new password needs at least 8 characters.");
  if (f.new_password.value !== f.new_password2.value) return setFieldError(pinForm, "The two passwords do not match.");
  const button = submitButton(pinForm);
  button.disabled = true;
  try {
    await api("/api/auth/reset/pin", { method: "POST", body: {
      username: f.username.value.trim(), pin: f.pin.value, new_password: f.new_password.value } });
    toast("Password changed. Sign in with it now.");
    location.href = "login.html";
  } catch (err) {
    setFieldError(pinForm, err.message);
    button.disabled = false;
  }
});
