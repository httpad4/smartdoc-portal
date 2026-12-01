# SmartDoc Kiosk â€” Requirements Specification

**Status:** Draft for thesis adviser review  
**Source:** Thesis problem statement, general/specific objectives, and scope/delimitation supplied by the researcher  
**Rule used in this document:** Only requirements that trace to a stated objective or scope item are included. Where the source names a metric but does not state a numeric threshold, the threshold is marked **TBD** and recorded as an open question rather than invented.

This is a requirements document, not a claim that the current codebase already satisfies every item.

---

## 1. Objective reference codes

| Code | Thesis objective |
|---|---|
| **O1** | Design and integrate the SmartDoc Kiosk: straight-through paper feed, edge-based OCR, edge-side student pseudonymization, cloud-hosted AI agent, schema-bounded NLP query interface, automated ingestion, academic record management, and automated population of a faculty-uploaded class record template. |
| **O2a** | Test **Extraction Accuracy** of the integrated OCR/LLM pipeline. |
| **O2b** | Test **Precision**. |
| **O2c** | Test **Recall**. |
| **O2d** | Test **F1-score**. |
| **O2e** | Test **Query Execution Accuracy**. |
| **O2f** | Test **Response Latency**. |
| **O3a** | Evaluate ingestion throughput (pages/minute), document feed success rate, and processing time reduction. |
| **O3b** | Evaluate class record population accuracy (correct student and paper-type placement) and preservation of the template's original formulas. |
| **O3c** | Evaluate software quality using ISO/IEC 25010, focusing on **Functional Suitability** and **Interaction Capability**. |

---

## 2. Scope boundary used by these requirements

The system is a stand-alone cloud-edge kiosk for **single-page graded assessment papers** only: quizzes, activity sheets, and examination cover pages. It ingests paper, performs edge OCR, pseudonymizes student identity locally, uses a cloud AI agent for validation and schema-bounded natural-language querying, stores structured records in local SQLite, and populates a faculty-uploaded Microsoft Excel class record template.

The supported paper is A4 or Short/Letter (8.5 Ã— 11 in), 70â€“80 gsm, with a handwritten numerical score in standard black or blue ink. The system extracts only seven parameters: Student Name, Student Number, Program, Year and Block, Submission Date, Handwritten Numerical Score, and Paper Classification.

Course/subject is **not** extracted from the paper. It is selected with the class record template for the scan session under the program â†’ year level â†’ block hierarchy.

---

## 3. Functional requirements

### A. Access, accountability, and audit

#### FR-01 â€” Authorized access only

**Requirement:** The system shall require an authenticated, authorized faculty account for every non-public function and shall expose no student or class-record data to unauthenticated users.

**Acceptance criteria:**
- Every protected page and API operation rejects requests without a valid authenticated session with HTTP 401/403 and returns no student or class-record data.
- A test matrix covering all protected operations records **0 unauthenticated successes**.
- Public pages contain no student names, student numbers, scores, or class-record data.

**Maps to:** O1, O3c  
**Ambiguity:** Authentication method and session duration are not specified in the source. See OQ-18.

#### FR-02 â€” Record-level isolation between faculty

**Requirement:** A faculty member shall read and write only the scan sessions, assessment records, templates, review items, and query results that belong to that faculty member.

**Acceptance criteria:**
- With at least two faculty accounts, neither account can read or modify the other account's records through any portal or API path; cross-access returns 403/404 and discloses no record data.
- Every stored assessment record has an owner, and every list, aggregate, and NLP query is filtered by that owner.
- The access-control test records **0 cross-faculty data disclosures**.

**Maps to:** O1

#### FR-03 â€” Faculty attribution on every assessment record

**Requirement:** Every assessment record shall be tagged with the faculty member who processed it.

**Acceptance criteria:**
- **100%** of assessment records have a non-null faculty identifier.
- The processing faculty member is visible in the record view and in the audit trail.
- Reassigning or removing the attribution is not possible through the faculty portal.

**Maps to:** O1

#### FR-04 â€” Audit trail and evaluation evidence

**Requirement:** The system shall record the events needed to trace processing and to compute the thesis evaluation metrics.

**Acceptance criteria:**
- The audit trail records, at minimum: authentication/authorization decisions, scan-session start and end, each sheet fed, feed failures, each page accepted or rejected, OCR result, validation result, review decision, class-record write, template change, and NLP query.
- Each entry contains a timestamp, faculty identifier, action, affected entity, and outcome.
- **100%** of the defined events produce an audit entry; there are no silent writes to the class record.
- Session timestamps and page/feed counts are sufficient to recompute ingestion throughput, feed success rate, and response latency.

**Maps to:** O1, O3a, O3c

### B. Scan session and class record template

#### FR-05 â€” Configure a scan session before scanning

**Requirement:** The faculty member shall select the program, year level, block, course/subject, and class record template before any paper is fed.

**Acceptance criteria:**
- A scan session cannot start until program, year level, block, course/subject, and template are selected.
- The selected values are stored with the session and displayed during scanning.
- Course/subject is never read from the document; it comes only from the session/template selection.

**Maps to:** O1, O3b

#### FR-06 â€” Upload and validate a Microsoft Excel class record template

**Requirement:** The system shall accept a faculty-uploaded Microsoft Excel class record template, organize it by program, year level, and block, and reject templates outside the supported format.

**Acceptance criteria:**
- A valid `.xlsx` template matching the single supported class record format is accepted and stored unchanged.
- The uploaded template is associated with the selected program, year level, and block.
- A template containing macros, embedded objects, or a nonstandard structure is rejected with a clear reason; it is not partially saved.
- **0** unsupported templates are accepted as valid.

**Maps to:** O1, O3b  
**Ambiguity:** The source says faculty template-upload rights are granted â€œlater.â€ Whether this is in the initial release or a later phase is unresolved. See OQ-10 and OQ-13.

#### FR-07 â€” Resolve the template's student rows and paper-type columns

**Requirement:** The selected template shall define the student roster rows and the paper-type columns into which confirmed scores are written.

**Acceptance criteria:**
- A session records the template identifier used for population.
- Each confirmed page maps to exactly one student row and one paper-type column.
- A page that cannot be mapped is flagged for faculty review, not written to an arbitrary cell.
- **0** confirmed scores are written to an unmapped or ambiguous cell.

**Maps to:** O1, O3b  
**Ambiguity:** The exact cell layout and how target cells are identified are not specified. See OQ-13.

#### FR-08 â€” Capture paper classification and map it to the template

**Requirement:** The system shall capture Paper Classification as one of the seven fields and use it to select the correct paper-type section of the class record.

**Acceptance criteria:**
- Each processed page stores exactly one paper classification.
- A confirmed score is written only to the column/section for that classification.
- **0** scores are written across paper-type columns in the benchmark test.

**Maps to:** O2a, O3b  
**Ambiguity:** The source does not say whether Paper Classification comes from OCR, faculty selection, or the template. See OQ-08.

### C. Physical ingestion

#### FR-09 â€” Straight-through feed of single-page sheets

**Requirement:** The kiosk shall accept a stack of supported single-page sheets, feed them one sheet at a time, and preserve feed order.

