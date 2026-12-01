# SmartDoc Kiosk — Architecture

**Status:** Proposed architecture for thesis implementation  
**Source:** `docs/REQUIREMENTS.md`  
**Baseline:** The current repository is a working subset: FastAPI + SQLite + vanilla-JS kiosk/portal, with simulated feeder and OCR. This document describes the **target** architecture for the requirements. It does not claim that every component below is already implemented.

**Scope rule:** Every component and decision below exists to satisfy a requirement or objective in `REQUIREMENTS.md`. Items outside the thesis scope are not introduced.

---

## 1. Architectural goals and constraints

| Driver | Architectural consequence |
|---|---|
| O1 — integrate feed, edge OCR, edge pseudonymization, cloud AI, local storage, template population, NLQ | Split the system into an edge/kiosk runtime and a cloud AI boundary; keep the local API as the orchestrator. |
| O2a–O2d — measure extraction quality | OCR output must retain raw text, normalized values, field confidence, and ground-truth comparison data. |
| O2e–O2f — measure query accuracy and latency | NLQ requests must be logged with generated SQL, outcome, row count, and end-to-end latency. |
| O3a — throughput, feed success, processing time | Feed events, page timestamps, and session counters must be first-class data, not inferred from logs. |
| O3b — correct placement and formula preservation | Template cell mapping must be explicit; writes must be atomic and formula-preserving. |
| O3c — Functional Suitability and Interaction Capability | Kiosk and portal must expose clear states, review actions, and recoverable errors. |
| RA 10173 / FR-16 / NFR-SEC-02 | Raw student identifiers stay local; only pseudonymous tokens and non-identifying field values cross the cloud boundary. |
| FR-02 / FR-19 / FR-25 | Authorization and read-only query limits are enforced server-side, not in the UI. |
| Single kiosk, BUP LAN, six-month study | Prefer a small, operable, single-node deployment over distributed infrastructure. |

**Non-goals:** multi-campus deployment, multi-page stitching, essay grading, enterprise portal integration, and field testing are out of scope. See `REQUIREMENTS.md` §6.

---

## 2. Proposed stack, alternatives, and tradeoffs

The stack deliberately keeps the repository's existing baseline where it already fits the requirements. Replacing a working, low-ops component would add risk without adding thesis value.

| Layer | Proposed | Alternatives considered | Tradeoff / reason |
|---|---|---|---|
| Runtime | **Python 3.12 + Uvicorn** | Node.js/TypeScript, Go, Java | Python has the strongest local OCR/ML ecosystem (OpenCV, PaddleOCR) and matches the existing code. Node/Go are faster for I/O but weaker for OCR tooling. |
| Web/API | **FastAPI** | Flask, Django, Express/NestJS | FastAPI gives typed request models, dependency injection, async endpoints, and easy testability. Django adds an admin/ORM stack the kiosk does not need; Flask is lighter but requires more manual validation. |
| UI | **HTML + CSS + vanilla JavaScript, no build step** | React, Vue, Svelte | No build pipeline, works offline, easy to service on a kiosk. Cost: manual state management and fewer component conventions. A framework would help scale the portal but is unnecessary for this single-team, screen-driven UI. |
| Database | **SQLite in WAL mode** | PostgreSQL, MySQL, DuckDB | SQLite is embedded, ACID, zero-ops, and appropriate for one kiosk with a single writer. PostgreSQL would add concurrent clients and operational overhead; DuckDB is analytical, not the transactional system of record. |
| OCR | **OpenCV preprocessing + PaddleOCR-VL on the edge** | Tesseract, cloud OCR (Google Vision/AWS Textract/Azure Document Intelligence) | Edge OCR keeps page images and student identity local. Cloud OCR may improve handwriting accuracy but sends raw documents off-device, conflicting with the privacy target and adding latency/cost. PaddleOCR is heavier on CPU; benchmark before committing. |
| Cloud AI | **Provider-agnostic LLM API; Anthropic Claude is the current baseline** | OpenAI GPT, Azure OpenAI, local Llama/Mistral | A hosted model gives stronger schema validation and NLQ generation than a small local model. It creates cloud dependency, latency, and data-egress controls. A local model is a fallback if cloud egress is not approved. See ADR-0011. |
| NLQ safety | **LLM-generated SQL + `sqlglot` validator + read-only scoped SQLite views** | Free-form SQL, semantic-layer/DSL, fixed intent templates only | LLM + validator preserves natural-language flexibility while keeping execution bounded. Fixed intents are safer but fail the “natural language” intent; free-form SQL is unacceptable. |
| Excel engine | **`openpyxl`** | LibreOffice headless/UNO, `xlsxwriter`, direct OOXML editing | `openpyxl` is pure Python and preserves formulas/styles for normal `.xlsx` files. It does not support macros, which are explicitly out of scope. LibreOffice is heavier and introduces a desktop dependency. |
| Authentication | **Argon2 password/PIN hashes + signed HttpOnly cookies + CSRF header** | OAuth/OIDC, server-side session table, SSO | Simple, self-contained, and already proven in the baseline. No university IdP integration is in scope. A session table would ease revocation but adds state; the current signed-token approach is sufficient for one kiosk. |
| Feeder control | **Serial/Arduino controller behind a small hardware service interface** | USB HID, PLC, vendor scanner SDK | Serial is cheap and adequate for a straight-through feeder. It requires a custom fault protocol and careful simulation/testing. |
| Deployment | **Ubuntu/Debian mini PC + `systemd` + Caddy + Chromium kiosk** | Docker Compose, Kubernetes, cloud-hosted | A single-node deployment is simple, testable, and appropriate for BUP. Containers add reproducibility but also update/ops overhead. Kubernetes is far beyond scope. |
| Files | **Local filesystem for images/templates, paths guarded by a storage service** | S3/MinIO, database BLOBs | Local files are fast and simple; backups and retention must be handled explicitly. Object storage adds a network dependency and another credential surface. |

### 2.1 Stack decision summary

- Keep **FastAPI + SQLite + vanilla JS** as the baseline.
- Add a **separate edge OCR worker** rather than embedding model inference in request handlers.
- Add a **pseudonymization service** at the edge boundary.
- Add a **template engine** that writes only mapped cells and preserves formulas.
- Add a **schema-bounded NLQ guard** around the cloud LLM.
- Add a **DB-backed validation queue** so cloud latency does not stall the feeder.
- Keep the **cloud boundary narrow**: validation and SQL generation only; no raw identifiers.

See ADRs `0002`, `0003`, `0006`, `0007`, `0010`, and `0011`.

