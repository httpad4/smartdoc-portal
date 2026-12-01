/* Activity log and data-retention settings. */
import { api } from "../../../shared/js/api.js";
import { $ } from "../../../shared/js/dom.js";
import { toast } from "../../../shared/js/ui.js";
import { emptyStateRow, renderAuditLogs } from "../../../shared/js/empty-state.js";
import { initPage } from "../layout.js";

await initPage();

const logEl = $("#log");

// Public hook for live updates: the kiosk or a future poll can hand new
// entries to the same renderer the page uses, including an empty array.
const renderLogs = (logs) => renderAuditLogs(logEl, logs);
window.SmartDocAudit = { renderLogs };

async function loadLog() {
  const qs = new URLSearchParams();
  if ($("#from").value) qs.set("date_from", $("#from").value);
  if ($("#to").value) qs.set("date_to", $("#to").value);
  try {
    const { entries } = await api(`/api/portal/audit?${qs}`);
    renderLogs(entries);
  } catch (err) {
    logEl.innerHTML = `<table><tbody>${emptyStateRow({
      title: "Audit events could not be loaded", description: err.message, colspan: 5,
    })}</tbody></table>`;
  }
}

const daysSelect = $("#retention-days"), purgeBtn = $("#btn-purge-now"), purgeStatus = $("#purge-status");
let savedDays = null, confirmTimer = null;

function setPurgeStatus(message, warn = false) {
  purgeStatus.textContent = message;
  purgeStatus.classList.toggle("is-warn", warn);
}

function resetPurgeButton() {
  clearTimeout(confirmTimer);
  confirmTimer = null;
  delete purgeBtn.dataset.confirming;
  purgeBtn.textContent = "Purge now";
}

async function loadRetention() {
  const { days, can_edit } = await api("/api/portal/retention");
  savedDays = String(days);
  daysSelect.value = savedDays;               // the real configured value, never a preset in markup
  daysSelect.disabled = !can_edit;
  purgeBtn.disabled = !can_edit;
  purgeBtn.hidden = !can_edit;
  const access = $("#retention-access");
  access.hidden = can_edit;
  if (!can_edit) access.textContent = `Scan images are kept for ${days} days. Only an administrator can change this.`;
}

$("#filters").addEventListener("submit", (e) => { e.preventDefault(); loadLog(); });

daysSelect.addEventListener("change", async () => {
  const next = Number(daysSelect.value);
  try {
    await api("/api/portal/retention", { method: "PUT", body: { days: next } });
    savedDays = String(next);
    setPurgeStatus(`Raw images will be purged after ${next} days.`);
    toast("Retention period saved.");
    loadLog();
  } catch (err) {
    if (savedDays) daysSelect.value = savedDays;
    setPurgeStatus(`Could not save retention: ${err.message}`, true);
    toast(err.message, "warn");
  }
});

// Two inline steps guard an irreversible image wipe; the pending state expires
// so an old click cannot confirm a later, unrelated purge.
purgeBtn.addEventListener("click", async () => {
  if (purgeBtn.dataset.confirming !== "true") {
    purgeBtn.dataset.confirming = "true";
    purgeBtn.textContent = "Confirm purge?";
    setPurgeStatus(`This deletes raw images older than ${daysSelect.value} days. Click again to confirm.`, true);
    clearTimeout(confirmTimer);
    confirmTimer = setTimeout(resetPurgeButton, 5000);
    return;
  }
  resetPurgeButton();
  try {
    const r = await api(purgeBtn.dataset.endpoint, { method: "POST" });
    setPurgeStatus(`Purged ${r.purged} image${r.purged === 1 ? "" : "s"}.`);
    toast(`${r.purged} image${r.purged === 1 ? "" : "s"} purged.`);
    loadLog();
  } catch (err) {
    setPurgeStatus(`Purge failed: ${err.message}`, true);
    toast(err.message, "warn");
  }
});

await Promise.all([loadLog(), loadRetention()]);
