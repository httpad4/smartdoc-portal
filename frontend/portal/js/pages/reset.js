/* Land here from the emailed reset link: ?token=... lets the person set a new password. */
import { api } from "../../../shared/js/api.js";
import { setFieldError, submitButton } from "../../../shared/js/forms.js";
import { toast } from "../../../shared/js/ui.js";
import { initAuthPage } from "../auth-page.js";

initAuthPage();

const form = document.getElementById("reset-form");
const problem = document.getElementById("problem");
const token = new URLSearchParams(location.search).get("token") || "";

if (token.length < 10) {
  problem.textContent = "This page needs the link from your reset email. Request a fresh one to continue.";
  problem.hidden = false;
} else {
  form.hidden = false;
}

form.addEventListener("submit", async (e) => {
  e.preventDefault();
  setFieldError(form, "");
  const f = form.elements;
  if (f.new_password.value.length < 8) return setFieldError(form, "The new password needs at least 8 characters.");
  if (f.new_password.value !== f.new_password2.value) return setFieldError(form, "The two passwords do not match.");
  const button = submitButton(form);
  button.disabled = true;
  try {
    await api("/api/auth/reset/confirm", { method: "POST", body: { token, new_password: f.new_password.value } });
    toast("Password changed. Sign in with it now.");
    location.href = "login.html";
  } catch (err) {
    setFieldError(form, err.message);
    button.disabled = false;
  }
});