**Acceptance criteria:**
- A test stack of N sheets produces N page records in feed order.
- Page sequence numbers are unique and contiguous for a completed session.
- No manual reordering or manual page-to-record assignment is required.
- Each sheet is processed individually; the system does not stitch pages into one document.

**Maps to:** O1, O3a

#### FR-10 â€” Detect feed failure and pause safely

**Requirement:** When a sheet fails to feed correctly, the system shall pause the session, preserve already processed pages, and allow the operator to resume without losing or duplicating a page.

**Acceptance criteria:**
- An injected feed failure places the session in a paused state and displays an actionable message.
- Previously accepted pages remain unchanged in storage.
- After the fault is cleared, resumption continues with the next unprocessed sheet.
- The final page count equals the number of sheets successfully fed; **0** duplicate or lost sequence numbers.

**Maps to:** O3a  
**Ambiguity:** The source does not define the fault taxonomy (jam, multi-feed, empty tray, skew, etc.). See OQ-14.

#### FR-11 â€” Enforce the supported input media constraints

**Requirement:** The system shall process only supported single-page assessment papers: A4 or Short/Letter (8.5 Ã— 11 in), 70â€“80 gsm, black or blue handwritten numerical score, and the seven defined fields.

**Acceptance criteria:**
- An in-scope paper fixture is accepted for processing.
- An out-of-scope paper (multi-page, unsupported size, unsupported weight class, or non-black/blue score) is flagged or rejected and is not counted as a successful extraction.
- The system does not attempt multi-page stitching.
- **0** out-of-scope inputs are silently treated as valid.

**Maps to:** O1, O2a  
**Ambiguity:** A4 and Short/Letter have different dimensions; the source groups them, and detection method is unspecified. See OQ-16.

### D. OCR, extraction, and student matching

#### FR-12 â€” Extract the seven predefined fields

**Requirement:** For each accepted page, the edge OCR pipeline shall extract exactly the seven defined fields: Student Name, Student Number, Program, Year and Block, Submission Date, Handwritten Numerical Score, and Paper Classification.

**Acceptance criteria:**
- Every processed page produces a structured result containing all seven field keys.
- A missing or unreadable field is stored as null and flagged for review; the system does not invent a value.
- The numerical score is stored as a number, with the original OCR text retained for audit.
- **100%** of processed pages have a complete seven-field schema; completeness does not mean every field was successfully read.

**Maps to:** O1, O2a  
**Ambiguity:** The source explicitly calls only the score handwritten; it does not state whether the other six fields are printed, handwritten, or mixed. Date and score normalization rules are also unspecified. See OQ-02 and OQ-21.

#### FR-13 â€” Attach field confidence and validation status

**Requirement:** Each extracted field shall carry a confidence indicator, and each page shall carry a validation status that determines whether it can proceed automatically or must be reviewed.

**Acceptance criteria:**
- **100%** of extracted fields have a confidence value.
- **100%** of processed pages have a validation status of `accepted`, `needs_review`, or `rejected`.
- A page below the configured confidence threshold is placed in `needs_review`.
- **0** low-confidence pages are written to a class record without faculty confirmation.

**Maps to:** O2a, O3b  
**Ambiguity:** The confidence threshold is not stated. See OQ-01.

#### FR-14 â€” Match Student Number to the class roster

**Requirement:** The system shall use Student Number as the primary key to match an extracted page to the correct student and template row.

**Acceptance criteria:**
- A unique exact Student Number match links the page to one student row.
- A missing, non-unique, or unmatched Student Number places the page in the review queue.
- **0** unmatched or ambiguous pages are automatically written to the class record.
- The matching outcome and the matched student row are stored with the page.

**Maps to:** O1, O3b  
**Ambiguity:** The source does not state where the class roster comes from or whether name matching is an allowed fallback. See OQ-09.

#### FR-15 â€” Measure extraction performance

**Requirement:** The system shall support measurement of Extraction Accuracy, Precision, Recall, and F1-score against a ground-truth dataset.

**Acceptance criteria:**
- The evaluation harness computes per-field and aggregate Accuracy, Precision, Recall, and F1.
- Raw predictions, ground truth, and field-level match decisions are retained so the metrics are reproducible.
- The report identifies the metric definition, dataset size, and normalization rules used.

**Maps to:** O2a, O2b, O2c, O2d  
**Ambiguity:** The source names the metrics but does not define per-field versus document-level matching, averaging method, or normalization. See OQ-02 and OQ-25.

### E. Privacy and cloud AI

#### FR-16 â€” Pseudonymize student identity before cloud transmission

**Requirement:** Before any student data leaves the edge, the system shall replace student names and student numbers with pseudonymous identifiers and shall keep the re-identification mapping local.

**Acceptance criteria:**
- Intercepted cloud-bound payloads contain **0** raw student names and **0** raw student numbers.
- Cloud-side logs contain **0** raw student names and **0** raw student numbers.
- The pseudonym-to-student mapping is stored only in the local environment and is accessible only to the authorized kiosk process.
- Re-identification occurs only locally, for display and class-record population.

**Maps to:** O1  
**Implementation status (2026-11-09):** Local opaque-token mapping is implemented in `student_pseudonyms` and `backend/services/pseudonym.py`. The payload builder is tested to contain zero raw names and student numbers. The cloud caller is pending FR-17. The tokenization technique is recorded in ADR-0004; retention remains OQ-17/OQ-20.  
**Ambiguity:** The source does not define the pseudonymization technique, which fields cross the cloud boundary, or whether OCR text/images are transmitted. See OQ-07 and OQ-17.

#### FR-17 â€” Cloud AI validation of extracted records

**Requirement:** The cloud AI agent shall validate each extracted record against the defined schema and return an outcome of pass, needs review, or reject, with a reason.

**Acceptance criteria:**
- **100%** of processed pages receive a validation outcome and reason.
- Schema violations, impossible values, and uncertain classifications are marked `needs_review` or `rejected`.
- **0** invalid or uncertain pages are auto-accepted into the class record.

**Maps to:** O1, O2a, O3b  
**Implementation status (2026-11-09):** The outbound validation client is implemented in `backend/services/cloud_agent.py` with a strict Pydantic response schema. `validation_runs` records the outcome/reason for every cloud-enabled processed page, and `staging_assessment_buffer` holds low-confidence, schema-failure, timeout, and classification-mismatch records. Cloud calls are disabled unless `CLOUD_AGENT_URL` is configured; a live-provider run is still pending.
**Ambiguity:** â€œAgentic schemaâ€ is not defined in the source, and it is unclear whether validation and NLP querying use the same cloud agent. See OQ-05 and OQ-06.

#### FR-18 â€” Faculty review queue for uncertain results

**Requirement:** The system shall place low-confidence, unmatched, invalid, or AI-uncertain pages in a review queue where faculty can inspect, correct, confirm, or reject them before they affect the class record.

**Acceptance criteria:**
- **100%** of flagged pages require an explicit faculty action before any class-record write.
- The review view shows the extracted values, field confidence, validation reason, and candidate student matches.
- Faculty corrections are stored with the reviewer identity and timestamp.
- Rejected pages produce no score write.

