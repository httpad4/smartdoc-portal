# AGENTS.md — SmartDoc

Operating contract for AI coding agents working on SmartDoc.

Project root: this directory (`C:\smartdoc\smartdoc`). When opened from the
workspace root (`C:\smartdoc`), run commands from `smartdoc/`.

Read this file before changing code. If an instruction here conflicts with the
user's current request, stop and ask rather than guessing.

---

## 1. What this project is

SmartDoc is a thesis project: a hybrid cloud-edge kiosk and faculty web portal
for scanning single-page graded assessments, reviewing uncertain OCR results,
and populating an Excel class record.

Current implementation:

- One FastAPI server serves two browser UIs: a touchscreen kiosk and a faculty
  portal.
- SQLite is the local system of record.
- The scanner/feeder and OCR pipeline are **simulated**.
- Edge pseudonymization (FR-16), the cloud validation client (FR-17), and the
  faculty review/reject gate (FR-18/FR-19) are implemented. Cloud calls are off
  unless `CLOUD_AGENT_URL` is configured.
- Template upload/population, a live-provider validation run, the remaining
  review-queue gaps (seven-field confidence display, Student Number candidate
  matching, rejected-history browsing, OQ-12 duplicate policy), and the
  normalized target schema are **not yet implemented**.
- `docs/ARCHITECTURE.md` describes the **target** architecture, not the current
  feature set. Do not claim a target component exists just because it is
  documented.

`docs/REQUIREMENTS.md` is the source of truth for scope and requirement IDs.

---

## 2. Stack

| Layer        | Technology                                      | Notes                                              |
| ------------ | ----------------------------------------------- | -------------------------------------------------- |
| Runtime      | Python 3.12 target, Uvicorn                     | Use modern type hints already used in the codebase |
| Web/API      | FastAPI, Pydantic v2                            | Typed request models; dependency injection         |
| Database     | SQLite via raw `sqlite3`                        | WAL mode, foreign keys ON, no ORM                  |
| Auth         | Argon2, PyJWT, HttpOnly cookies                 | Separate portal and kiosk sessions                 |
| Query guard  | `sqlglot`                                       | Read-only, schema-bounded assistant queries        |
| Excel        | `openpyxl`                                      | Preserve formulas/styles where required            |
| HTTP client  | `httpx`                                         | Used for external services                         |
| Config       | `python-dotenv` + `backend/config.py`           | Environment-driven settings                        |
| Frontend     | HTML, CSS, vanilla JavaScript ES modules        | **No build step, no framework**                    |
| Python tests | `pytest`, FastAPI `TestClient`                  | `tests/`                                           |
| UI tests     | `jsdom` + `esbuild` via Node                    | `tests/ui/`                                        |
| Deployment   | Ubuntu/Debian, `systemd`, Caddy, Chromium kiosk | Single-node, local filesystem                      |

Target additions are recorded in `docs/ARCHITECTURE.md` and `docs/decisions/`.
Do not introduce them as dependencies or code without an approved requirement
and a recorded decision.

---

## 3. Repository map

```text
smartdoc/
├── backend/
│   ├── main.py              app, middleware, static mounts, retention loop
│   ├── config.py            all settings from environment variables
│   ├── db.py                SQLite connection helpers and legacy schema bootstrap
│   ├── migrations.py        forward-only migration runner (`schema_migrations`)
│   ├── schemas.py           shared request models and public serializers
│   ├── sessions.py          signed portal/kiosk cookie helpers
│   ├── security.py          Argon2, tokens, PIN lookup, login throttling
│   ├── deps.py              current-user, ownership, audit dependencies
│   ├── routers/             feature routers; portal is a re-export package
│   └── services/            storage, retention, OCR, hardware, NLQ, email,
│                            pseudonymization, cloud validation
├── migrations/              numbered forward-only `.sql` changes
├── frontend/
│   ├── shared/              code and styles used by both UIs
│   └── portal/              one HTML page per faculty screen
├── tests/
│   ├── test_*.py            pytest API and unit tests
│   └── ui/                  jsdom click-through smoke test
├── docs/
│   ├── REQUIREMENTS.md      FR/NFR IDs, acceptance criteria, open questions
│   ├── ARCHITECTURE.md      target architecture, ERD, flows, deployment
│   ├── THREAT_MODEL.md      assets, STRIDE threats, data inventory, gaps
│   └── decisions/           ADR index and ADR-0001 … ADR-0011
├── deploy/                  systemd and Caddy
├── data/                    runtime database, images, secret key (gitignored)
└── requirements*.txt
```