---

## 3. System architecture

### 3.1 Container/component diagram

```mermaid
flowchart LR
    subgraph Clients["Clients"]
        Kiosk["Kiosk touchscreen UI<br/>Chromium, localhost"]
        Browser["Faculty / admin browser<br/>HTTPS portal"]
    end

    subgraph Edge["Edge / kiosk mini PC — trusted local boundary"]
        Caddy["Caddy reverse proxy<br/>TLS termination"]
        API["FastAPI application<br/>orchestration, auth, review, template writes"]
        Feeder["Feeder/scanner controller<br/>serial or simulated"]
        OCR["Edge OCR worker<br/>OpenCV + PaddleOCR-VL"]
        Pseudo["Pseudonymizer<br/>local token mapping"]
        Worker["Validation worker<br/>DB-backed queue, retry"]
        DB[("SQLite WAL<br/>local system of record")]
        Files[("Local files<br/>page images, templates")]
        Template["Template engine<br/>openpyxl, cell mapping"]
    end

    subgraph Cloud["Cloud boundary — no raw student identifiers"]
        Validator["AI validation agent<br/>schema + confidence checks"]
        NLQ["NLQ LLM<br/>question to candidate SELECT"]
    end

    Kiosk -->|localhost HTTP| API
    Browser -->|HTTPS 443| Caddy
    Caddy -->|127.0.0.1:8000| API
    API -->|start / pause / resume| Feeder
    Feeder -->|sheet events, fault codes| API
    API -->|page image| OCR
    OCR -->|seven fields + confidence| API
    API --> Pseudo
    Pseudo -->|pseudonym token| API
    API --> DB
    API --> Files
    API -->|enqueue page| Worker
    Worker -->|claim pending page| DB
    Worker -->|confirmed score + cell| Template
    Worker -->|token + non-identifying fields| Validator
    Validator -->|pass / review / reject + reason| Worker
    Template --> Files
    Template --> DB
    API -->|schema + pseudonymized question| NLQ
    NLQ -->|candidate SELECT| API
```

### 3.2 Component responsibilities

| Component | Responsibility | Requirements served |
|---|---|---|
| Kiosk UI | Faculty sign-in, session setup, scan controls, fault display, completion status. | FR-01, FR-05, FR-09, FR-10 |
| Portal UI | Template upload, review queue, records, NLQ, audit. | FR-06, FR-18, FR-21, FR-24 |
| FastAPI application | Authorization, session orchestration, review decisions, template writes, audit, API surface. | FR-01–FR-04, FR-19, FR-22–FR-25 |
| Feeder controller | Feed one sheet at a time, report sequence and fault codes, pause/resume. | FR-09, FR-10, NFR-PERF-05 |
| Edge OCR worker | Preprocess, OCR, extract seven fields, retain raw text and confidence. | FR-11–FR-13, O2a |
| Pseudonymizer | Replace names/numbers with local tokens before cloud egress; resolve tokens locally. | FR-16, NFR-SEC-02 |
| Validation worker | Claim pending pages from the DB queue, call the cloud validator, retry transient failures, and create review tasks. | FR-13, FR-17, NFR-AVAIL-04 |
| SQLite | Durable local system of record for sessions, pages, extractions, reviews, results, audit. | FR-20, NFR-AVAIL-02 |
| Template engine | Validate `.xlsx`, map student/paper cells, write confirmed scores atomically, preserve formulas. | FR-06–FR-08, FR-22, FR-23 |
| Cloud validator | Check extraction against schema and return pass/review/reject with reason. | FR-17 |
| Cloud NLQ LLM | Convert a pseudonymized question plus schema into a candidate SELECT. | FR-24–FR-26 |
| SQL guard | Parse, allowlist, scope, and execute read-only queries with limits. | FR-25, NFR-SEC-03 |

### 3.3 Trust boundaries and data classification

| Data | Stored at edge | Sent to cloud | Notes |
|---|---|---|---|
| Raw page image | Yes, local files | No | Retained only as long as the retention policy allows (OQ-20). |
| Student name | Yes, local DB | No | Replaced by a pseudonym token before egress. |
| Student number | Yes, local DB | No | Primary matching key; never sent raw. |
| Program / year / block | Yes | Only as non-identifying classification if needed | May be inferred from session context instead. |
| Submission date / score / paper classification | Yes | Yes, as assessment data | Not directly identifying in the cloud payload. |
| Pseudonym token | Yes, local mapping | Yes | Opaque; no direct identifier. |
| Template `.xlsx` | Yes, local files | No | Contains roster; must not leave the edge. |
| NLQ question | Yes, local log | Pseudonymized text only | Student names/numbers in a question must be tokenized first. |
| Generated SQL | Yes, local log | Returned from cloud | Contains tokens, not raw identifiers. |
| Audit log | Yes, local DB | No | Local-only evidence for evaluation and RA 10173 review. |

**Rule:** The cloud boundary receives the minimum data needed for validation or SQL generation. Only local edge processes (the API, validation worker, and template engine) may write the database or the Excel template.

---

## 4. Data architecture

### 4.1 Design rules

- **Normalize to third normal form.** Program, block, course, section, student, template, page, extraction, validation, review, and result are separate entities.
- **One row per real event.** A feed attempt, page, validation attempt, review action, and template write must be individually traceable.
- **Local-only identity mapping.** `student_pseudonyms` is the only table that links a token to a student; it never leaves the edge.
- **Fixed seven-field extraction.** The seven required fields are columns on `page_extractions`; per-field confidence lives in `field_confidences` so the extraction row stays narrow.
- **Explicit template mapping.** A confirmed score is written only through a `template_paper_columns` row and a `template_roster_rows` match. There is no free-form cell selection.
- **Timestamps in UTC ISO-8601 text.** SQLite has no native datetime type; the application writes UTC values consistently.
- **Enumerations are constrained in application code and, where practical, with `CHECK` constraints.**
- **The validation queue is database-backed.** `pages.status` identifies pending work and `validation_runs.attempt_no` records retries; no external broker is required (ADR-0010).
- **Foreign keys are always enabled.** SQLite is opened with `PRAGMA foreign_keys = ON`.
- **WAL mode** allows the kiosk to write while the portal reads.

### 4.2 ERD

