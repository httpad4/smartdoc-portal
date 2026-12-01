/* SmartDoc AI: chat-style questions about your own records.
   Threads live only in this browser session; no prototype threads are seeded. */
import { api } from "../../../shared/js/api.js";
import { $, esc, icon } from "../../../shared/js/dom.js";
import { toast } from "../../../shared/js/ui.js";
import { initPage } from "../layout.js";

const user = await initPage();

const chat = $("#chat"), empty = $("#chat-empty"), historyList = $("#history-list");
const form = $("#chat-form"), input = $("#chat-input"), sendBtn = $("#btn-send");
const suggest = $("#suggest"), contextMenu = $("#context-menu");
const STORE = `smartdoc.assistant.threads.v1.${user?.faculty_id ?? "session"}`;
const avatar = `<span class="assistant-avatar">${icon("robot")}</span>`;

let threads = [], activeId = null, busy = false, contextOpen = null;

/* Stored messages keep structured results, never injected HTML, so a tampered
   session entry can only be re-escaped on render, not execute as markup. */
const isResult = (r) => r && Array.isArray(r.rows) && Array.isArray(r.columns)
  && Array.isArray(r.checks) && typeof r.sql === "string";
const isMessage = (m) => m && ((m.role === "user" && typeof m.text === "string")
  || (m.role === "agent" && (typeof m.error === "string" || isResult(m.result))));
const isThread = (t) => t && typeof t.id === "string" && typeof t.title === "string"
  && Array.isArray(t.messages) && t.messages.every(isMessage);
function restore() {
  try {
    const parsed = JSON.parse(sessionStorage.getItem(STORE) || "[]");
    return Array.isArray(parsed) ? parsed.filter(isThread) : [];
  } catch { return []; }
}
function persist() {
  try { sessionStorage.setItem(STORE, JSON.stringify(threads)); } catch { /* private mode */ }
}
const active = () => threads.find((t) => t.id === activeId) || null;

