/* Faculty overview: a static shell hydrated only from existing portal APIs.
   No counters or batch rows are seeded; an API failure leaves the zeros and
   the empty state visible rather than inventing data. */
import { api } from "../../../shared/js/api.js";
import { toast } from "../../../shared/js/ui.js";
import { initPage } from "../layout.js";

await initPage();

const KPIS = {
  papers: document.getElementById("kpi-papers-scanned"),
  review: document.getElementById("kpi-needs-review"),
  sections: document.getElementById("kpi-assigned-sections"),
  exports: document.getElementById("kpi-exported-ledgers"),
};
const empty = document.getElementById("recent-batches-empty");
const table = document.getElementById("recent-batches-table");
const body = document.getElementById("recent-batches-body");

function setKpi(name, value) {
  const el = KPIS[name];
  const number = Number(value);
  if (el) el.textContent = String(Number.isFinite(number) && number >= 0 ? Math.trunc(number) : 0);
}

function renderBatches(batches) {
  const rows = Array.isArray(batches) ? batches.slice(0, 5) : [];
  body.replaceChildren();
  empty.hidden = rows.length > 0;
  table.hidden = rows.length === 0;
  for (const batch of rows) {
    const tr = document.createElement("tr");
    const cells = [
      `#${batch.batch_id ?? ""}`,
      batch.course_code || "—",
      String(batch.actual_count ?? 0),
      batch.status || "—",
    ];
    for (const value of cells) {
      const td = document.createElement("td");
      td.textContent = value;          // textContent keeps server values inert
      tr.append(td);
    }
    body.append(tr);
  }
}

/* There is no kiosk heartbeat endpoint yet. The pill is a static shell label;
   a future status feed can call this instead of rewriting the page. */
function setKioskStatus(label, online = true) {
  const text = document.getElementById("kiosk-status-label");
  const pill = document.getElementById("kiosk-status-pill");
  if (text) text.textContent = String(label);
  pill?.classList.toggle("is-offline", !online);
}

async function load() {
  try {
    const [batchData, account] = await Promise.all([
      api("/api/portal/batches"),
      api("/api/account"),
    ]);
    const batches = Array.isArray(batchData.batches) ? batchData.batches : [];
    const count = (key) => batches.reduce((sum, b) => sum + (Number(b[key]) || 0), 0);
    setKpi("papers", count("actual_count"));
    setKpi("review", count("flagged"));
    setKpi("sections", Array.isArray(account.sections) ? account.sections.length : 0);
    renderBatches(batches);

    // Exports are only recorded in the audit trail; the latest-200 window is
    // the real data available, so the KPI counts EXPORT entries in that window.
    try {
      const { entries } = await api("/api/portal/audit");
      setKpi("exports", Array.isArray(entries) ? entries.filter((e) => e.action === "EXPORT").length : 0);
    } catch { setKpi("exports", 0); }
  } catch {
    toast("Could not refresh the overview. Showing recorded zeros.", "warn");
  }
}

window.SmartDocHome = { setKpi, renderBatches, setKioskStatus, load };

load();
