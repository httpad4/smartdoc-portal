/* Account settings: profile, security, class sections, class lists, appearance. */
import { api } from "../../../shared/js/api.js";
import { $, esc, icon } from "../../../shared/js/dom.js";
import { setFieldError } from "../../../shared/js/forms.js";
import { bindThemeSegment } from "../../../shared/js/theme.js";
import { confirmDialog, toast } from "../../../shared/js/ui.js";
import { initPage } from "../layout.js";

// Bind the Appearance control before the session lookup, matching the sidebar's
// pre-network binding: a slow or failed /api/auth/me must not leave the segment
// inert or visually unselected. Labels/icons are static markup and paint early.
bindThemeSegment($("[data-theme-seg]"));

await initPage();

async function load() {
  const { user, sections } = await api("/api/account");
  const p = $("#profile-form");
  p.elements.full_name.value = user.full_name; p.elements.email.value = user.email; p.elements.department.value = user.department;
  drawSections(sections);
  if (user.role === "admin") await drawInstructors();
}

/* ---------- administrator: instructor accounts ---------- */
async function drawInstructors() {
  const { instructors } = await api("/api/portal/instructors");
  $("#admin-card").hidden = false;
  $("#instructors").innerHTML = instructors.map((i) => `<tr>
    <td>${esc(i.full_name)}</td><td>${esc(i.username)}</td><td>${esc(i.role)}</td>
    <td><button class="btn btn-secondary btn-sm" type="button" data-reset="${i.faculty_id}" data-name="${esc(i.full_name)}">Reset password</button></td>
  </tr>`).join("");
}

function showTemporaryPassword(result) {
  const box = $("#temp-password");
  box.hidden = false;
  box.innerHTML = `<div class="mt-sm">
    <p class="mb-sm"><strong>New temporary password for ${esc(result.full_name)}</strong></p>
    <p class="muted small mb-sm">Copy it now and hand it over privately — it is not shown again.</p>
    <div class="search-row">
      <input class="input" id="temp-value" readonly value="${esc(result.password)}">
      <button class="btn btn-secondary" type="button" id="temp-copy">Copy</button>
    </div>
  </div>`;
  $("#temp-copy").addEventListener("click", async () => {
    try { await navigator.clipboard.writeText(result.password); toast("Temporary password copied."); }
    catch { $("#temp-value").select(); toast("Press Ctrl+C to copy.", "warn"); }
  });
  $("#temp-value").select();
}

$("#instructors").addEventListener("click", async (e) => {
  const button = e.target.closest("[data-reset]");
  if (!button) return;
  const yes = await confirmDialog({
    title: `Reset the password for ${button.dataset.name}?`,
    message: "A temporary password is created and their current one stops working at once.",
    confirmLabel: "Reset password" });
  if (!yes) return;
  try { showTemporaryPassword(await api(`/api/portal/instructors/${button.dataset.reset}/reset`, { method: "POST" })); }
  catch (err) { toast(err.message, "warn"); }
});

function drawSections(sections) {
  $("#section-chip-list").innerHTML = sections.map((s) => `<span class="chip">${esc(s.course_code)} · ${s.students} students
        <button type="button" data-remove="${s.course_id}" data-name="${esc(s.course_code)}" aria-label="Remove ${esc(s.course_code)}">${icon("close")}</button></span>`).join("");
  // The inline hint owns the empty state; hide it once any real section exists.
  $("#section-empty-hint").hidden = sections.length > 0;
  $("#roster-section").innerHTML = sections.map((s) => `<option value="${s.course_id}">${esc(s.course_code)}</option>`).join("");
}

$("#profile-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const f = e.target;
  setFieldError(f, "");
  try {
    await api("/api/account/profile", { method: "PUT", body: {
      full_name: f.elements.full_name.value.trim(),
      email: f.elements.email.value.trim(),
      department: f.elements.department.value.trim() } });
    toast("Profile saved.");
  } catch (err) { setFieldError(f, err.message); }
});

$("#security-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const f = e.target;
  setFieldError(f, "");
  if (f.elements.new_pin.value && !/^\d{6}$/.test(f.elements.new_pin.value)) return setFieldError(f, "The kiosk PIN must be exactly 6 digits.");
  if (f.elements.new_password.value && f.elements.new_password.value.length < 8) return setFieldError(f, "The new password needs at least 8 characters.");
  try {
    await api("/api/account/security", { method: "PUT", body: { current_password: f.elements.current_password.value,
      new_password: f.elements.new_password.value || null, new_pin: f.elements.new_pin.value || null } });
    f.reset(); toast("Security settings updated.");
  } catch (err) { setFieldError(f, err.message); }
});

$("#add-section").addEventListener("submit", async (e) => {
  e.preventDefault();
  const f = e.target;
  try { drawSections((await api("/api/account/sections", { method: "POST", body: { course_code: f.elements.course_code.value.trim(), course_title: f.elements.course_title.value.trim() } })).sections); f.reset(); }
  catch (err) { toast(err.message, "warn"); }
});

$("#section-chip-list").addEventListener("click", async (e) => {
  const b = e.target.closest("[data-remove]");
  if (!b) return;
  const yes = await confirmDialog({ title: `Remove ${b.dataset.name}?`, message: "Its class list will be deleted. Sections with scanned records cannot be removed.", confirmLabel: "Remove section" });
  if (!yes) return;
  try { drawSections((await api(`/api/account/sections/${b.dataset.remove}`, { method: "DELETE" })).sections); }
  catch (err) { toast(err.message, "warn"); }
});

$("#roster-go").addEventListener("click", async () => {
  const file = $("#roster-file").files[0], course = $("#roster-section").value;
  if (!course) return toast("Add a section first.", "warn");
  if (!file) return toast("Choose a CSV file first.", "warn");
  if (file.size > 190000) return toast("That file is too large.", "warn");
  try {
    const r = await api(`/api/account/sections/${course}/roster`, { method: "POST", body: { csv_text: await file.text() } });
    drawSections(r.sections); $("#roster-file").value = "";
    toast(`${r.added} student${r.added === 1 ? "" : "s"} added.`);
  } catch (err) { toast(err.message, "warn"); }
});

try { await load(); }
catch (err) { toast(err.message, "warn"); }