function newThread(title = "New chat") {
  const t = {
    id: `t-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
    title, created_at: new Date().toISOString(), messages: [],
  };
  threads.unshift(t);
  activeId = t.id;
  persist(); renderHistory(); renderMessages();
  return t;
}

function groupFor(iso) {
  const created = new Date(iso);
  if (Number.isNaN(created.getTime())) return "Older";
  const today = new Date(); today.setHours(0, 0, 0, 0);
  if (created >= today) return "Today";
  if (created >= new Date(Date.now() - 7 * 86400000)) return "Previous 7 Days";
  return "Older";
}

function renderHistory() {
  historyList.innerHTML = "";
  if (!threads.length) {
    const note = document.createElement("p");
    note.className = "history-empty";
    note.textContent = "No conversations yet. Start a new chat to query your class records.";
    historyList.append(note);
    return;
  }
  const groups = new Map([["Today", []], ["Previous 7 Days", []], ["Older", []]]);
  for (const t of [...threads].sort((a, b) => String(b.created_at).localeCompare(String(a.created_at))))
    groups.get(groupFor(t.created_at)).push(t);
  for (const [label, items] of groups) {
    if (!items.length) continue;
    const heading = document.createElement("div");
    heading.className = "history-group-label";
    heading.textContent = label;
    const list = document.createElement("div");
    list.className = "history-items";
    for (const t of items) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = `history-item${t.id === activeId ? " active" : ""}`;
      btn.dataset.thread = t.id;
      if (t.id === activeId) btn.setAttribute("aria-current", "true");
      btn.innerHTML = `${icon("chat-bubble")}<span class="history-item-text">${esc(t.title)}</span>`;
      list.append(btn);
    }
    historyList.append(heading, list);
  }
}

const csvCell = (v) => { let s = String(v ?? ""); if (/^[=+\-@]/.test(s)) s = "'" + s; return `"${s.replace(/"/g, '""')}"`; };
function downloadCsv(columns, rows) {
  const text = [columns, ...rows].map((r) => r.map(csvCell).join(",")).join("\r\n");
  const url = URL.createObjectURL(new Blob(["\ufeff" + text], { type: "text/csv" }));
  Object.assign(document.createElement("a"), { href: url, download: "smartdoc-answer.csv" }).click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function answerHtml(r) {
  const n = r.rows.length;
  const table = n ? `<div class="table-wrap"><table><thead><tr>${r.columns.map((c) => `<th>${esc(c.replace(/_/g, " "))}</th>`).join("")}</tr></thead>
      <tbody>${r.rows.map((row) => `<tr>${row.map((v) => `<td>${esc(v)}</td>`).join("")}</tr>`).join("")}</tbody></table></div>` : "";
  return `<p>${n ? `Found <strong>${n} row${n === 1 ? "" : "s"}</strong>.` : "No matching records."}</p>
    <div class="checks">${r.checks.map((c) => `<span class="tag">✓ ${esc(c)}</span>`).join("")}</div>
    <p class="muted small">Generated SQL · read-only preview</p><pre class="sql"><code>${esc(r.sql)}</code></pre>${table}
    <div class="actions-row"><button class="btn btn-secondary btn-sm" data-act="csv"${n ? "" : " disabled"}>${icon("download")} Export CSV</button>
    <button class="btn btn-secondary btn-sm" data-act="copy">${icon("copy")} Copy SQL</button></div>`;
}

function bindAnswer(row, result) {
  row.querySelector("[data-act=csv]")?.addEventListener("click", () => downloadCsv(result.columns, result.rows));
  row.querySelector("[data-act=copy]")?.addEventListener("click", async () => {
    try { await navigator.clipboard.writeText(result.sql); toast("SQL copied."); } catch { toast("Copy is not available here.", "warn"); }
  });
}

function messageRow(message) {
  const row = document.createElement("div");
  if (message.role === "user") {
    row.className = "msg-row user";
    row.innerHTML = `<div class="bubble msg-bubble-user">${esc(message.text)}</div>`;
  } else {
    row.className = "msg-row agent";
    const body = message.error
      ? `<p class="field-error">${esc(message.error)}</p>`
      : answerHtml(message.result);
    row.innerHTML = `${avatar}<div class="bubble msg-bubble-ai">${body}</div>`;
    if (!message.error) bindAnswer(row, message.result);
  }
  return row;
}

function renderMessages() {
  chat.querySelectorAll(".msg-row").forEach((n) => n.remove());
  const t = active();
  empty.hidden = !!t && t.messages.length > 0;
  if (!t) return;
  for (const message of t.messages) chat.append(messageRow(message));
  chat.lastElementChild?.scrollIntoView?.({ block: "nearest", behavior: "smooth" });
}

async function ask(question) {
  if (!question || busy) return;
  const t = active() || newThread();
  if (!t.messages.length && t.title === "New chat")
    t.title = question.length > 44 ? `${question.slice(0, 44)}…` : question;
  t.messages.push({ role: "user", text: question });
  persist(); renderHistory(); renderMessages();

  const pending = document.createElement("div");
  pending.className = "msg-row agent";
  pending.innerHTML = `${avatar}<div class="bubble msg-bubble-ai"><p class="muted">Writing a safe query…</p></div>`;
  chat.append(pending);
  busy = true; sendBtn.disabled = input.disabled = true;
  try {
    // The shared helper keeps the session cookie and X-SmartDoc header intact.
    const result = await api("/api/assistant/ask", { method: "POST", body: { prompt: question } });
    t.messages.push({ role: "agent", result });
  } catch (err) {
    t.messages.push({ role: "agent", error: err.message });
  } finally {
    pending.remove();
    busy = false; sendBtn.disabled = input.disabled = false;
    persist(); renderHistory(); renderMessages(); input.focus();
  }
}

function resizeInput() {
  input.style.height = "auto";
  input.style.height = `${Math.min(input.scrollHeight, 160)}px`;
}
function closeContext() { contextOpen = null; contextMenu.hidden = true; contextMenu.innerHTML = ""; }
function insertAtCursor(text) {
  const start = input.selectionStart ?? input.value.length;
  input.value = `${input.value.slice(0, start)}${text}${input.value.slice(input.selectionEnd ?? start)}`;
  const caret = start + text.length;
  input.setSelectionRange?.(caret, caret);
  resizeInput(); input.focus();
}
async function openContext(kind) {
  if (contextOpen === kind) { closeContext(); return; }
  contextOpen = kind; contextMenu.hidden = false;
  contextMenu.innerHTML = `<span class="empty-inline-hint">Loading…</span>`;
  try {
    let options;
    if (kind === "batch") {
      const { batches } = await api("/api/portal/batches");
      options = batches.map((b) => ({
        label: `Batch #${b.batch_id} · ${b.course_code} · ${b.assessment_type}`,
        phrase: `for ${b.course_code} `,
      }));
    } else {
      const { sections } = await api("/api/account");
      options = sections.map((s) => ({
        label: `${s.course_code}${s.course_title ? ` — ${s.course_title}` : ""}`,
        phrase: `for ${s.course_code} `,
      }));
    }
    contextMenu.innerHTML = "";
    if (!options.length) {
      const note = document.createElement("span");
      note.className = "empty-inline-hint";
      note.textContent = kind === "batch" ? "No scanned batches yet." : "No class sections assigned yet.";
      contextMenu.append(note);
      return;
    }
    for (const option of options) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.textContent = option.label;
      btn.addEventListener("click", () => { insertAtCursor(option.phrase); closeContext(); });
      contextMenu.append(btn);
    }
  } catch (err) {
    contextMenu.innerHTML = `<span class="empty-inline-hint">${esc(err.message)}</span>`;
  }
}

function submitForm(e) {
  e?.preventDefault();
  const question = input.value.trim();
  if (!question || busy) return;
  input.value = ""; closeContext(); resizeInput();
  ask(question);
}

form.addEventListener("submit", submitForm);
input.addEventListener("input", resizeInput);
input.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); submitForm(); }
});
suggest.addEventListener("click", (e) => {
  const q = e.target.closest("[data-q]")?.dataset.q;
  if (q) { input.value = q; resizeInput(); input.focus(); }
});
$("#btn-new-chat").addEventListener("click", () => { closeContext(); newThread(); input.focus(); });
historyList.addEventListener("click", (e) => {
  const id = e.target.closest("[data-thread]")?.dataset.thread;
  if (!id || id === activeId) return;
  activeId = id; closeContext(); renderHistory(); renderMessages();
});
$("#btn-attach-context").addEventListener("click", () => openContext("batch"));
$("#btn-scope-select").addEventListener("click", () => openContext("section"));
$("#btn-clear-input").addEventListener("click", () => { input.value = ""; closeContext(); resizeInput(); input.focus(); });

/* A future thread API can replace the visible history without changing the UI.
   An empty array is a real empty state, not a failure. */
window.SmartDocAssistant = {
  loadThreads(next) {
    threads = Array.isArray(next) ? next.filter(isThread) : [];
    activeId = threads[0]?.id ?? null;
    persist(); renderHistory(); renderMessages();
  },
  ask, newThread, renderHistory, renderMessages,
};

threads = restore();
activeId = threads[0]?.id ?? null;
renderHistory();
renderMessages();