**Maps to:** O1, O3b  
**Implementation status (2026-11-09):** The review queue now exposes staging/validation reason, field confidence, and local candidate matches for staged pages. `PATCH /pages/{id}` confirms and resolves the buffer; `POST /pages/{id}/reject` rejects, removes any ledger row, and cannot be undone by a later save. `pages.review_status`, `staging_assessment_buffer.resolution`, `resolved_by`, and `resolved_at` store the decision. Still pending: full seven-field confidence display, Student Number candidate matching, rejected-history browsing, and duplicate/conflict policy (OQ-12).  
**Ambiguity:** The source says â€œAI agent search results that are not sureâ€ are flagged; it is unclear whether this refers only to extraction/validation or also to NLP query answers. See OQ-19.

#### FR-19 â€” Never auto-log uncertain or unmatched records

**Requirement:** The system shall not write an uncertain or unmatched assessment result into the class record until a faculty member confirms it.

**Acceptance criteria:**
- **0** flagged or unmatched pages appear in the class record before confirmation.
- A page rejected in review produces **0** score writes.
- A confirmed page is written exactly once unless an explicit, audited correction is made.

**Maps to:** O3b  
**Implementation status (2026-11-09):** Confirmation remains an explicit faculty action. Rejection deletes any existing `results` row and marks the page `rejected`; a rejected page cannot later be saved. Duplicate-scan policy remains OQ-12.

### F. Local storage and retrieval

#### FR-20 â€” Persist structured records in local SQLite

**Requirement:** The system shall persist sessions, pages, extracted fields, pseudonym mappings, validation outcomes, review decisions, template mappings, and audit entries in the local SQLite database.

**Acceptance criteria:**
- Accepted records survive a full application restart.
- Related writes are transactional; a failure does not leave a partially populated class record or orphaned page record.
- **100%** of accepted pages are retrievable after restart with their original values and decisions.

**Maps to:** O1  
**Ambiguity:** Encryption at rest and retention/deletion periods are not specified. See OQ-17 and OQ-20.

#### FR-21 â€” Faculty retrieval of own records

**Requirement:** Faculty shall be able to retrieve their own processed assessment records and populated class records through the local web portal.

**Acceptance criteria:**
- Faculty can list and filter their own sessions, pages, and class records by session, student, and paper classification.
- Retrieved values match the stored records.
- **0** records belonging to another faculty member are returned.

**Maps to:** O1, O3c  
**Ambiguity:** The source does not define the retrieval screen or filter set. See OQ-22.

### G. Class record population

#### FR-22 â€” Populate only confirmed, scanned scores in the correct cells

**Requirement:** The system shall write each confirmed scanned score into the correct student row and paper-type column of the selected class record template.

**Acceptance criteria:**
- **100%** of confirmed scanned pages in the benchmark are placed in the correct student row and paper-type column.
- **0** scores are written for unscanned papers or unconfirmed pages.
- The populated template opens in Microsoft Excel without repair prompts.
- A duplicate or conflicting scan is not silently overwritten; the resolved OQ-12 policy is applied and audited.

**Maps to:** O3b  
**Ambiguity:** Duplicate-scan behavior is not specified. See OQ-12.

#### FR-23 â€” Preserve the template's original formulas and formatting

**Requirement:** The system shall not alter or recreate the instructor's pre-set formulas and shall not perform grading beyond the formulas already present in the template.

**Acceptance criteria:**
- A before/after comparison shows **0** changed formula cells and **0** new formulas introduced by the system.
- Cell references, sheet structure, and supported formatting remain unchanged.
- Recalculated values are produced only by the template's existing formulas after the score is entered.
- The system does not compute grades, weights, or final ratings outside the template.

**Maps to:** O3b  
**Ambiguity:** The exact template structure and which formatting must be preserved are not specified. See OQ-13.

### H. Natural-language query interface

#### FR-24 â€” Schema-bounded natural-language querying

**Requirement:** Faculty shall be able to submit natural-language questions about their own class records through the local web portal and receive a structured answer or aggregation.

**Acceptance criteria:**
- A question returns a structured result (value, row set, or aggregate) or a clear error/clarification.
- The result is limited to the authenticated faculty member's records.
- The interface performs no create, update, delete, or schema-change operation.

**Maps to:** O1, O2e, O2f

#### FR-25 â€” Enforce read-only, allowlisted query execution

**Requirement:** The NLP interface shall execute only read operations and pre-calculated aggregations against the defined local SQLite schema; it shall not execute writes, DDL, multiple statements, or access unauthorized tables.

**Acceptance criteria:**
- **100%** of executed generated queries pass the schema/table/operation allowlist.
- **0** write, DDL, or multiple-statement queries are executed.
- Unsupported or unsafe questions return a clarification or â€œnot supportedâ€ response and do not fabricate an answer.
- The execution layer enforces a query timeout and a result-size bound; the numeric limits are recorded in the evaluation protocol.

**Maps to:** O1, O2e  
**Ambiguity:** The allowed schema, aggregation set, timeout, and row limit are not specified. See OQ-03 and OQ-04.

#### FR-26 â€” Measure query accuracy and response latency

**Requirement:** The system shall support a golden question set for measuring Query Execution Accuracy and Response Latency.

**Acceptance criteria:**
- The evaluation harness records each question, generated query, execution outcome, returned answer, and expected answer.
- Query Execution Accuracy is computed for the full set, including failed and ambiguous questions.
- Response Latency is recorded from submission to rendered answer, with p50 and p95 reported.
- Results are reproducible from the stored evidence.

**Maps to:** O2e, O2f  
**Ambiguity:** â€œQuery Execution Accuracyâ€ could mean SQL validity, result-set correctness, or answer correctness. Latency boundaries are also unspecified. See OQ-03 and OQ-04.

### I. Integrated operation

#### FR-27 â€” End-to-end kiosk workflow

**Requirement:** The system shall support one integrated workflow from session setup through paper feed, OCR, pseudonymization, cloud validation, faculty review, local storage, class-record population, and NLP retrieval without manual data transfer between components.

**Acceptance criteria:**
- A single end-to-end test completes the full workflow for a supported stack of papers.
- Each stage exposes a status that can be traced in the audit log.
- A failure on one page does not corrupt previously accepted pages or the template.
- The workflow requires no manual copying of extracted values into the class record.

**Maps to:** O1

#### FR-28 — Consistent faculty portal navigation and appearance

**Requirement:** Every signed-in faculty portal screen shall present the same persistent frame: a spanning top-header panel carrying the exact two-tone SmartDoc wordmark from the sign-in page and a compact account/theme/Sign-out utility block, plus a vertical sidebar panel with the six fixed destinations and a marker for the current destination. The five scrollable views shall also end with the same institutional SmartDoc footer.

