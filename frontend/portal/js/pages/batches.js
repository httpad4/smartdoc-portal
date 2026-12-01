/* Scanned batches + human-in-the-loop review (image on the left, editable fields on the right). */
import { api } from "../../../shared/js/api.js";
import { $, esc, fmtDateTime } from "../../../shared/js/dom.js";
import { toast } from "../../../shared/js/ui.js";
import { initPage } from "../layout.js";

await initPage();

const tableEl = $("#batch-table"), reviewEl = $("#review");
let batches = [], selected = null, queue = [], students = [];

const statusTag = (b) => {
  if (b.status === "in_progress") return `<span class="tag">Scanning</span>`;
  if (b.status === "aborted") return `<span class="tag tag-warn">Stopped</span>`;
  const bits = [];
  if (b.flagged) bits.push(`${b.flagged} to review`);
  if (b.rejected) bits.push(`${b.rejected} rejected`);
  return bits.length ? `<span class="tag tag-warn">${bits.join(" · ")}</span>` : `<span class="tag">All verified</span>`;
};

function drawTable() {
  if (!batches.length) { tableEl.innerHTML = `<p class="empty">No batches yet. Scan a stack of papers on the kiosk and it will appear here.</p>`; return; }
  tableEl.innerHTML = `<table><thead><tr><th>Batch</th><th>Section</th><th>Assessment</th><th>Scanned</th><th>Papers</th><th>Status</th></tr></thead><tbody>
    ${batches.map((b) => `<tr class="${b.batch_id === selected?.batch_id ? "is-selected" : ""}">
      <td><button class="link-cell" data-id="${b.batch_id}">#${String(b.batch_id).padStart(4, "0")}</button></td>
      <td>${esc(b.course_code)}</td><td>${esc(b.assessment_type)}</td><td>${fmtDateTime(b.started_at)}</td>
      <td>${b.actual_count}</td><td>${statusTag(b)}</td></tr>`).join("")}</tbody></table>`;
}

async function openBatch(id) {
  selected = batches.find((b) => b.batch_id === id);
  drawTable();
  try {
    const [pages, roster] = await Promise.all([
      api(`/api/portal/batches/${id}/pages?needs_review=true`),
      api(`/api/portal/courses/${selected.course_id}/students`)]);
    queue = pages.pages;
    students = roster.students;
    drawReview();
    reviewEl.scrollIntoView({ behavior: "smooth", block: "nearest" });
  } catch (err) { toast(err.message, "warn"); }
}

