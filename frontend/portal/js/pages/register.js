import { api } from "../../../shared/js/api.js";
import { esc, icon } from "../../../shared/js/dom.js";
import { clearFieldError, setFieldError, submitButton } from "../../../shared/js/forms.js";
import { initAuthPage } from "../auth-page.js";

initAuthPage();

const form = document.getElementById("register-form");
const chips = document.getElementById("chips");
const sections = [];

api("/api/auth/config").then((c) => {
  document.getElementById("invite-row").hidden = !c.invite_code_required;
  if (!c.registration_open) fail("Account sign-up is closed. Ask your administrator to create your account.");
}).catch(() => {});

function fail(message) {
  setFieldError(form, message);
  form.querySelector(".field-error")?.scrollIntoView({ block: "nearest" });
}

function drawChips() {
  chips.innerHTML = sections.length
    ? sections.map((s, i) => `<span class="chip">${esc(s.course_code)}
        <button type="button" data-i="${i}" aria-label="Remove ${esc(s.course_code)}">${icon("close")}</button></span>`).join("")
    : `<span class="muted small">No sections added yet. You can also add them later in Account settings.</span>`;
}
drawChips();

function addSection() {
  const code = document.getElementById("sec-code"), title = document.getElementById("sec-title");
  const value = code.value.trim();
  if (!value) return code.focus();
  if (!sections.some((s) => s.course_code.toLowerCase() === value.toLowerCase())) {
    sections.push({ course_code: value, course_title: title.value.trim() });
  }
  code.value = title.value = "";
  drawChips();
}
document.getElementById("sec-add").addEventListener("click", addSection);
document.getElementById("sec-code").addEventListener("keydown", (e) => {
  if (e.key === "Enter") { e.preventDefault(); addSection(); }
});
chips.addEventListener("click", (e) => {
  const b = e.target.closest("[data-i]");
  if (b) { sections.splice(Number(b.dataset.i), 1); drawChips(); }
});

form.addEventListener("submit", async (e) => {
  e.preventDefault();
  clearFieldError(form);
  const f = Object.fromEntries(new FormData(form));
  if (!/^\d{6}$/.test(f.pin)) return fail("The kiosk PIN must be exactly 6 digits.");
  if (f.pin !== f.pin2) return fail("The two PINs do not match.");
  if (f.password.length < 8) return fail("The password needs at least 8 characters.");
  if (f.password !== f.password2) return fail("The two passwords do not match.");
  const button = submitButton(form);
  button.disabled = true;
  try {
    await api("/api/auth/register", { method: "POST", body: {
      full_name: f.full_name.trim(), email: f.email.trim(), username: f.username.trim(), department: f.department.trim(),
      password: f.password, pin: f.pin, invite_code: f.invite_code || "", sections } });
    location.href = "batches.html";
  } catch (err) { fail(err.message); button.disabled = false; }
});