```mermaid
erDiagram
    FACULTY ||--o{ CLASS_SECTIONS : teaches
    FACULTY ||--o{ CLASS_RECORD_TEMPLATES : uploads
    FACULTY ||--o{ SCAN_SESSIONS : runs
    FACULTY ||--o{ NLQ_QUERIES : asks
    FACULTY ||--o{ REVIEW_TASKS : reviews
    FACULTY ||--o{ AUDIT_EVENTS : generates

    PROGRAMS ||--o{ BLOCKS : contains
    BLOCKS ||--o{ CLASS_SECTIONS : groups
    COURSES ||--o{ CLASS_SECTIONS : offered_as
    CLASS_SECTIONS ||--o{ ENROLLMENTS : includes
    STUDENTS ||--o{ ENROLLMENTS : enrolled_in

    CLASS_SECTIONS ||--o{ CLASS_RECORD_TEMPLATES : uses
    CLASS_RECORD_TEMPLATES ||--o{ TEMPLATE_ROSTER_ROWS : has
    CLASS_RECORD_TEMPLATES ||--o{ TEMPLATE_PAPER_COLUMNS : defines
    PAPER_TYPES ||--o{ TEMPLATE_PAPER_COLUMNS : classifies
    STUDENTS ||--o{ TEMPLATE_ROSTER_ROWS : resolved_to

    CLASS_SECTIONS ||--o{ SCAN_SESSIONS : scanned_in
    CLASS_RECORD_TEMPLATES ||--o{ SCAN_SESSIONS : selected_for
    SCAN_SESSIONS ||--o{ FEED_EVENTS : records
    SCAN_SESSIONS ||--o{ PAGES : contains
    PAGES ||--|| PAGE_EXTRACTIONS : yields
    PAGES ||--o{ FIELD_CONFIDENCES : has
    PAGES ||--o{ VALIDATION_RUNS : validated_by
    PAGES ||--o{ REVIEW_TASKS : may_require

    PAGE_EXTRACTIONS }o--o| STUDENTS : matched_to
    PAGE_EXTRACTIONS }o--o| TEMPLATE_PAPER_COLUMNS : mapped_to

    PAGES ||--o| ASSESSMENT_RESULTS : produces
    STUDENTS ||--o{ ASSESSMENT_RESULTS : receives
    TEMPLATE_PAPER_COLUMNS ||--o{ ASSESSMENT_RESULTS : fills
    SCAN_SESSIONS ||--o{ ASSESSMENT_RESULTS : includes
    CLASS_RECORD_TEMPLATES ||--o{ ASSESSMENT_RESULTS : populated_into
    STUDENTS ||--o{ STUDENT_PSEUDONYMS : aliases
    SCAN_SESSIONS ||--o{ AUDIT_EVENTS : logs

    FACULTY {
        int faculty_id PK
        string username UK
        string full_name
        string email
        string role
        string password_hash
        string pin_hash
        string pin_lookup UK
        boolean is_active
        datetime created_at
    }

    PROGRAMS {
        int program_id PK
        string code UK
        string name
    }

    BLOCKS {
        int block_id PK
        int program_id FK
        int year_level
        string block_code
    }

    COURSES {
        int course_id PK
        string code UK
        string title
    }

    CLASS_SECTIONS {
        int section_id PK
        int course_id FK
        int block_id FK
        int faculty_id FK
    }

    STUDENTS {
        int student_id PK
        string student_number UK
        string full_name
    }

    ENROLLMENTS {
        int enrollment_id PK
        int student_id FK
        int section_id FK
    }

    PAPER_TYPES {
        int paper_type_id PK
        string code UK
        string label
    }

    CLASS_RECORD_TEMPLATES {
        int template_id PK
        int faculty_id FK
        int section_id FK
        string original_filename
        string storage_path
        string sha256
        string status
        datetime created_at
    }

    TEMPLATE_ROSTER_ROWS {
        int template_row_id PK
        int template_id FK
        int row_number
        string student_number
        string student_name
        int student_id FK
    }

    TEMPLATE_PAPER_COLUMNS {
        int template_column_id PK
        int template_id FK
        int paper_type_id FK
        string paper_label
        string sheet_name
        string column_letter
        int header_row
    }

    SCAN_SESSIONS {
        int session_id PK
        int faculty_id FK
        int template_id FK
        int section_id FK
        string status
        int expected_count
        int feed_attempts
        int feed_successes
        datetime started_at
        datetime completed_at
    }

    FEED_EVENTS {
        int feed_event_id PK
        int session_id FK
        int attempt_no
        string outcome
        string fault_code
        datetime occurred_at
    }

    PAGES {
        int page_id PK
        int session_id FK
        int sequence_index
        string image_path
        string ocr_raw_json
        float ocr_confidence
        string status
        datetime created_at
    }

    PAGE_EXTRACTIONS {
        int extraction_id PK
        int page_id FK
        string student_name_raw
        string student_number_raw
        string program_raw
        string year_block_raw
        date submission_date
        string score_raw
        float score_value
        string paper_classification_raw
        int matched_student_id FK
        int matched_template_column_id FK
        string validation_status
        string validation_reason
        datetime created_at
    }

    FIELD_CONFIDENCES {
        int confidence_id PK
        int page_id FK
        string field_name
        float confidence
    }

    VALIDATION_RUNS {
        int validation_id PK
        int page_id FK
        int attempt_no
        string agent_version
        string request_hash
        string outcome
        string reason
        string response_json
        datetime created_at
    }

    REVIEW_TASKS {
        int review_id PK
        int page_id FK
        string reason_code
        string status
        int assigned_to FK
        int resolved_by FK
        datetime resolved_at
        string notes
        datetime created_at
    }

    ASSESSMENT_RESULTS {
        int result_id PK
        int page_id FK
        int session_id FK
        int student_id FK
        int template_id FK
        int template_column_id FK
        float score
        string template_cell
        string status
        datetime written_at
    }

    STUDENT_PSEUDONYMS {
        int pseudonym_id PK
        int student_id FK
        string pseudonym_token UK
        datetime created_at
        datetime retired_at
    }

    NLQ_QUERIES {
        int query_id PK
        int faculty_id FK
        string question_text
        string generated_sql
        string status
        int latency_ms
        int row_count
        datetime created_at
    }

    AUDIT_EVENTS {
        int event_id PK
        int faculty_id FK
        int session_id FK
        string entity_type
        int entity_id
        string action
        string outcome
        string detail_json
        datetime created_at
    }
```

**Authentication support tables** such as password-reset tokens are omitted from the diagram because they are operational infrastructure, not thesis data. They remain in the same local database.

**Current implementation (FR-16, 2026-11-09).** Edge pseudonymization is implemented, not just proposed:

- `migrations/0001_student_pseudonyms.sql` creates `student_pseudonyms(student_id, pseudonym_token, created_at, retired_at)` with a unique token and a partial unique index that allows one active token per student.
- `backend/migrations.py` is a forward-only runner. It records applied filenames in `schema_migrations` and runs each file in one transaction, so a failed migration does not leave a partial schema.
- `backend/services/pseudonym.py` implements `get_or_create()`, `resolve()`, and `pseudonymized_payload()`. Tokens are random and opaque; the student number is never hashed into the token.
- `backend/services/pipeline.py` mints a token for every matched roster student. Unmatched pages get no token until review.
- The cloud caller itself is still target work (FR-17). The payload builder exists so the future caller has one allowlisted shape and cannot pass raw OCR fields through.

The portal has no endpoint that reads or returns `student_pseudonyms`. Re-identification is a local backend operation only.

**Current implementation (FR-17, 2026-11-09).** The cloud validation boundary exists:

- `backend/services/cloud_agent.py` sends one pseudonymized record and parses the reply into a strict Pydantic model (`verified_score`, `assessment_activity_type`, score/classification confidence, outcome, reason).
- `_assert_pseudonymous()` rejects raw identity keys and tokens that are not local `psn_` tokens before any HTTP call. The outbound body is built only from the payload returned by `pseudonym.pseudonymized_payload()`.
- `migrations/0002_cloud_validation.sql` adds `validation_runs` (one auditable outcome per page) and `staging_assessment_buffer` (quarantine).
- `pipeline.py` records a validation outcome for every locally confident, matched page when the cloud is enabled. A strict pass writes the verified score to `results`; low confidence (<0.80), a classification mismatch, schema failure, timeout, or configuration failure routes the page to the staging buffer and leaves the ledger untouched.
- Cloud validation is disabled unless `CLOUD_AGENT_URL` is configured. With no URL, the baseline local simulated flow remains. A live-provider run is still required before claiming FR-17 fully verified.

**Current implementation (FR-18/FR-19, 2026-11-09).** The human review gate is wired to the staging buffer:

- `migrations/0003_review_resolution.sql` adds `pages.review_status` (`pending`, `verified`, `rejected`) and staging `resolution`/`resolved_by`.
- `GET /api/portal/batches/{id}/pages` returns the validation/staging reason, per-field confidence, and local candidate matches for pending pages.
- `PATCH /api/portal/pages/{id}` confirms/corrects a page, writes the ledger row, and marks the staging row `accepted`.
- `POST /api/portal/pages/{id}/reject` marks the page rejected, deletes any ledger row, and records the reviewer and timestamp. A later PATCH is refused with 409.
- Rejected pages leave the active queue and are counted separately on the batch list. Audit details now store student ids, not names.


### 4.3 Why the schema is normalized

| Concern | Normalization choice |
|---|---|
| Program/year/block/course hierarchy | `programs → blocks → class_sections → courses`; a session references a section, not free-text program strings. |
| Student identity | `students` holds the canonical Student Number; `enrollments` is the many-to-many link to sections. |
| Template structure | Roster rows and paper columns are separate tables, so a template can be validated and mapped without embedding Excel coordinates in session rows. |
| Extraction | One `page_extractions` row per page (1:1) and one `field_confidences` row per field (1:N). Per-field confidence does not repeat the seven values. |
| Validation history | `validation_runs` keeps every attempt; a retry does not overwrite the earlier result. |
| Review | `review_tasks` is separate from `pages` so a page can be re-opened without changing its historical extraction. |
| Final results | `assessment_results` exists only for confirmed pages; unconfirmed pages have no result row. |
| Privacy | `student_pseudonyms` isolates the identity mapping from assessment data and can be access-restricted separately. |
| Audit | `audit_events` is append-only from the application’s perspective and references entities by type/id rather than duplicating them. |

**Intentional denormalization:** `scan_sessions.feed_attempts` and `feed_successes` are cached counters for the live kiosk display. They are derived from `feed_events` and updated in the same transaction that inserts the event; the event table remains the source of truth for O3a. `assessment_results.template_cell` is also retained as an audit snapshot of the exact cell written, even if the template mapping is later changed.

### 4.4 Indexes and query paths

SQLite creates an index for every `PRIMARY KEY` and `UNIQUE` constraint. The following additional indexes are proposed for the actual query paths.

| Index / constraint | Table | Why it exists |
|---|---|---|
| `UNIQUE(username)` | `faculty` | Sign-in lookup. |
| `UNIQUE(pin_lookup)` | `faculty` | Kiosk must find an account from a PIN without scanning every Argon2 hash. |
| `UNIQUE(program_id, year_level, block_code)` | `blocks` | Prevents duplicate blocks in the hierarchy. |
| `UNIQUE(course_id, block_id)` | `class_sections` | One section per course/block combination in the supported model. |
| `UNIQUE(student_id, section_id)` | `enrollments` | Prevents duplicate enrollment. |
| `INDEX(section_id, student_id)` | `enrollments` | Roster lookup for matching; covering order avoids a second lookup. |
| `UNIQUE(student_number)` | `students` | Student Number is the primary matching key (FR-14). |
| `UNIQUE(template_id, row_number)` | `template_roster_rows` | One roster row per Excel row. |
| `INDEX(template_id, student_number)` | `template_roster_rows` | Fast match from extracted Student Number to the template row. |
| `UNIQUE(template_id, paper_label)` | `template_paper_columns` | One target column per assessment label in a template. |
| `INDEX(faculty_id, started_at)` | `scan_sessions` | Faculty session history and “my scans” pages. |
| `UNIQUE(session_id, attempt_no)` | `feed_events` | Ordered feed attempt record; prevents duplicate attempt numbers. |
| `UNIQUE(session_id, sequence_index)` | `pages` | Feed order is unambiguous; duplicate page numbers are impossible. |
| `INDEX(session_id, status)` | `pages` | Session progress and “needs review” counts without scanning all pages. |
| `INDEX(status, created_at)` | `pages` | Validation worker claims pending pages oldest-first, independent of session. |
| `UNIQUE(page_id)` | `page_extractions` | Enforces one extraction per page. |
| `INDEX(matched_student_id)` | `page_extractions` | Student history and duplicate-scan checks. |
| `UNIQUE(page_id, field_name)` | `field_confidences` | Exactly one confidence per field per page. |
| `UNIQUE(page_id, attempt_no)` | `validation_runs` | Idempotent retry history; latest validation attempt is the highest attempt number. |
| `INDEX(status, assigned_to, created_at)` | `review_tasks` | Review queue query: open tasks for a faculty member, oldest first. |
| `CREATE INDEX ... WHERE status = 'open'` | `review_tasks` | Partial index keeps the hot review queue small; resolved tasks do not bloat it. |
| `UNIQUE(page_id) WHERE status = 'open'` | `review_tasks` | One open review task per page; retries do not create duplicate queue items. |
| `UNIQUE(page_id)` | `assessment_results` | A page can produce at most one confirmed result. |
| `INDEX(session_id, student_id, template_column_id)` | `assessment_results` | Detect conflicting or duplicate placement without scanning the table. |
| `INDEX(template_id)` | `assessment_results` | Rebuild/verify a populated template. |
| `UNIQUE(pseudonym_token)` | `student_pseudonyms` | Token lookup at the cloud boundary and during local re-identification. |
| `UNIQUE(student_id) WHERE retired_at IS NULL` | `student_pseudonyms` | One active token per student while preserving retired tokens for audit. |
| `INDEX(faculty_id, created_at)` | `nlq_queries` | Faculty query history and latency analysis. |
| `INDEX(created_at)` | `audit_events` | Time-range audit review and retention jobs. |
| `INDEX(faculty_id, created_at)` | `audit_events` | “My activity” and per-faculty investigation. |
| `INDEX(session_id, created_at)` | `audit_events` | Reconstruct one scan session. |