**Acceptance criteria:**
- The frame contains, in order, Home, Scanned batches, Class ledgers, AI assistant, Logs & audit, and Account settings, and is identical on each signed-in page.
- The sidebar begins directly with Home. The first five destinations form the top group; Account settings is the sole item in the bottom group. No brand, profile label, theme button or Sign out action remains in the sidebar.
- The top header shows only the wordmark on the left; the right-hand cluster is, in order, an icon-only circular account control, the theme toggle, a 1px × 20px `var(--border-subtle)` hairline divider, and a Sign out chip. No instructor name, email address or `University Account` label is rendered in the header.
- The Sign out chip is a single control carrying the shared 15px `#logout` icon and the text `Sign out`: 34px high, `0 12px` padding, 8px radius, `1px solid var(--border-subtle)` border, 13px/500 text in `var(--text-secondary)` with a subtle hover state. It keeps the existing `data-act="signout"` handler, so it still calls the logout API and returns to sign-in; no second sign-out control exists anywhere on the page.
- The header logo is byte-identical to the `.wordmark` emitted by `shared/js/dom.js` for `login.html`: the folded-corner `#logo` symbol with an amber bar and navy checkmark, followed by `Smart` in `--accent` (deep navy in light mode, light in dark mode) and `Doc` in `--signal`. No duplicate SVG path, class, or hard-coded colour is introduced.
- The wordmark is a single anchor labelled `SmartDoc Home` with `href="index.html"` on every page, so clicking either the document icon or the `SmartDoc` text opens the Home page. Its children have no separate handlers or `pointer-events: none`; the anchor keeps `cursor: pointer` and `text-decoration: none` with no underline.
- The top header sits on `var(--bg-surface)` with a `1px solid var(--border-subtle)` edge, and its icon controls use `1px solid var(--border-strong)` borders with `var(--text-primary)` strokes, so the two-tone wordmark has the same contrast as on the sign-in screen in both themes.
- The top header, left sidebar and main workspace render as three distinct floating panels: each has a 16px corner radius, and uniform 14px gaps separate the panels over a subtle canvas background. The assistant history column belongs to the main panel rather than becoming a fourth tile.
- `index.html`, `batches.html`, `ledgers.html`, `audit.html` and `settings.html` place an identical `role="contentinfo"` footer immediately after `.app-shell` and before the page script; `assistant.html` and the sign-in, registration, forgot-password and reset pages omit it so the `100vh` chat composer and split-screen auth layouts stay intact.
- The footer is a full-width band below the three panels. In light mode `var(--navy-900)` is the institutional deep navy; in dark mode the footer tokens resolve to `var(--bg-surface)`, `var(--text)`, `var(--muted)` and `var(--border)`, so the band follows the same theme as every portal page. Its left block reuses the two-tone document-checkmark logo in a single `SmartDoc Home` anchor, followed by `SmartDoc Assessment Kiosk System` and `© 2026 SmartDoc System. All rights reserved.`
- The footer's right side shows exactly four columns — `KIOSK & SCANNING`, `CLASS LEDGERS`, `AI ASSISTANT`, `SUPPORT & PRIVACY` — with a subtle 1px rule above a legal bar containing `Terms`, `Privacy`, `Cookies` and `Cookie Policy`. All 16 footer links are static markup with `href="#<slug>"` and a matching `data-footer-topic="<slug>"`; no destination is a blind jump or a dead link.
- Clicking a footer link is intercepted by `frontend/shared/js/footer-modal.js`, loaded only by the five footer pages. It opens a themed `role="dialog" aria-modal="true"` overlay with an eyebrow category, title and SmartDoc-specific body; an unknown topic key leaves the page untouched. The original destinations are preserved as the dialog's CTA (Scanned batches, Account settings, Class ledgers, AI assistant, Logs & audit, and `mailto:it-support@university.edu`); legal topics have no CTA.
- The modal body distinguishes the current build from target work: the scanner/OCR pipeline and feeder faults are simulated, template formula preservation is deferred, cloud validation uses pseudonymous tokens rather than encrypted/local identifiers, the audit table is reviewable but not tamper-evident, and RA 10173 is described as a set of oriented controls with documented gaps rather than certified compliance.
- The dialog follows theme tokens, is scrollable at small heights, moves focus to its close button on open, traps Tab, hides the background from assistive technology, and closes via Close, Escape or backdrop click while restoring focus to the opener. No inline script, `onclick=` or third-party dependency is introduced.
- The frame is present in the page markup and renders without waiting for a script or an API response.
- The active destination is derived from the current URL and marked with `aria-current="page"` and the amber accent; no page-specific active state is hardcoded.
- The theme choice survives navigation and reload; Sign out remains reachable from the header's right-hand cluster.
- At viewports of 900px or less the sidebar becomes a horizontal bar with the active indicator on its bottom edge and no horizontal page scroll.
- An unrecognized route marks no destination active, and a signed-out visitor is redirected to sign-in without an active navigation state (the frame itself is public page markup).
- The Appearance segmented control shows static `Light` and `Dark` labels in page markup before its script runs, with a center divider and one active highlight that follows the painted theme even before its script binds.
- Selecting Light or Dark switches the portal theme immediately; the segment and the top-header toggle stay synchronized in both directions and the choice is remembered in the browser.

**Maps to:** O1, O3c

---

#### FR-29 — Empty-state-first, data-driven portal views

**Requirement:** Every faculty portal view shall initialize with zero records and no prototype data; content shall be rendered only from data returned by the backend or supplied by an authenticated session.

**Acceptance criteria:**
- No page markup or page script contains hardcoded batch, roster, profile, or audit sample records; initial data containers are empty.
- The audit log renders a centered empty-state row spanning every column when it has no entries, replaces it with one row per event when entries arrive, and restores it when the array is empty again.
- The audit renderer is exposed as `window.SmartDocAudit.renderLogs(logsArray)` and accepts both stored entries and live updates.
- Settings profile inputs start blank with neutral placeholders and are filled only from the authenticated account; no profile name is printed in the shared navigation frame.
- Class sections start with an inline `No class sections assigned yet.` hint next to Add section; the hint disappears as soon as a section is loaded or added.
- The Class sections card uses three separate tiers: chips and hint, add-section inputs, then import. Buttons, chips and the hint never wrap onto two lines; on desktop the section selector, file picker and Import button stay on one aligned row, with wrapping only below 540px.
- Shared empty-state styles are reused by all portal views and remain legible in both themes.

**Maps to:** O1, O3c

---

#### FR-30 — Data retention configuration and guarded manual purge

**Requirement:** The audit view shall always show a Data retention configuration control, populated from the stored retention setting, and shall require an explicit two-step confirmation before a faculty member can purge raw scan images.

**Acceptance criteria:**
- The retention card is present in the page markup and remains visible even before the settings request completes or if it fails.
- The dropdown reflects the stored retention period; it is read-only for non-administrators, and the purge control is unavailable to them.
- Manual purge uses the real admin-only `/api/portal/purge` route and does not fire on the first click: the control changes to `Confirm purge?` and a status message explains what will be deleted.
- The confirmation expires after a short timeout; an error response restores the `Purge now` state and reports the failure.
- Changing the period is persisted through `PUT /api/portal/retention` and is audited by the server.
- The control uses the shared hairline card and amber-action styling and stays legible in both themes.

**Maps to:** O1, O3c

---

#### FR-31 — AI assistant conversation workspace

**Requirement:** The faculty portal shall present SmartDoc AI as a static three-column workspace — portal navigation, conversation history, and a chat canvas — and shall build every thread and message from real user prompts and backend answers, never from prototype data.