function drawReview() {
  reviewEl.hidden = false;
  const title = `#${String(selected.batch_id).padStart(4, "0")} · ${selected.course_code} · ${selected.assessment_type}`;
  if (!queue.length) {
    reviewEl.innerHTML = `<h3>${esc(title)}</h3><p class="empty">All papers in this batch are verified or rejected.</p>`;
    return;
  }
  const p = queue[0];
  const pct = Math.round((p.ocr_confidence ?? 0) * 100);
  const namePct = p.field_confidence?.name != null ? Math.round(p.field_confidence.name * 100) : null;
  const scorePct = p.field_confidence?.score != null ? Math.round(p.field_confidence.score * 100) : null;
  const reason = p.staging?.reason_code || p.validation?.reason_code || "";
  const detail = p.staging?.reason_detail || p.validation?.reason_detail || "";
  const confidenceBits = [];
  if (namePct != null) confidenceBits.push(`Name ${namePct}%`);
  if (scorePct != null) confidenceBits.push(`Score ${scorePct}%`);
  const candidates = (p.candidates || []).filter((c) => c.student_id !== p.student_id);
  reviewEl.innerHTML = `
    <div class="row-between"><h3>Review · Paper ${p.sequence_index} of ${selected.expected_count}</h3>
      <span class="tag tag-warn">OCR ${pct}%</span></div>
    <p class="muted small mb-sm">${esc(title)} · ${queue.length} left to review</p>
    ${reason ? `<p class="muted small mb-sm">Flagged: <strong>${esc(reason)}</strong>${detail ? ` — ${esc(detail)}` : ""}</p>` : ""}
    ${confidenceBits.length ? `<p class="muted small mb-sm">Field confidence: ${esc(confidenceBits.join(" · "))}</p>` : ""}
    <div class="split">
      <figure class="scan">${p.image_url
        ? `<img src="${esc(p.image_url)}" alt="Scanned score area for paper ${p.sequence_index}">`
        : `<span>The scan image was removed by the data-retention policy.</span>`}</figure>
      <form id="verify" novalidate>
        <label class="field"><span>Student name</span>
          <select class="input is-low" name="student" required>
            ${p.student_id ? "" : `<option value="" selected disabled>Choose a student</option>`}
            ${students.map((s) => `<option value="${s.student_id}"${s.student_id === p.student_id ? " selected" : ""}>${esc(s.full_name)}</option>`).join("")}
          </select>
          ${p.ocr_name ? `<small class="muted">Scanner read “${esc(p.ocr_name)}”</small>` : ""}</label>
        ${candidates.length ? `<div class="field"><span>Possible matches</span>
          <div class="chips">${candidates.map((c) => `<button type="button" class="chip" data-candidate="${c.student_id}">${esc(c.full_name)} · ${Math.round(c.match_score * 100)}%</button>`).join("")}</div></div>` : ""}
        <label class="field"><span>Score</span><input class="input is-low" type="number" name="score" min="0" max="100" step="0.5" required value="${p.score ?? ""}"></label>
        <label class="field"><span>Scanned</span><input class="input" readonly value="${fmtDateTime(p.created_at)}"></label>
        <label class="field"><span>Rejection reason (optional)</span><input class="input" name="reject_reason" maxlength="200" placeholder="Why is this paper rejected?"></label>
        <div class="row-between">
          <div class="chips">
            <button class="btn btn-secondary" type="button" data-act="skip">Skip</button>
            <button class="btn btn-secondary" type="button" data-act="reject">Reject</button>
          </div>
          <button class="btn" type="submit">Validate &amp; Save</button>
        </div>
      </form>
    </div>`;
  const img = reviewEl.querySelector("img");
  img?.addEventListener("error", () => { img.replaceWith(Object.assign(document.createElement("span"), { textContent: "The scan image could not be loaded." })); });
}

reviewEl.addEventListener("click", async (e) => {
  const candidate = e.target.closest("[data-candidate]");
  if (candidate) {
    const select = reviewEl.querySelector("select[name=student]");
    if (select) select.value = candidate.dataset.candidate;
    return;
  }
  if (e.target.closest("[data-act=skip]")) {
    if (queue.length > 1) { queue.push(queue.shift()); drawReview(); } else toast("This is the last paper to review.");
    return;
  }
  const reject = e.target.closest("[data-act=reject]");
  if (reject) {
    const p = queue[0];
    if (!p || !confirm("Reject this paper? It will not be written to the ledger.")) return;
    const reason = reviewEl.querySelector("[name=reject_reason]")?.value.trim() || "";
    reject.disabled = true;
    try {
      await api(`/api/portal/pages/${p.page_id}/reject`, { method: "POST", body: { reason } });
      queue.shift();
      selected.flagged = Math.max(0, selected.flagged - 1);
      selected.rejected = (selected.rejected || 0) + 1;
      toast("Rejected.");
      drawTable();
      drawReview();
    } catch (err) { toast(err.message, "warn"); reject.disabled = false; }
  }
});

reviewEl.addEventListener("submit", async (e) => {
  e.preventDefault();
  const form = e.target, p = queue[0];
  if (!form.elements.student.value || form.elements.score.value === "") return toast("Choose a student and enter a score.", "warn");
  const button = form.querySelector("button[type=submit]");
  button.disabled = true;
  try {
    await api(`/api/portal/pages/${p.page_id}`, { method: "PATCH", body: { student_id: Number(form.elements.student.value), score: Number(form.elements.score.value) } });
    queue.shift();
    selected.flagged = Math.max(0, selected.flagged - 1);
    toast("Saved.");
    drawTable();
    drawReview();
  } catch (err) { toast(err.message, "warn"); button.disabled = false; }
});

tableEl.addEventListener("click", (e) => {
  const b = e.target.closest("[data-id]");
  if (b) openBatch(Number(b.dataset.id));
});

try { batches = (await api("/api/portal/batches")).batches; drawTable(); }
catch (err) { tableEl.innerHTML = `<p class="empty">${esc(err.message)}</p>`; }