**Indexing tradeoffs:**

- `pages`, `feed_events`, and `audit_events` are insert-heavy. Only the indexes needed by queue, history, and audit screens are added; every extra index costs write time on the kiosk.
- `review_tasks` uses a **partial index** for open tasks because resolved tasks are rarely queried by the queue.
- `student_pseudonyms` uses a **unique partial index** on active tokens: one active token per student, while retired tokens remain for audit. This is implemented in migration `0001`.
- `assessment_results` deliberately does **not** add a unique constraint on `(session_id, student_id, template_column_id)` until OQ-12 resolves the duplicate-scan policy. The non-unique index supports conflict detection without silently choosing a policy.
- `PAGE_EXTRACTIONS` stores both raw and normalized values so evaluation can distinguish OCR error from normalization error (O2a–O2d).

---

## 5. Critical flows

The three flows below are the minimum set that must work end-to-end for the thesis to be defensible:

1. **Paper ingestion → class-record population** — proves O1, O3a, and O3b.
2. **Faculty review of an uncertain extraction** — proves the human-in-the-loop control for O3b and the low-confidence requirement.
3. **Schema-bounded NLQ** — proves O2e/O2f and the read-only privacy/security boundary.

### 5.1 Use case overview

The single use case diagram below shows the actors and all three critical flows. Each flow section then provides its data flow diagram and sequence diagram.

```mermaid
flowchart LR
    Faculty([Faculty])
    Admin([Administrator])
    KioskService([Kiosk service])
    Cloud([Cloud AI])

    subgraph System["SmartDoc Kiosk"]
        UC1((UC-01<br/>Configure scan session))
        UC2((UC-02<br/>Ingest paper stack))
        UC3((UC-03<br/>Populate class record))
        UC4((UC-04<br/>Review uncertain page))
        UC5((UC-05<br/>Ask NLQ question))
        UC6((UC-06<br/>Manage faculty accounts))
    end

    Faculty --> UC1
    Faculty --> UC4
    Faculty --> UC5
    Faculty --> UC2
    KioskService --> UC2
    Cloud --> UC2
    Cloud --> UC5
    UC2 --> UC3
    UC4 --> UC3
    Admin --> UC6

    note1["Flow 1 = UC-02 + UC-03<br/>Flow 2 = UC-04<br/>Flow 3 = UC-05"]
```

### 5.2 Flow 1 — Paper ingestion to class-record population

**Trigger:** Faculty selects a session and starts a scan.  
**Outcome:** Every supported sheet is stored, extracted, validated, and either auto-confirmed or queued for review; confirmed scores are written to the mapped template cells.  
**Requirements:** FR-05–FR-19, FR-22, FR-23, FR-27; O1, O2a, O3a, O3b.

#### 5.2.1 Data flow diagram

```mermaid
flowchart LR
    Faculty[Faculty] -->|configure session| Kiosk[Kiosk UI]
    Kiosk -->|start / pause| API((Local API))
    API -->|control| Feeder[Feeder controller]
    Feeder -->|sheet + fault events| API
    API -->|page image| OCR((Edge OCR))
    OCR -->|7 fields + confidence| API
    API -->|image| Images[(Local image store)]
    API -->|page + extraction| DB[(SQLite)]
    API -->|name + number| Pseudo((Pseudonymizer))
    Pseudo -->|token| API
    API -->|enqueue validation_pending| DB
    Worker((Validation worker)) -->|claim pending page| DB
    Worker -->|token + non-PII fields| Cloud[Cloud validation agent]
    Cloud -->|pass / review / reject| Worker
    Worker -->|validation run| DB
    Worker -->|open task| Review[(Review queue)]
    Review -->|confirm / correct / reject| API
    Worker -->|auto-confirmed score + cell| Template((Template engine))
    API -->|review-confirmed score + cell| Template
    Template -->|write only mapped cells| XLSX[(Class record .xlsx)]
    Template -->|result + cell| DB
```

#### 5.2.2 Sequence diagram

```mermaid
sequenceDiagram
    actor Faculty
    participant Kiosk as Kiosk UI
    participant API as Local API
    participant Feeder as Feeder controller
    participant OCR as Edge OCR
    participant Pseudo as Pseudonymizer
    participant DB as SQLite
    participant Cloud as Cloud validator
    participant Worker as Validation worker
    participant Tpl as Template engine

    Faculty->>Kiosk: Select program, year, block, course, template
    Kiosk->>API: POST /scan-sessions
    API->>DB: Insert session (status=configured)
    API-->>Kiosk: Session ID

    Faculty->>Kiosk: Start scan
    Kiosk->>API: POST /scan-sessions/{id}/start
    API->>Feeder: start()
    Feeder-->>API: ready

    loop Each supported sheet
        Feeder-->>API: sheet_fed(sequence_index)
        API->>DB: Insert page(status=ocr_pending)
        API->>OCR: process_page(image_path)
        OCR-->>API: seven fields + per-field confidence
        API->>DB: Store extraction + field_confidences
        API->>Pseudo: tokenize(student_name, student_number)
        Pseudo-->>API: pseudonym_token
        API->>DB: Store local token mapping
        API->>DB: Enqueue page(status=validation_pending)
    end

    Note over API,Worker: Feed loop does not wait for cloud validation.

    loop For each pending page
        Worker->>DB: Claim pending page
        Worker->>Pseudo: Resolve token for payload
        Pseudo-->>Worker: pseudonym_token
        Worker->>Cloud: validate(pseudonym_token, non-PII fields)
        Cloud-->>Worker: pass / review / reject + reason
        Worker->>DB: Insert validation_run
        alt pass and unique student match
            Worker->>Tpl: write_score(template_id, student_row, paper_column, score)
            Tpl->>Tpl: Load .xlsx, verify formula map
            Tpl-->>Worker: cell + checksum
            Worker->>DB: Insert assessment_result(status=written)
        else uncertain, unmatched, or rejected
            Worker->>DB: Insert review_task(status=open)
            Note over Worker,DB: No result row is written before confirmation.
        end
    end

    API->>DB: Mark scan complete (validation may still be pending)
    API-->>Kiosk: Scan complete + pending/review count
```