**Acceptance criteria:**
- The navigation sidebar, Conversation History panel, chat header, read-only badge, empty message state and composer are present in `assistant.html` before scripts or API calls run.
- History and message containers start at zero threads and zero messages. Sample titles such as `BSCpE 3-A Grade Discrepancy` and `Summarize Attendance Batch #0142` are not present in markup or page scripts.
- Threads are created only by a faculty action (New chat or a submitted prompt), titled from the first real prompt, grouped into `Today`, `Previous 7 Days` and `Older`, and highlighted when active. Selecting a thread restores its real messages.
- Starter chips populate the composer only; they never send a prompt or fabricate an answer. `Enter` submits and `Shift+Enter` inserts a newline.
- Questions continue to use `POST /api/assistant/ask` through the shared API helper, so the session cookie and `X-SmartDoc` header are preserved. Answers retain the SQL preview, safety checks and CSV export actions.
- Failed queries render an error in the active thread and leave the composer usable; history is stored only in the current browser session and never crosses faculty accounts.
- `window.SmartDocAssistant.loadThreads(threadsArray)` replaces the visible threads and restores the empty state for `[]`, so a later backend can hydrate history without changing the UI.
- The workspace uses the shared hairline, navy and amber tokens and stays legible in both themes down to the mobile breakpoint.

**Maps to:** O1, O3c

---

#### FR-32 — Faculty overview home dashboard

**Requirement:** The faculty portal shall provide a Home landing page that renders a complete static shell — navigation, header, status pill, roster CTA, four KPI cards, empty Recent batches card and Quick actions — and shall replace the default zeros and empty state only with data from existing backend endpoints.

**Acceptance criteria:**
- `index.html` ships every element before scripts or API calls run: `Faculty overview`, the subtitle, `Kiosk Online`, `Upload class roster`, four KPI cards reading `0`, the empty `No batches scanned yet` block and three Quick actions.
- Home is the first of the six identical sidebar destinations; its active marker is derived from the URL, including the directory URL `/portal/`, and no page hardcodes an active item.
- `Papers scanned` is the sum of `actual_count` from `GET /api/portal/batches`, `Needs review` the sum of `flagged`, `Assigned sections` the length of `sections` from `GET /api/account`, and `Exported ledgers` the count of `EXPORT` entries visible from `GET /api/portal/audit`. No KPI is seeded with a sample number.
- Recent batches stays empty until `GET /api/portal/batches` returns rows, then shows a compact four-column table (`Batch`, `Section`, `Papers`, `Status`); an empty array restores the empty state.
- `Upload class roster` links to the existing import block in `settings.html#import-class-list`. All requests go through the shared API helper, so the session cookie and `X-SmartDoc` header are preserved; no new backend route or table is introduced.
- No kiosk heartbeat endpoint exists. The `Kiosk Online` pill is therefore a static shell label; `window.SmartDocHome.setKioskStatus()` allows a future status feed to replace it without changing markup, and no fake online/offline transition is generated.
- A failed or partial API load leaves the counters at `0`, keeps the empty state and reports a warning; it never displays prototype data.
- `window.SmartDocHome` exposes `setKpi`, `renderBatches`, `setKioskStatus` and `load` so tests and later data sources can hydrate the same view.
- The dashboard uses the shared navy, hairline, muted-text and token aliases and remains legible in both themes through the mobile breakpoint.

**Maps to:** O1, O3c

---

## 4. Non-functional requirements

### 4.1 Security and privacy

#### NFR-SEC-01 â€” Deny-by-default access control

**Target:** **100%** of protected operations require an authenticated, authorized faculty session; **0** unauthenticated or cross-faculty successes in the access-control test matrix.  
**Verification:** Endpoint/page access matrix with at least two faculty accounts and one unauthenticated client.  
**Maps to:** O1

#### NFR-SEC-02 â€” No raw student identifiers in cloud traffic

**Target:** **0** raw student names and **0** raw student numbers in cloud-bound payloads, cloud logs, or cloud error traces.  
**Verification:** Intercept and inspect all outbound requests and cloud logs during the test run.  
**Maps to:** O1

#### NFR-SEC-03 â€” Read-only natural-language querying

**Target:** **100%** of NLQ-generated queries pass the allowlist; **0** write, DDL, or multi-statement queries execute.  
**Verification:** Adversarial query suite and SQL execution logs.  
**Maps to:** O1, O2e

#### NFR-SEC-04 â€” Audit completeness

**Target:** **100%** of defined security, ingestion, review, template-write, and query events produce an audit record with timestamp, actor, action, entity, and outcome.  
**Verification:** Audit-log inspection against the event checklist.  
**Maps to:** O1, O3c

### 4.2 Performance

#### NFR-PERF-01 â€” Extraction quality

**Target:** Report per-field and aggregate Extraction Accuracy, Precision, Recall, and F1-score on the held-out ground-truth set. The numeric pass thresholds are **TBD** because the thesis names the metrics but does not state thresholds.  
**Verification:** Evaluation harness on the benchmark dataset; retain predictions and ground truth.  
**Maps to:** O2a, O2b, O2c, O2d  
**Ambiguity:** Thresholds and metric definitions. See OQ-01 and OQ-02.

#### NFR-PERF-02 â€” Query execution accuracy

**Target:** Report Query Execution Accuracy on the golden question set. The numeric pass threshold is **TBD**.  
**Verification:** Golden question set with expected answers; include failed, ambiguous, and out-of-schema questions.  
**Maps to:** O2e  
**Ambiguity:** Definition of a correct query result. See OQ-03.

#### NFR-PERF-03 â€” Response latency

**Target:** Report p50 and p95 end-to-end response latency for NLP queries. The numeric pass thresholds are **TBD**.  
**Verification:** Timestamp from question submission to answer rendered; report the full distribution and failures.  
**Maps to:** O2f  
**Ambiguity:** Latency boundary and percentile target. See OQ-04.

#### NFR-PERF-04 â€” Ingestion throughput

**Target:** Report pages per minute for a defined stack size and paper mix. The numeric pass threshold is **TBD** and must be compared with the manual baseline.  
**Verification:** Timed end-to-end ingestion runs; record start, end, page count, and failures.  
**Maps to:** O3a  
**Ambiguity:** Throughput definition and target. See OQ-01.

#### NFR-PERF-05 â€” Document feed success rate

**Target:** Report successful feeds divided by attempted sheets, with the failure taxonomy reported separately. The numeric pass threshold is **TBD**.  
**Verification:** Controlled feed trials with known sheet counts and injected faults.  
**Maps to:** O3a  
**Ambiguity:** What counts as a successful feed. See OQ-14.

#### NFR-PERF-06 â€” Processing time reduction versus manual workflow

**Target:** Report the percentage reduction in processing time versus the manual faculty baseline for the same paper volume. The numeric pass threshold is **TBD**.  
**Verification:** Time-and-motion comparison using the same document set and task definition.  
**Maps to:** O3a  
**Ambiguity:** Baseline task boundaries and target. See OQ-01.

#### NFR-PERF-07 â€” Class-record population accuracy

**Target:** **100%** of confirmed scanned pages placed in the correct student row and paper-type column on the benchmark; **100%** of original formula cells unchanged; **0** writes for unscanned or unconfirmed pages.  
**Verification:** Cell-by-cell comparison against expected output and formula-level diff.  
**Maps to:** O3b

### 4.3 Usability and software quality

