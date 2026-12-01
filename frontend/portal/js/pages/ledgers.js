/* Class ledgers: browse by year > section > assessment, search, page through, export. */
import { api } from "../../../shared/js/api.js";
import { $, esc, fmtDate, fmtScore, debounce } from "../../../shared/js/dom.js";
import { initPage } from "../layout.js";

await initPage();

const treeEl = $("#tree"), recordsEl = $("#records"), pager = $("#pager");
let sel = null, page = 1, total = 0, query = "";
const PAGE_SIZE = 25;

function drawTree(years) {
  if (!years.length) { treeEl.innerHTML = `<p class="empty">No records yet.</p>`; return; }
  treeEl.innerHTML = years.map((y) => `<div class="tree-year"><strong>${esc(y.label)}</strong>
    ${y.courses.map((c) => `<div class="tree-course"><div>${esc(c.course_code)}</div>
      ${c.course_title ? `<div class="muted small">${esc(c.course_title)}</div>` : ""}
      <ul>${c.assessments.map((a) => `<li><button class="tree-leaf" data-c="${c.course_id}" data-a="${esc(a)}"
        data-label="${esc(c.course_code + (c.course_title ? " · " + c.course_title : ""))}">${esc(a)}</button></li>`).join("")}</ul></div>`).join("")}</div>`).join("");
}

function markSelected() {
  treeEl.querySelectorAll(".tree-leaf").forEach((b) =>
    b.setAttribute("aria-current", String(sel && b.dataset.c === String(sel.course_id) && b.dataset.a === sel.assessment)));
}

async function loadRecords() {
  if (!sel) { recordsEl.innerHTML = `<p class="empty">Scan a batch on the kiosk to see records here.</p>`; pager.hidden = true; return; }
  try {
    const qs = new URLSearchParams({ course_id: sel.course_id, assessment_type: sel.assessment, page, page_size: PAGE_SIZE });
    if (query) qs.set("q", query);
    const data = await api(`/api/portal/records?${qs}`);
    total = data.total;
    recordsEl.innerHTML = data.records.length
      ? `<table><thead><tr><th>Student</th><th>Score</th><th>Date</th></tr></thead><tbody>${data.records.map((r) =>
          `<tr><td>${esc(r.full_name)}</td><td>${fmtScore(r.score, r.max_score)}</td><td>${fmtDate(r.date_recorded)}</td></tr>`).join("")}</tbody></table>`
      : `<p class="empty">${query ? "No students match that search." : "No verified records for this assessment yet. Review flagged papers first."}</p>`;
    const pages = Math.max(1, Math.ceil(total / PAGE_SIZE));
    pager.hidden = total <= PAGE_SIZE;
    $("#page-info").textContent = `Page ${page} of ${pages} · ${total} students`;
    $("#prev").disabled = page <= 1;
    $("#next").disabled = page >= pages;
  } catch (err) {
    total = 0;
    recordsEl.innerHTML = `<p class="empty">${esc(err.message)}</p>`;
    pager.hidden = true;
  }
}

function updateExportLinks() {
  if (!sel) return;
  const qs = new URLSearchParams({ course_id: sel.course_id, assessment_type: sel.assessment });
  if (query) qs.set("q", query);
  $("#exp-csv").href = `/api/portal/export/csv?${qs}`;
  $("#exp-xlsx").href = `/api/portal/export/xlsx?${qs}`;
  $("#exp-csv").hidden = $("#exp-xlsx").hidden = false;
}

function choose(courseId, assessment, label) {
  sel = { course_id: courseId, assessment, label };
  page = 1;
  $("#subtitle").textContent = `${label} · ${assessment}`;
  updateExportLinks();
  markSelected();
  loadRecords();
}

treeEl.addEventListener("click", (e) => {
  const b = e.target.closest(".tree-leaf");
  if (b) choose(Number(b.dataset.c), b.dataset.a, b.dataset.label);
});
$("#search").addEventListener("input", debounce((e) => { query = e.target.value.trim(); page = 1; updateExportLinks(); loadRecords(); }));
$("#prev").addEventListener("click", () => { page -= 1; loadRecords(); });
$("#next").addEventListener("click", () => { page += 1; loadRecords(); });

const { years } = await api("/api/portal/tree");
drawTree(years);
const first = treeEl.querySelector(".tree-leaf");
if (first) choose(Number(first.dataset.c), first.dataset.a, first.dataset.label);
else loadRecords();