**Failure handling:** If the feeder reports a jam/multi-feed/tray-empty, the session pauses and the current page is not marked accepted. If the cloud call times out, the page remains `needs_review`/`validation_pending`; it is never auto-confirmed. The local OCR, storage, and review queue continue to function.

### 5.3 Flow 2 — Faculty review of an uncertain extraction

**Trigger:** A page is low-confidence, unmatched, schema-invalid, or cloud-uncertain.  
**Outcome:** Faculty confirms, corrects, or rejects the page; only confirmed pages reach the class record.  
**Requirements:** FR-18, FR-19, FR-22, FR-23; O3b.

#### 5.3.1 Data flow diagram

```mermaid
flowchart LR
    Faculty[Faculty] -->|open queue| Portal[Portal review UI]
    Portal -->|GET open tasks| API((Local API))
    API -->|own tasks + extraction + confidence| DB[(SQLite)]
    DB -->|review item| API
    API -->|display values, reason, candidates| Portal
    Faculty -->|correct / confirm / reject| Portal
    Portal -->|resolve task| API
    API -->|validate ownership + state| DB
    alt confirmed or corrected
        API -->|confirmed score + target cell| Template((Template engine))
        Template -->|atomic write| XLSX[(Class record .xlsx)]
        API -->|assessment_result| DB
    else rejected
        API -->|status=rejected| DB
    end
    API -->|review action| Audit[(audit_events)]
```

#### 5.3.2 Sequence diagram

```mermaid
sequenceDiagram
    actor Faculty
    participant Portal as Portal UI
    participant API as Local API
    participant DB as SQLite
    participant Tpl as Template engine

    Faculty->>Portal: Open review queue
    Portal->>API: GET /review-tasks?status=open
    API->>DB: SELECT tasks WHERE assigned_to = faculty
    DB-->>API: tasks + page/extraction/confidence
    API-->>Portal: Review items with reason and candidate students

    Faculty->>Portal: Correct fields and confirm, or reject
    Portal->>API: POST /review-tasks/{id}/resolve
    API->>DB: Verify task ownership and open status
    alt confirm or correct
        API->>DB: Save corrected extraction + reviewer + timestamp
        API->>Tpl: write_score(template_id, mapped row/column, score)
        Tpl->>Tpl: Load template, preserve formulas, write one cell
        Tpl-->>API: result + cell reference
        API->>DB: Insert assessment_result(status=written)
    else reject
        API->>DB: Update task status=rejected
        Note over API,DB: No assessment_result is created.
    end
    API->>DB: Insert audit_event
    API-->>Portal: Updated task state
```

**Invariant:** A page cannot move from `needs_review` to `accepted` without a `review_task` resolution by the owning faculty member. This is enforced in the API and verified by a negative test.

### 5.4 Flow 3 — Schema-bounded natural-language query

**Trigger:** Faculty asks a question about their own class records.  
**Outcome:** The system returns a bounded, read-only answer or a clarification; it never writes data or exposes another faculty member’s records.  
**Requirements:** FR-24–FR-26, NFR-SEC-03; O2e, O2f.

#### 5.4.1 Data flow diagram

```mermaid
flowchart LR
    Faculty[Faculty] -->|question| Portal[Portal UI]
    Portal -->|POST question| API((Local API))
    API -->|authorize + scope| NLQ((NLQ service))
    NLQ -->|question + local vocabulary| Pseudo((Identifier redactor))
    Pseudo -->|pseudonymized question| LLM[Cloud NLQ LLM]
    LLM -->|candidate SELECT| Guard((SQL guard))
    Guard -->|validated SQL| DB[(SQLite<br/>scoped read-only views)]
    DB -->|rows| Guard
    Guard -->|result set| NLQ
    NLQ -->|resolve display labels locally| Pseudo
    Pseudo -->|display values| NLQ
    NLQ -->|answer + generated SQL + checks| API
    API -->|answer| Portal
    NLQ -->|question, SQL, latency, status| Audit[(nlq_queries / audit_events)]
```

#### 5.4.2 Sequence diagram

```mermaid
sequenceDiagram
    actor Faculty
    participant Portal as Portal UI
    participant API as Local API
    participant NLQ as NLQ service
    participant Pseudo as Identifier redactor
    participant LLM as Cloud LLM
    participant Guard as SQL guard
    participant DB as SQLite

    Faculty->>Portal: Ask "Who scored below 60 in Quiz 1?"
    Portal->>API: POST /assistant/query
    API->>API: Verify session and faculty scope
    API->>NLQ: answer(question, faculty_id)
    NLQ->>DB: Load allowed schema and local vocabulary
    NLQ->>Pseudo: Redact any student names/numbers in the question
    Pseudo-->>NLQ: Pseudonymized question + local token map
    NLQ->>LLM: schema + pseudonymized question
    LLM-->>NLQ: candidate SELECT
    NLQ->>Guard: parse + allowlist + rewrite
    alt invalid, unsafe, or unsupported
        Guard-->>NLQ: rejection reason
        NLQ->>DB: Log rejected query
        NLQ-->>API: clarification / not supported
    else valid
        Guard->>DB: Execute one SELECT on scoped temp views
        Note over Guard,DB: query_only, authorizer, timeout, row limit
        DB-->>Guard: rows
        Guard-->>NLQ: columns + rows
        NLQ->>Pseudo: Resolve pseudonymous labels for display
        Pseudo-->>NLQ: local display values
        NLQ->>DB: Log SQL, status, latency, row count
        NLQ-->>API: answer + generated SQL + checks
        API-->>Portal: answer
    end
```