#### NFR-USE-01 â€” ISO/IEC 25010 Functional Suitability evaluation

**Target:** Evaluate Functional Suitability with the thesis's structured questionnaire administered to **30 faculty members**; report results per instrument item and overall. The acceptance rating is **TBD** because the source does not state a passing score.  
**Verification:** Questionnaire administration and statistical summary.  
**Maps to:** O3c  
**Ambiguity:** Subcharacteristics, rating scale, and acceptance level. See OQ-15.

#### NFR-USE-02 â€” ISO/IEC 25010 Interaction Capability evaluation

**Target:** Evaluate Interaction Capability with the thesis's structured questionnaire administered to **30 faculty members**; report results per instrument item and overall. The acceptance rating is **TBD**.  
**Verification:** Questionnaire administration and statistical summary.  
**Maps to:** O3c  
**Ambiguity:** Subcharacteristics, rating scale, and acceptance level. See OQ-15.

#### NFR-USE-03 â€” Formative user testing with five faculty

**Target:** **5 faculty members** participate in task-based user testing. Record task completion, time on task, assistance required, and observed errors. The pass threshold is **TBD**.  
**Verification:** Moderated task sessions and observation notes.  
**Maps to:** O3c  
**Ambiguity:** Task list and relationship to the 30-person evaluation. See OQ-15.

#### NFR-USE-04 â€” Error prevention in uncertain cases

**Target:** **0** low-confidence or unmatched records are accepted without an explicit faculty decision.  
**Verification:** Review-queue test cases and audit inspection.  
**Maps to:** O3b, O3c

### 4.4 Availability and data integrity

#### NFR-AVAIL-01 â€” Availability during evaluation

**Target:** Measure availability across the evaluation sessions and report all downtime. The numeric uptime target is **TBD** because the source does not state one.  
**Verification:** Health checks and session logs.  
**Maps to:** O1, O3a

#### NFR-AVAIL-02 â€” Durability of accepted records

**Target:** **100%** of accepted records survive an application restart; **0** accepted pages are lost.  
**Verification:** Restart test and record-count reconciliation.  
**Maps to:** O1, O3a

#### NFR-AVAIL-03 â€” Safe recovery from an interrupted session

**Target:** An interrupted session resumes or is explicitly marked incomplete; **0** duplicate or lost page sequence numbers after recovery.  
**Verification:** Fault-injection test during ingestion.  
**Maps to:** O3a

#### NFR-AVAIL-04 â€” Cloud outage does not corrupt local data

**Target:** **0** accepted records or template writes are corrupted or lost when the cloud AI is unavailable. The exact offline workflow is **TBD**.  
**Verification:** Simulated cloud/API outage during ingestion, validation, and querying.  
**Maps to:** O1, O3a

**Ambiguity:** Whether scanning/OCR must continue offline is not stated. See OQ-20.

#### NFR-AVAIL-05 â€” Atomic class-record writes

**Target:** **0** partially written class records after a simulated failure; the template remains either unchanged or fully updated.  
**Verification:** Failure injection during template population and file comparison.  
**Maps to:** O3b

### 4.5 Compatibility constraints

#### NFR-COMPAT-01 â€” Supported media and template compatibility

**Target:** Accept only single-page A4 or Short/Letter (8.5 Ã— 11 in) sheets of 70â€“80 gsm with black or blue handwritten scores and the supported `.xlsx` class record format; **0** unsupported inputs silently accepted.  
**Verification:** Media compatibility test set and template fixtures.  
**Maps to:** O1, O2a  
**Ambiguity:** Paper-size definitions and detection method. See OQ-16.

#### NFR-COMPAT-02 â€” Excel compatibility of the populated template

**Target:** **100%** of populated benchmark templates open in Microsoft Excel without repair prompts, with formulas and supported formatting intact.  
**Verification:** Open-and-inspect test in the target Excel version.  
**Maps to:** O3b

---

## 5. Traceability matrix

**Objective codes:** O1 = design/integration; O2aâ€“O2d = extraction accuracy/precision/recall/F1; O2e = query execution accuracy; O2f = response latency; O3a = throughput/feed success/time reduction; O3b = class-record placement/formula preservation; O3c = ISO/IEC 25010 Functional Suitability and Interaction Capability.

| Requirement | Short description | Thesis objective | Verification method |
|---|---|---|---|
| FR-01 | Authorized access only | O1, O3c | Access-control test |
| FR-02 | Record-level faculty isolation | O1 | Two-account access test |
| FR-03 | Faculty attribution on records | O1 | Database/audit inspection |
| FR-04 | Audit trail and evaluation evidence | O1, O3a, O3c | Audit-log inspection |
| FR-05 | Scan session setup | O1, O3b | Demonstration/test |
| FR-06 | Excel template upload and validation | O1, O3b | Valid/invalid template fixtures |
| FR-07 | Template row/column mapping | O1, O3b | Mapping test |
| FR-08 | Paper classification mapping | O2a, O3b | Ground-truth placement test |
| FR-09 | Straight-through single-page feed | O1, O3a | Hardware feed test |
| FR-10 | Feed-failure pause and resume | O3a | Fault injection |
| FR-11 | Supported media enforcement | O1, O2a | Media test set |
| FR-12 | Seven-field extraction | O1, O2a | Ground-truth benchmark |
| FR-13 | Field confidence and status | O2a, O3b | Inspection/review test |
| FR-14 | Student Number matching | O1, O3b | Roster matching test |
| FR-15 | Extraction metrics | O2aâ€“O2d | Evaluation harness |
| FR-16 | Edge pseudonymization before cloud | O1 | Payload/log interception |
| FR-17 | Cloud AI validation | O1, O2a, O3b | Validation test set |
| FR-18 | Faculty review queue | O1, O3b | Review workflow test |
| FR-19 | No auto-write of uncertain records | O3b | Negative test |
| FR-20 | Local SQLite persistence | O1 | Restart/persistence test |
| FR-21 | Faculty record retrieval | O1, O3c | Retrieval test |
| FR-22 | Correct student/paper-type placement | O3b | Cell-by-cell comparison |
| FR-23 | Formula and format preservation | O3b | Formula diff |
| FR-24 | Natural-language query interface | O1, O2e, O2f | Demonstration/test |
| FR-25 | Read-only allowlisted query execution | O1, O2e | Adversarial SQL tests |
| FR-26 | Query accuracy and latency measurement | O2e, O2f | Golden-question benchmark |
| FR-27 | End-to-end kiosk workflow | O1 | End-to-end test |
| FR-28 | Consistent portal navigation and appearance | O1, O3c | UI smoke + nav-state checks |
| FR-29 | Empty-state-first portal views | O1, O3c | UI smoke + empty-state checks |
| FR-30 | Data retention configuration and guarded purge | O1, O3c | UI smoke + retention/purge checks |
| FR-31 | AI assistant conversation workspace | O1, O3c | UI smoke + assistant workspace checks |
| FR-32 | Faculty overview home dashboard | O1, O3c | UI smoke + home empty-state/hydration checks |
| NFR-SEC-01 | Deny-by-default access control | O1 | Access matrix |
| NFR-SEC-02 | No raw identifiers in cloud | O1 | Traffic/log inspection |
| NFR-SEC-03 | Read-only NLQ execution | O1, O2e | SQL log inspection |
| NFR-SEC-04 | Audit completeness | O1, O3c | Event checklist |
| NFR-PERF-01 | Extraction quality metrics | O2aâ€“O2d | Benchmark |
| NFR-PERF-02 | Query execution accuracy | O2e | Golden-question benchmark |
| NFR-PERF-03 | Response latency | O2f | Timed query runs |
| NFR-PERF-04 | Ingestion throughput | O3a | Timed ingestion runs |
| NFR-PERF-05 | Feed success rate | O3a | Controlled feed trials |
| NFR-PERF-06 | Processing time reduction | O3a | Manual-vs-system timing |
| NFR-PERF-07 | Class-record population accuracy | O3b | Cell/formula comparison |
| NFR-USE-01 | Functional Suitability evaluation | O3c | 30-faculty questionnaire |
| NFR-USE-02 | Interaction Capability evaluation | O3c | 30-faculty questionnaire |
| NFR-USE-03 | Formative testing with five faculty | O3c | Moderated task sessions |
| NFR-USE-04 | Error prevention in uncertain cases | O3b, O3c | Review test/audit |
| NFR-AVAIL-01 | Availability during evaluation | O1, O3a | Uptime measurement |
| NFR-AVAIL-02 | Durability of accepted records | O1, O3a | Restart test |
| NFR-AVAIL-03 | Safe session recovery | O3a | Fault injection |
| NFR-AVAIL-04 | Cloud outage data safety | O1, O3a | Outage simulation |
| NFR-AVAIL-05 | Atomic template writes | O3b | Failure injection |
| NFR-COMPAT-01 | Supported media/template compatibility | O1, O2a | Fixture test set |
| NFR-COMPAT-02 | Excel compatibility | O3b | Open-and-inspect test |

