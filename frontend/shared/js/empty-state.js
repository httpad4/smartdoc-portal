/* Empty-state primitives and the audit-log renderer shared by portal views (FR-29).
   Rows are generated only from data passed in; the markup itself holds no sample records. */
import { esc, fmtDateTime, icon } from "./dom.js";

export const AUDIT_HEADERS = ["Time", "Action", "Batch", "By", "Detail"];

/** Centered row spanning the whole table, used while a data set is empty. */
export function emptyStateRow({ title, description, colspan = 1, iconName = "" }) {
  return `<tr class="empty-state-row"><td class="empty-state-cell" colspan="${Number(colspan) || 1}">
    <div class="empty-state-box">
      ${iconName ? icon(iconName, "empty-state-icon") : ""}
      <div class="empty-state-title">${esc(title)}</div>
      <div class="empty-state-desc">${esc(description)}</div>
    </div></td></tr>`;
}

export function emptyAuditRow() {
  return emptyStateRow({
    title: "No audit events recorded yet",
    description: "Events will appear here automatically once batches are scanned, verified, or purged.",
    colspan: AUDIT_HEADERS.length,
    iconName: "nav-audit",
  });
}

/**
 * Render portal or live audit entries into a .table-wrap element.
 * Accepts both the stored shape ({created_at, actor}) and live updates
 * ({time}); an empty or missing array restores the empty state.
 */
export function renderAuditLogs(container, logs = []) {
  if (!container) return [];
  const entries = Array.isArray(logs) ? logs : [];
  const head = `<thead><tr>${AUDIT_HEADERS.map((h) => `<th>${h}</th>`).join("")}</tr></thead>`;

  if (!entries.length) {
    container.innerHTML = `<table>${head}<tbody>${emptyAuditRow()}</tbody></table>`;
    return [];
  }

  container.innerHTML = `<table>${head}<tbody>${entries.map((e) => {
    const at = e.time ?? e.created_at ?? "";
    const batch = e.batch_id ? "#" + String(e.batch_id).padStart(4, "0") : "—";
    const badgeClass = e.action === "DATA_PURGED" ? "tag tag-warn action-badge" : "tag action-badge";
    return `<tr><td>${esc(fmtDateTime(at))}</td><td><span class="${badgeClass}">${esc(e.action)}</span></td>
      <td>${esc(batch)}</td><td>${esc(e.actor ?? "—")}</td><td>${esc(e.detail ?? "")}</td></tr>`;
  }).join("")}</tbody></table>`;
  return entries;
}