**Invariant:** The cloud model never receives database rows and never executes SQL. It receives a schema description and a pseudonymized question, and returns a candidate statement that the local guard must accept.

---

## 6. Roles and permissions

### 6.1 Role definitions

| Role | Type | Purpose |
|---|---|---|
| **Faculty (instructor)** | Human | Owns sections, templates, scan sessions, review items, class records, and NLQ queries. |
| **Administrator** | Human | Operational account administration. This is an existing deployment role, not a thesis actor. Least privilege is proposed: no access to student scores or class-record content by default. |
| **Kiosk service** | System | Acts for the signed-in faculty member on the kiosk; controls the feeder and writes session/page data. It is not a browser role. |
| **Cloud AI** | External service | Receives only pseudonymized/non-identifying data; returns validation results or candidate SQL. It has no database or filesystem access. |

**Scope rule:** “Own” means rows whose `faculty_id` matches the authenticated user, directly or through `class_sections`/`scan_sessions`. The server enforces this on every query; the UI is not trusted.

### 6.2 Permission matrix

| Permission | Faculty | Administrator | Kiosk service | Cloud AI |
|---|---|---|---|---|
| Sign in / authenticate | Yes | Yes | Device-scoped kiosk session | API credential |
| Manage faculty accounts | No | Yes | No | No |
| Configure a scan session | Own sections | No | On behalf of the signed-in faculty | No |
| Upload / validate a class-record template | Own section | No | No | No |
| Start, pause, resume the feeder | Own session | No | Yes | No |
| Read raw student names/numbers | Own sections | No (metadata only) | Local session only | No |
| Read extracted fields and confidence | Own records | No | Current session | Pseudonymized fields only |
| Review / correct / confirm / reject a page | Own queue | No | No | No |
| Write a score to the class record | Own confirmed pages | No | Via the template engine only | No |
| Read own records / populated class records | Own records | No | Current session | No |
| Run a natural-language query | Own records | No | No | Generate candidate SQL only |
| View audit events | Own actions | Operational metadata | Session events | No |
| Change retention or system settings | No | Yes, if retained | No | No |
| Access SQLite or template files directly | No | No | Local process only | No |

### 6.3 Enforcement points

- **Authentication:** signed HttpOnly cookies; separate portal and kiosk scopes (FR-01).
- **Authorization:** dependency that loads the authenticated user and a second check that joins the requested entity to `faculty_id` (FR-02).
- **Kiosk scope:** kiosk session is tied to one faculty member and one active session; it cannot call portal-only endpoints.
- **Template writes:** only the local API/template engine writes files; the browser never supplies an arbitrary cell.
- **Cloud:** no database credentials; all cloud calls are outbound from the local edge (API or validation worker); responses are validated before use.
- **Audit:** every state change records actor, action, entity, outcome, and timestamp (FR-04).

---

## 7. Deployment architecture

### 7.1 Deployment diagram

```mermaid
flowchart TB
    subgraph BUP["BUP local network"]
        subgraph Kiosk["Kiosk mini PC — Ubuntu/Debian"]
            Screen["Chromium kiosk<br/>touchscreen UI"]
            Caddy["Caddy<br/>HTTPS :443"]
            App["systemd: uvicorn<br/>127.0.0.1:8000"]
            OCR["OCR worker<br/>process/thread pool"]
            Worker["Validation worker<br/>DB-backed queue"]
            DB[("SQLite WAL<br/>data/smartdoc.db")]
            Files[("data/images<br/>data/templates")]
            Serial["Serial controller<br/>/dev/ttyUSB0"]
        end
        Feeder["Straight-through feeder<br/>sensors + motors"]
        Faculty["Faculty browsers<br/>BUP LAN or VPN"]
        Admin["Administrator browser"]
    end

    subgraph Cloud["Cloud provider"]
        AI["Validation + NLQ APIs<br/>HTTPS 443"]
    end

    Backup["Encrypted backup target<br/>NAS or offline disk"]

    Faculty -->|HTTPS| Caddy
    Admin -->|HTTPS| Caddy
    Screen -->|localhost HTTP| App
    Caddy -->|reverse proxy| App
    App --> DB
    App --> Files
    App --> OCR
    App --> Worker
    Worker --> DB
    App -->|TLS, pseudonymized NLQ question| AI
    Worker -->|TLS, pseudonymized validation payload| AI
    App -->|serial| Serial
    Serial --> Feeder
    DB -.->|scheduled backup| Backup
    Files -.->|scheduled backup| Backup
```

### 7.2 Deployment decisions

| Concern | Decision |
|---|---|
| Host | One Ubuntu/Debian mini PC at the BUP Engineering and Technology Department. |
| Process model | `systemd` runs Uvicorn on `127.0.0.1:8000`; Caddy is the only public listener on `:443`. |
| Kiosk display | Chromium in kiosk mode opens `http://localhost:8000/kiosk/` at login; screen sleep/blanking disabled. |
| OCR execution | A bounded worker pool outside the request thread, so a slow page does not block health checks or review reads. |
| Feeder | Serial controller with explicit fault codes (`PAPER_JAM_ERROR`, `MULTI_FEED_DETECTED`, `TRAY_EMPTY`); simulated mode for development. |
| Database | SQLite WAL on local disk; foreign keys on; all writes go through the application data layer with short transactions, and no external process writes the database. |
| Files | `data/images/` and `data/templates/` with path-traversal guards; no direct static serving of raw scan images without authorization. |
| Cloud egress | Outbound HTTPS only; API key in environment/secret store; no inbound cloud connection to the kiosk. |
| Backups | Nightly encrypted copy of the database and template/image directories; restore tested before evaluation. |
| Updates | Maintenance window; stop service, deploy code, run migrations, restart, smoke test. |
| Monitoring | `/healthz`, structured application logs, audit events, disk-space checks, and cloud-call latency counters. |
| Scaling | Single kiosk only. Multiple kiosks would require PostgreSQL, shared object storage, and a job queue; that is out of scope. |

### 7.3 Failure behavior