**Implementation note (2026-11-09):** FR-16’s local half is implemented: the `student_pseudonyms` mapping, token creation, local resolution, and a cloud payload builder tested to contain zero raw names/numbers. FR-17’s validation client, strict response schema, validation log, and quarantine buffer are also implemented and tested with mocked HTTP. Remaining verification: a live cloud provider run, NLQ question redaction, and template population. NFR-SEC-02 therefore remains partially verified: the payload boundary is tested, but live traffic interception is still target work.

---

## 6. Out of scope

The following are excluded because they are stated limitations of the thesis, not because they are technically unimportant.

### 6.1 Excluded capabilities

- Automated essay grading.
- Multi-page document stitching or reconstruction.
- Student performance prediction or learning analytics.
- API integration with enterprise university portals.
- Multi-campus implementation.
- Field testing (as distinct from controlled user testing and evaluation at BUP).
- Class record formats other than the one standard university-aligned format.
- Templates containing macros, embedded objects, or nonstandard structures.
- Scores for papers that were not scanned.
- Automatic logging of unmatched or low-confidence results without faculty review.
- Generation of reports from the database; the source explicitly assigns report generation to the faculty.
- Altering or recreating the instructor's pre-set formulas.
- Grading beyond the formulas already present in the template.
- Connection to the official university registrar.
- Extracting course/subject from the document; it is selected with the session/template.
- Documents other than single-page graded assessment papers (quizzes, activity sheets, examination cover pages).
- Paper outside A4 or Short/Letter (8.5 Ã— 11 in), 70â€“80 gsm, with a handwritten numerical score in standard black or blue ink.
- Any field beyond the seven defined parameters.

### 6.2 Deliberately not specified

The source does not state requirements for the following, so they are **not** included as requirements and are listed as open questions instead: data-retention period, encryption at rest, offline operation, session timeout, audit-log immutability, backup/recovery objectives, and export/report formats. Adding them here would invent scope.

---

## 7. Assumptions

These are working assumptions needed to make the requirements testable. They are **not confirmed by the source** and should be accepted or corrected before development or evaluation.

| ID | Assumption | Impact if wrong |
|---|---|---|
| A-01 | Faculty accounts are pre-provisioned and authorized for the study; the authentication method is an implementation choice. | Access-control tests and account lifecycle requirements would change. |
| A-02 | The uploaded class record template contains the student roster and Student Numbers needed for matching. | A separate roster source would be required. |
| A-03 | The template has identifiable student rows and paper-type columns for the supported assessment types. | FR-07/FR-08 cannot be implemented without a mapping convention. |
| A-04 | Program, year level, block, and course/subject selected at session start are authoritative; extracted values are validation evidence, not placement authority. | If extracted values override session values, matching and placement rules change. |
| A-05 | The edge performs OCR and pseudonymization; the cloud performs AI validation and NLP query generation. | If OCR or pseudonymization is cloud-side, the privacy and latency requirements change. |
| A-06 | The edge can maintain a local pseudonym-to-student mapping without sending it to the cloud. | FR-16 and NFR-SEC-02 cannot be met as written. |
| A-07 | A4 (210 Ã— 297 mm) and Short/Letter (8.5 Ã— 11 in) are distinct supported sizes. | A single â€œA4/Shortâ€ media class would be incorrect. |
| A-08 | â€œPaper Classificationâ€ means the assessment type used to select the template column (for example, quiz, activity, examination). | The seven-field schema and template mapping would need revision. |
| A-09 | The 5-faculty user testing and the 30-faculty questionnaire evaluation are both conducted at BUP and may use overlapping participants. | Sample-size and evaluation-design requirements would change. |
| A-10 | Evaluation data is handled under RA 10173, using authorized real records or anonymized/synthetic equivalents; â€œfield testingâ€ is excluded. | Data-handling approval and test fixtures would change. |
| A-11 | The cloud AI service is available during formal evaluation; its provider/model is not fixed by the thesis. | Latency and accuracy results would be provider-dependent. |
| A-12 | The template's existing formulas are the only grading logic the system may rely on. | Any additional computation would violate the stated limitation. |
| A-13 | The official unit name is â€œEngineering and Technology Department, Bicol University Polangui,â€ despite one sentence saying â€œEngineering Department.â€ | The research setting description would need correction. |

---

## 8. Open questions and ambiguities

Each item below is a point where the source is silent, contradictory, or underspecified. These are **not** resolved by guessing in this document.

### 8.1 Metrics and acceptance thresholds

| ID | Open question | Affected requirements | Why it matters |
|---|---|---|---|
| OQ-01 | What are the numeric pass thresholds for extraction accuracy, precision, recall, F1, query execution accuracy, response latency, throughput, feed success rate, processing time reduction, and usability? | NFR-PERF-01â€“06, NFR-USE-01â€“03, FR-13 | The thesis names metrics but states no thresholds; without them, â€œpassâ€ is undefined. |
| OQ-02 | Is extraction accuracy measured per field, per document, or per character? What normalization applies to names, dates, and scores? Is averaging macro or micro? | FR-12, FR-15, NFR-PERF-01 | Different definitions produce different scores and cannot be compared. |
| OQ-03 | Does â€œQuery Execution Accuracyâ€ mean the generated SQL executes, the result set is correct, or the natural-language answer is correct? | FR-25, FR-26, NFR-PERF-02 | The evaluation benchmark and scoring rules depend on this. |
| OQ-04 | What are the latency start/end boundaries and the target percentile? What query timeout and row limit are acceptable? | FR-25, FR-26, NFR-PERF-03 | Latency and safety limits are otherwise unverifiable. |
| OQ-25 | For Precision/Recall/F1, what counts as a true positive for a field: exact string match, normalized match, numeric tolerance, or document-level correctness? | FR-15, NFR-PERF-01 | The metric cannot be computed consistently without a matching rule. |