`smartdoc-kiosk/` is a sibling folder holding the kiosk-only UI, routers and
launcher. `backend.main` adds it to `sys.path`, imports its routers from
`smartdoc_kiosk.backend.routers`, and mounts `frontend/kiosk` from there. Keep
the folder beside `smartdoc/` so both imports and static files resolve.

Keep the existing router split. `backend.routers.portal` must remain a package
facade that re-exports the public router so existing imports and API paths keep
working.

---

## 4. Commands

Run from `C:\smartdoc\smartdoc` on Windows (PowerShell):

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m backend.seed
python -m uvicorn backend.main:app --reload
```

Open:

- Portal: <http://localhost:8000/portal/login.html>
- Kiosk: <http://localhost:8000/kiosk/?dev=1>

Run the API/unit tests:

```powershell
pip install -r requirements-dev.txt
python -m pytest tests -q
```

Run the UI smoke test (requires a live server on port 8765 with throwaway data):

```powershell
$env:SMARTDOC_DATA_DIR="$env:TEMP\sd-ui"
$env:SIM_SHEET_SECONDS="0.25"
python -m uvicorn backend.main:app --port 8765
# in another terminal:
cd tests/ui
npm install
npm test
```

There is currently no configured linter, formatter, or type checker. Do not add
one without approval under the dependency rule.

---

## 5. Non-negotiable rules

### 5.1 Every change is traceable to a requirement

Every commit message **must** contain at least one requirement ID in the form
`FR-xx`, taken from `docs/REQUIREMENTS.md`.

```text
feat(review): require an explicit student match [FR-xx]