| Failure | Expected behavior | Requirement |
|---|---|---|
| Feeder jam / multi-feed / empty tray | Pause session, preserve accepted pages, show actionable fault, resume only after sensors clear. | FR-10, NFR-PERF-05 |
| OCR model failure | Page stays `needs_review`; no result row; faculty can retry or reject. | FR-13, FR-19 |
| Cloud validation timeout/outage | Page remains pending/needs review; local ingestion and storage continue; no auto-confirm. | NFR-AVAIL-04 |
| NLQ model outage | Return a clear unavailable message or use the local template fallback; no fabricated answer. | FR-25, O2e |
| Process restart | Accepted records survive; incomplete session is resumable or explicitly marked incomplete. | NFR-AVAIL-02, NFR-AVAIL-03 |
| Template write failure | Atomic temp-file write; original template remains unchanged; no partial score. | NFR-AVAIL-05 |
| Disk full | Stop accepting new pages before corrupting records; surface an operator error. | NFR-AVAIL-01/02 |

### 7.4 Security controls in deployment

- TLS for portal and cloud egress; `COOKIE_SECURE=true` and `SameSite` cookies.
- CSRF header required on state-changing API calls; strict Content-Security-Policy.
- Argon2 password/PIN hashes; login throttling; separate kiosk and portal sessions.
- Server binds to localhost; Caddy is the only exposed listener; host firewall denies inbound database/filesystem access.
- Least-privilege service user; `ProtectSystem`, `PrivateTmp`, and a single writable `data/` directory.
- Raw images and templates never served as public static files.
- Read-only SQLite connection for NLQ (`PRAGMA query_only`) plus authorizer, timeout, row limit, and scoped views.
- Pseudonymization at the cloud boundary; no raw identifiers in outbound logs or payloads.

---

## 8. Cross-cutting concerns

### 8.1 Privacy and RA 10173

- Raw identifiers remain in `students`, `enrollments`, and `student_pseudonyms` on the edge.
- Cloud validation receives a token plus assessment fields; the name is replaced before the call.
- NLQ question text is scanned for student identifiers and tokenized before the cloud call. The local `student_pseudonyms` table resolves the token for the final SQL and the displayed answer.
- Audit and NLQ logs are local; if exported for evaluation, identifiers are removed or pseudonymized.
- Retention period, encryption at rest, and deletion policy remain open questions from `REQUIREMENTS.md` (OQ-17, OQ-20). The architecture provides a single local data directory and a retention job hook, but does not invent a period.

### 8.2 Performance and evaluation

- Ingestion throughput is measured from session start to last page stored; OCR and cloud validation latency are recorded separately.
- Feed success rate is computed from `feed_events`; a fault event is not a successful feed.
- Extraction metrics use `page_extractions` plus a ground-truth table/export; raw and normalized values are both retained.
- NLQ latency is recorded end-to-end in `nlq_queries`, including the cloud call and SQL execution.
- Cloud validation is not allowed to block feeding indefinitely; a timeout leaves the page reviewable rather than failing the whole session.
- Class-record population is measured on confirmed results only; formula comparison is a before/after file diff.

### 8.3 Testability

| Test layer | What it proves |
|---|---|
| Unit tests | SQL allowlist, pseudonymization, cell mapping, validation rules, authorization helpers. |
| API integration tests | Session lifecycle, review resolution, template write, NLQ rejection/acceptance, cross-faculty access. |
| UI smoke tests | Kiosk setup/scan/fault/completion and portal review/NLQ paths. |
| Hardware simulation | Feed faults and resume behavior without a physical feeder. |
| Benchmark harness | O2a–O2f metrics on a held-out document/question set. |
| Template fixture tests | Formula preservation, correct cell placement, unsupported template rejection. |

### 8.4 Operational observability

- `/healthz` for process liveness.
- Structured logs with request IDs; no raw student identifiers in cloud-bound logs.
- Audit events for all state changes.
- Session counters and feed events for throughput.
- Cloud-call counters for latency, timeout, and error rate.
- Disk-space and backup-success checks.

---

## 9. Architecture decision records

Each major decision is recorded as a short ADR in `docs/decisions/`.

| ADR | Decision | Why it matters |
|---|---|---|
| [ADR-0001](decisions/0001-hybrid-edge-cloud.md) | Hybrid edge/cloud processing split | Keeps OCR and identity local; uses cloud only for validation and SQL generation. |
| [ADR-0002](decisions/0002-fastapi-sqlite-vanilla-stack.md) | Keep FastAPI + SQLite + vanilla JS | Lowest-risk delivery for a single-kiosk, six-month study. |
| [ADR-0003](decisions/0003-normalized-sqlite-schema.md) | Normalized local SQLite schema | Supports traceability, evaluation metrics, and clean authorization. |
| [ADR-0004](decisions/0004-edge-pseudonymization.md) | Edge-side tokenization with local mapping | Meets RA 10173/FR-16 without sending raw identifiers to the cloud. |
| [ADR-0005](decisions/0005-human-review-gate.md) | Human review gate for uncertain pages | Prevents low-confidence scores from reaching the class record. |
| [ADR-0006](decisions/0006-schema-bounded-nlq.md) | LLM + SQL guard + scoped read-only views | Preserves natural-language flexibility without allowing writes or cross-faculty access. |
| [ADR-0007](decisions/0007-excel-template-population.md) | `openpyxl` cell-mapped population | Preserves formulas and formatting while writing only confirmed scores. |
| [ADR-0008](decisions/0008-single-node-deployment.md) | Single-node systemd + Caddy deployment | Appropriate for one BUP kiosk; simple to operate and back up. |
| [ADR-0009](decisions/0009-role-model-least-privilege.md) | Faculty/admin/kiosk-service least privilege | Enforces record-level isolation and limits the administrator role. |
| [ADR-0010](decisions/0010-db-backed-validation-queue.md) | DB-backed validation work queue | Decouples feed throughput from cloud latency and survives restarts. |
| [ADR-0011](decisions/0011-cloud-ai-provider-abstraction.md) | Provider-agnostic cloud AI adapter | Avoids vendor lock-in and records model/version for reproducible evaluation. |

---

## 10. Open issues carried from the requirements

These are unresolved and must not be silently decided in code:

- Numeric thresholds for all O2/O3 metrics (OQ-01).
- Exact extraction metric definition and ground-truth labeling (OQ-02, OQ-25).
- Cloud/edge data boundary and pseudonymization technique (OQ-06, OQ-07, OQ-17).
- Whether NLQ question text may contain student identifiers, and how they are redacted (OQ-07, OQ-19).
- Exact template structure and cell map (OQ-13).
- Duplicate-scan policy (OQ-12).
- Retention, encryption at rest, and backup objectives (OQ-17, OQ-20).
- Availability/offline target and cloud-outage behavior (OQ-20).
- ISO/IEC 25010 instrument and acceptance level (OQ-15).

See `REQUIREMENTS.md` §8 for the full register.