### 8.2 Architecture, cloud boundary, and privacy

| ID | Open question | Affected requirements | Why it matters |
|---|---|---|---|
| OQ-05 | What is the â€œagentic schemaâ€? Is it a JSON schema, a set of validation rules, or a prompt contract? Who owns it? | FR-17 | Validation behavior and test fixtures depend on it. |
| OQ-06 | Are the cloud AI validation agent and the NLP query agent the same component or separate services? Which functions run on the edge versus the cloud? | FR-16, FR-17, FR-24, FR-25 | The architecture, data flow, and latency budget depend on the split. |
| OQ-07 | Exactly which data crosses the cloud boundary: pseudonymous ID only, OCR text, cropped images, or full page images? | FR-16, NFR-SEC-02 | Pseudonymization is insufficient if raw names appear in images or OCR text. |
| OQ-17 | What pseudonymization technique is required (tokenization, salted hashing, reversible mapping), and is encryption at rest required under RA 10173? | FR-16, FR-20, NFR-SEC-02 | â€œPseudonymizationâ€ alone does not define a testable control. |
| OQ-18 | What authentication method, session timeout, and account-provisioning process are required? | FR-01, NFR-SEC-01 | â€œOnly authorized usersâ€ does not define how authorization is established or expires. |
| OQ-19 | Does the requirement to flag uncertain â€œAI agent search resultsâ€ apply only to extraction/validation, or also to NLP query answers? | FR-18, FR-24 | It determines whether query answers need confidence flags and review. |
| OQ-20 | Is offline scanning/OCR required when the cloud is unavailable? What are the availability and recovery targets? | NFR-AVAIL-01, NFR-AVAIL-04 | The source does not state uptime or offline behavior. |

### 8.3 Documents, matching, and templates

| ID | Open question | Affected requirements | Why it matters |
|---|---|---|---|
| OQ-08 | How is Paper Classification determined: OCR from the paper, faculty selection, or template context? What are the allowed values? | FR-08, FR-12 | The source lists it as an extracted field but does not define its source or vocabulary. |
| OQ-09 | Where does the class roster come from, and is name matching an allowed fallback when Student Number is missing or unreadable? | FR-14, FR-22 | Matching accuracy and review rules depend on it. |
| OQ-10 | The source says template-upload rights are granted â€œlater.â€ Is template upload part of the initial release, a later phase, or out of scope for the prototype? | FR-06 | The release scope and acceptance testing depend on it. |
| OQ-11 | Program, Year and Block are both extracted fields and session selections. Which value is authoritative when they conflict, and must they match for automatic acceptance? | FR-05, FR-12, FR-17, FR-18 | Determines whether a mismatch is a validation failure or only a review trigger. |
| OQ-12 | What should happen when the same student and paper type are scanned twice: overwrite, reject, flag, or keep both? | FR-22 | Silent overwrite could corrupt the class record. |
| OQ-13 | What is the exact supported template structure: sheet names, merged cells, header layout, target cells, formulas, and formatting? | FR-06, FR-07, FR-23, NFR-COMPAT-02 | A reference template is required to implement and test population. |
| OQ-14 | What feed-fault taxonomy and recovery procedure are required (jam, multi-feed, empty tray, skew, etc.), and what counts as a â€œsuccessful feedâ€? | FR-10, NFR-PERF-05 | Feed success rate cannot be measured consistently without definitions. |
| OQ-16 | Are A4 and Short/Letter both required, and how should the kiosk detect or enforce the size and 70â€“80 gsm weight? | FR-11, NFR-COMPAT-01 | The stated size â€œA4 or Short Letter (8.5 Ã— 11 in)â€ conflates two standards. |
| OQ-21 | Which of the seven fields are handwritten versus printed? What date formats and score formats must be supported? | FR-12 | OCR difficulty and ground-truth labeling depend on it. |
| OQ-22 | What retrieval screens and filters are required for faculty records and populated class records? | FR-21 | The source says retrieval should be easy but does not define the interface. |

### 8.4 Evaluation design

| ID | Open question | Affected requirements | Why it matters |
|---|---|---|---|
| OQ-15 | Which ISO/IEC 25010 subcharacteristics are covered, what rating scale is used, and what score counts as acceptable? How do the 5-faculty user test and the 30-faculty evaluation relate? | NFR-USE-01â€“03 | The quality evaluation cannot be scored without an instrument and threshold. |
| OQ-23 | Is â€œfield testingâ€ excluded entirely, or does the BUP user testing count as field testing? Will real student records be used? | A-10, NFR-USE-03 | This affects ethics approval, data handling, and evaluation design. |
| OQ-24 | What is the manual-workflow baseline for throughput and processing-time reduction: per paper, per batch, or per class record? | NFR-PERF-04, NFR-PERF-06 | The percentage reduction is meaningless without a defined baseline. |

---

## 9. Requirement-to-objective coverage check

| Objective | Covered by |
|---|---|
| O1 â€” Design/integration | FR-01â€“FR-27 (all functional areas), NFR-SEC-01â€“04, NFR-AVAIL-01/02/04 |
| O2a â€” Extraction Accuracy | FR-08, FR-11â€“FR-13, FR-15, FR-17, NFR-PERF-01, NFR-COMPAT-01 |
| O2b â€” Precision | FR-15, NFR-PERF-01 |
| O2c â€” Recall | FR-15, NFR-PERF-01 |
| O2d â€” F1-score | FR-15, NFR-PERF-01 |
| O2e â€” Query Execution Accuracy | FR-24â€“FR-26, NFR-SEC-03, NFR-PERF-02 |
| O2f â€” Response Latency | FR-24, FR-26, NFR-PERF-03 |
| O3a â€” Throughput/feed success/time reduction | FR-04, FR-09, FR-10, NFR-PERF-04â€“06, NFR-AVAIL-02/03 |
| O3b â€” Placement accuracy/formula preservation | FR-05â€“FR-08, FR-13, FR-14, FR-17â€“FR-19, FR-22, FR-23, NFR-PERF-07, NFR-AVAIL-05, NFR-COMPAT-02 |
| O3c â€” ISO/IEC 25010 quality | FR-01, FR-04, FR-21, NFR-SEC-04, NFR-USE-01â€“04 |

No requirement in this document is traced to an objective outside O1â€“O3c.

---

## 10. Items intentionally left unresolved

The following are **not** requirements because resolving them would require a decision from the researcher or adviser:

- Exact numeric thresholds for all performance and usability metrics.
- Exact cloud/edge deployment topology and AI provider.
- Exact pseudonymization algorithm and data-at-rest protection.
- Exact template cell map and supported Excel features.
- Exact duplicate-scan policy.
- Exact offline behavior and availability target.
- Exact evaluation instrument, rating scale, and participant overlap.
- Exact paper-size detection method and handwriting scope.

These are recorded in Section 8 rather than silently assumed.