Requirement: FR-xx
Tests: tests/test_review.py::test_unmatched_page_stays_in_queue
```

- If a change spans several requirements, list each ID.
- If no existing FR applies, do not invent one and do not use `N/A`. Stop, add
  the missing requirement or open question to `docs/REQUIREMENTS.md`, or ask the
  project owner.
- Documentation-only changes still need a traceable FR reference in the commit.
- The workspace is not currently a git repository. Do not initialize git or
  create commits unless the user asks; once git exists, every commit follows
  this rule.

### 5.2 No unapproved dependencies

Do **not** add, remove, or upgrade a Python package, npm package, system
package, service, or external API without explicit approval from the project
owner (the user).

Before adding anything, ask with:

1. Package/service and version.
2. Why it is needed.
3. A one-line justification.
4. Alternatives considered and why they were rejected.
5. Operational, security, and licensing cost.

After approval, update `requirements.txt` / `requirements-dev.txt` or
`package.json` and its lockfile, and include the one-line justification in the
commit message:

```text
Dependency: <name> because <one-line justification>.
```

"Explicit approval" means a message in the current task. Do not infer approval
from an existing requirement, an ADR, or a package already present in the
repository.

### 5.3 Every feature has tests, including a failure path

Every feature change must include:

- Unit tests for the new behavior.
- At least one failure-path test: invalid input, unauthenticated access,
  cross-faculty access, missing record, malformed template, external-service
  failure, OCR/confidence failure, or equivalent.

Additional expectations:

- Bug fixes include a regression test that fails before the fix.
- Backend behavior is tested with `pytest` and `TestClient`; do not test only
  through the UI.
- UI behavior changes also need a `tests/ui/smoke.mjs` path when the flow is
  user-visible.
- Authentication, authorization, ownership, and data-isolation changes need
  negative tests, not just happy-path tests.
- Do not delete, skip, or weaken an existing test to make a change pass.
- Test fixtures may create throwaway schemas in temporary databases. That is
  not a substitute for a production migration.

### 5.4 Behavior and schema changes update docs

When behavior, API shape, data model, security boundary, or deployment changes,
update `docs/` in the same change:

- `docs/REQUIREMENTS.md` — requirements, acceptance criteria, traceability,
  open questions.
- `docs/ARCHITECTURE.md` — components, ERD, indexes, critical flows, roles,
  deployment.
- `docs/THREAT_MODEL.md` — assets, actors, entry points, threats, data
  inventory, current gaps.
- `docs/decisions/` — a short ADR for each significant architecture decision;
  update the ADR index.
- `README.md` — setup, run, deploy, or user-facing behavior.

Keep `TBD` and linked open questions where the thesis gives no numeric or
policy answer. Do not silently invent a threshold, retention period, or
encryption decision.

### 5.5 All database changes use migrations

**Never** change a deployed schema by editing `data/smartdoc.db`, running ad-hoc
SQL, or extending `backend/db.py:SCHEMA` for existing tables.

- Add a numbered, forward-only migration under `migrations/` (create the
  directory and runner with the first schema change if they do not exist yet).
- Never edit an already-applied migration; add a new one.
- Include data backfills and index changes in migrations, not manual steps.
- Test the migration against both an empty database and a copy of the previous
  schema.
- Update `docs/ARCHITECTURE.md` (ERD/indexes) and any affected ADR.
- Back up `data/` before testing a migration against real data; never point
  development tests at the production database.

The current `SCHEMA` string in `backend/db.py` is legacy bootstrap behavior. It
does not authorize manual schema edits.

### 5.6 Explain non-obvious logic in comments

Comment the **why**, not the obvious **what**. In particular, explain:

- Security decisions and trust-boundary assumptions.
- Transaction boundaries, concurrency, background-task, and retry behavior.
- SQLite/WAL quirks, timezone handling, and data-normalization choices.
- Workarounds and fallback paths.
- Invariants that a future maintainer could accidentally break.

Use module and function docstrings for non-trivial code. Delete commented-out
code rather than leaving it in place.

### 5.7 Additional project guardrails

- **Scope:** Do not implement a feature that does not map to a thesis objective
  and an FR. Flag ambiguity instead of guessing.
- **Privacy:** Do not send raw student names, student numbers, images, or other
  direct identifiers to a cloud service. Pseudonymize at the edge first.
- **Authorization:** Enforce record-level ownership on the server, not only by
  hiding UI. Return 404 for another faculty member's records so existence is not
  disclosed.
- **API compatibility:** Do not change existing API paths or intended behavior
  without an explicit requirement and a migration/compatibility plan.
- **Secrets and PII:** Never log passwords, PINs, reset tokens, session tokens,
  student names, student numbers, scores, or raw OCR text. Never commit `.env`,
  `data/`, or key material.
- **CSRF/CSP:** Keep the `X-SmartDoc` header on every state-changing API call.
  Do not add inline scripts or `onclick=` attributes; the CSP forbids them.
- **Backups:** The workspace has no git history. The pre-refactor backup is the
  only rollback copy. Do not delete or overwrite it.

---

## 6. Engineering conventions

### Python and backend

- 4-space indentation, type hints on public functions, and the existing
  double-quote style. Match the surrounding file rather than reformatting it.
- Use `backend/schemas.py` for shared request models. Do not duplicate
  validation rules in routers.
- Put reusable authentication/ownership/audit logic in `backend/deps.py` and
  cookie/session logic in `backend/sessions.py`.
- Keep routers small and feature-focused. Shared behavior belongs in services
  or dependencies.
- Use parameterized SQL. F-strings may interpolate only internal, whitelisted
  SQL fragments, never user input.
- Use the `DB` dependency for request-scoped transactions and `connect()` for
  background work. Do not open ad-hoc connections in route handlers.
- Use `HTTPException` with a safe user-facing message. Do not leak stack traces,
  SQL, or whether another user's record exists.
- Record security- and evaluation-relevant actions through `audit()`.

### SQL and data

- Follow the existing naming style: plural table names (`courses`, `students`,
  `batches`, `pages`, `results`), snake_case columns, integer surrogate keys.
- Use foreign keys and explicit `ON DELETE` behavior.
- Add indexes for real query paths; document them in the architecture ERD.
- Store timestamps as SQLite UTC text (`CURRENT_TIMESTAMP`) unless an existing
  column uses another format.
- Escape `LIKE` wildcards in user search input.
- Do not add a new ORM or query builder without approval.

### API and security

- API routes live under `/api`. Keep portal and kiosk sessions separate.
- Sessions are signed HttpOnly cookies; never expose them to JavaScript.
- Validate and bound all input. Reject unsupported file types and oversized
  payloads before processing.
- Use `Cache-Control: no-store` for API responses. Do not add caching to
  authenticated data without a documented threat-model review.
- The first-registrant-becomes-admin behavior and open registration are known
  security gaps. Do not present them as production-safe.

### Frontend

- Keep the no-build, vanilla-ES-module approach. Do not introduce a framework
  or bundler without approval.
- All server calls go through `frontend/shared/js/api.js`; it adds
  `credentials: "same-origin"` and the `X-SmartDoc` header.
- Shared helpers belong in `frontend/shared/`. One page script per portal page
  belongs in `frontend/portal/js/pages/`.
- Use `textContent` or the existing escaping helpers for user data. Avoid
  `innerHTML` with untrusted values.
- Keep the kiosk and portal session flows separate; use
  `setUnauthorizedHandler` for session expiry.
- Respect the CSP: no inline scripts, no `onclick=`, no external CDNs.

### Tests

- Backend tests live in `tests/test_*.py` and use `TestClient(app)`.
- `tests/conftest.py` points `SMARTDOC_DATA_DIR` at a temporary directory; keep
  that isolation. Never write tests that depend on `data/smartdoc.db`.
- Assert both status codes and response bodies. Check that failures do not leak
  data.
- Keep tests deterministic; avoid arbitrary sleeps where a poll or event wait
  is possible.
- The UI smoke test requires a running server. Do not make the pytest suite
  depend on it.

### Documentation

- Use requirement IDs exactly as written (`FR-01`, `NFR-01`, `OQ-01`).
- Mermaid is used for architecture diagrams; keep diagrams consistent with the
  ERD and code.
- ADRs are short: context, options, decision, consequences. Add each new ADR to
  `docs/decisions/README.md`.
- Distinguish current behavior from target controls. Never document a planned
  control as already implemented.

---

## 7. Change workflow

1. Read the relevant FR, acceptance criteria, open questions, ADRs, and current
   code before editing.
2. Confirm the FR ID. If none exists, stop and resolve that first.
3. Check whether the change needs a new dependency or a database migration. If
   so, ask for approval before implementing.
4. Make the smallest change that satisfies the requirement. Preserve existing
   API paths and behavior unless the requirement explicitly changes them.
5. Add the success test and at least one failure-path test.
6. Update `docs/` and the ADR index when behavior, schema, security, or
   deployment changes.
7. Run `python -m pytest tests -q`. Run the UI smoke test if the change touches
   a user-visible flow.
8. Review the diff for secrets, PII, debug output, and unrelated edits.
9. Commit with the FR ID and, if applicable, the dependency justification.

### Definition of done

- [ ] The change maps to an existing `FR-xx`.
- [ ] Existing API paths and behavior are preserved or the change is explicitly
      required.
- [ ] Unit tests cover the feature.
- [ ] At least one failure-path test covers invalid, unauthorized, or degraded
      behavior.
- [ ] `python -m pytest tests -q` passes.
- [ ] UI smoke passes if a user-visible flow changed.
- [ ] `docs/` is updated for behavior/schema/security changes.
- [ ] Database changes are in a numbered migration, not a manual edit.
- [ ] Any new dependency was explicitly approved and has a one-line
      justification.
- [ ] Non-obvious logic has an explanatory comment or docstring.
- [ ] The commit message contains the relevant `FR-xx` ID(s).
- [ ] No secrets, student PII, or production data were added.

---

## 8. Known gaps and cautions

These are real current gaps. Do not assume they are fixed:

- Open registration with the first registrant becoming administrator.
- Admin audit views can expose student names and scores.
- The admin password-reset endpoint returns a temporary instructor password.
- Sessions are signed tokens without server-side revocation.
- Login throttling is in-memory and per-process; kiosk PIN attempts are not
  throttled per account.
- `COOKIE_SECURE` defaults to false; reset-link base URL may be derived from the
  request.
- Retention currently purges images only; results, OCR JSON, audit rows, and
  reset rows can persist indefinitely.
- No encryption at rest and no encrypted backups.
- Database migrations exist under `migrations/`; do not edit applied files or
  extend the legacy `SCHEMA` for existing tables.
- No linter, formatter, or type checker yet.
- The cloud validation client has only been exercised with mocked HTTP. A
  live-provider interception run is still required before claiming FR-17 is
  verified end to end.
- Quarantined records (`staging_assessment_buffer`) are reviewable and
  rejectable in the portal, but the review UI still lacks seven-field
  confidence display, Student Number candidate matching, rejected-history
  browsing, and the OQ-12 duplicate/conflict policy.
- No git history; the only rollback copy is the pre-refactor backup.

When a change touches one of these areas, update `docs/THREAT_MODEL.md` and add
tests that demonstrate the intended control.

---

## 9. Out of scope

Do not implement these unless the user explicitly changes the thesis scope:

- Essay or free-text grading.
- Multi-page stitching or multi-page assessments.
- Performance prediction or learning analytics.
- Enterprise APIs or registrar/SIS integration.
- Multi-campus deployment.
- Field testing or production pilot operations.
- Nonstandard assessment templates or non-A4/Short/Letter paper.
- Scoring of unscanned or missing papers.
- Report generation beyond the defined class-record population.
- Formula changes in the supplied Excel template.

This list mirrors `docs/REQUIREMENTS.md` §6. If a request seems to cross one of
these boundaries, flag it and ask before implementing.

---

## 10. Agent Skills (OpenCode)

Skills are installed in `~/.config/opencode/skills/`. If a task matches a skill, load it with the `skill` tool before acting.

**Precedence:** Sections 1–9 of this file always win over any skill. If a skill step conflicts with them, follow this file and tell the user. In particular:

- Do not run `git init` or commit unless the user asks, even if a skill says to commit after each step (§5.1).
- Do not add dependencies a skill suggests without the approval flow in §5.2.
- Specs and plans must map to existing FR IDs in `docs/REQUIREMENTS.md`. Do not invent requirements or create parallel spec documents without asking (§5.1, §5.4).
- Database changes use numbered migrations only (§5.5).
- The frontend stays vanilla ES modules with no framework or build step (§6).

**Intent → skill mapping:**

- New feature → `spec-driven-development`, then `planning-and-task-breakdown`, `incremental-implementation`, `test-driven-development`
- Bug or unexpected behavior → `debugging-and-error-recovery`
- Code review → `code-review-and-quality`
- Security concerns → `security-and-hardening`
- Simplification or refactor → `code-simplification`
- API design → `api-and-interface-design`
- UI work → `frontend-ui-engineering`
- Release or deploy → `shipping-and-launch`
