# SmartDoc Kiosk - Threat Model

**Status:** Draft for thesis adviser / security review  
**Source:** `docs/REQUIREMENTS.md` and `docs/ARCHITECTURE.md`  
**Baseline:** This is a **target-state** threat model. The current repository implements a subset of the architecture (FastAPI + SQLite + vanilla-JS kiosk/portal, with simulated feeder/OCR). Controls marked **target** are planned but not yet implemented; controls marked **partial** exist but need hardening. The data inventory states current behavior separately where it differs from the target.

**Scope rule:** The model covers the thesis system boundary: kiosk, edge OCR/pseudonymization, local SQLite and files, portal, cloud AI validation/NLQ, template population, and the operational deployment. It does not claim to cover university-wide network security, cloud-provider internal security, or nation-state threats.

---

## 1. Purpose and assumptions

The purpose of this threat model is to identify what can go wrong before the system is evaluated, so that privacy, record integrity, and availability controls are designed and tested rather than assumed.

### 1.1 Assumptions

- The kiosk is a single mini PC on the BUP local network. It is physically reachable by faculty and students during operating hours.
- The portal is served over HTTPS through Caddy. `COOKIE_SECURE=true` is required in production; the code default is `false` for local development.
- The cloud AI provider is an external processor. It receives only pseudonymized or non-identifying data in the target design; it is not trusted with raw student identifiers or full page images.
- Faculty accounts are authorized by the department. Students do not have accounts and do not sign in.
- The local operating system and service account are administered by the researcher/maintainer. A full OS compromise is treated as a catastrophic but low-likelihood event.
- Retention, encryption at rest, session timeout, and offline behavior are still open questions (`OQ-17`, `OQ-18`, `OQ-20`). This document does not invent those values.
- The evaluation may use real records only under RA 10173-compliant authorization, or anonymized/synthetic equivalents (assumption `A-10`, `OQ-23`).

### 1.2 Out of scope

- Nation-state actors, physical coercion, and hardware-level implants.
- Cloud-provider internal breaches beyond contractual and configuration controls.
- Denial of service at the ISP or campus-network level.
- Malware running with full OS administrator privileges (residual risk is recorded, but not solvable at application level).
- Multi-campus or multi-kiosk deployments (explicitly outside the thesis scope).

---

## 2. Risk rating method

Likelihood and impact are qualitative. They are used to prioritize design and testing, not to produce a statistically calibrated risk score.

| Rating | Likelihood | Impact |
|---|---|---|
| **Low** | Requires privileged local access, a difficult chain, or an unlikely user mistake. | Nuisance or limited operational inconvenience; no personal data or record integrity loss. |
| **Medium** | Plausible with an authenticated user, a common misconfiguration, or moderate effort. | Limited data exposure, recoverable record error, or short outage. |
| **High** | Reachable by an unauthenticated network client, likely default, or common user behavior. | Student/faculty personal data exposure, incorrect class records, or extended outage. |
| **Critical** | Not used for likelihood. | Widespread PII exposure, legal/RA 10173 breach, undetected record corruption, or full system compromise. |

**Risk priority** is inferred from the pair: Critical impact with High/Medium likelihood is addressed first; Low impact items are handled through normal maintenance.

---

## 3. Trust boundaries and entry points

```mermaid
flowchart LR
    subgraph Clients["Lower-trust clients"]
        Browser["Faculty / admin browser"]
        Kiosk["Kiosk touchscreen"]
        Person["Person at the kiosk"]
    end

    subgraph Edge["Trusted edge - kiosk mini PC"]
        Caddy["Caddy TLS reverse proxy"]
        API["FastAPI application"]
        Workers["OCR / validation workers"]
        DB[("SQLite + images + templates")]
        Feeder["Feeder / scanner"]
    end

    subgraph External["External processors"]
        Cloud["Cloud AI API"]
        SMTP["SMTP service"]
    end

    Browser -->|"HTTPS :443"| Caddy
    Caddy -->|"127.0.0.1:8000"| API
    Kiosk -->|"localhost HTTP"| API
    Person --> Kiosk
    API --> DB
    Workers --> DB
    API -->|"pseudonymized payload"| Cloud
    API -->|"reset email, if enabled"| SMTP
    API -->|"serial control"| Feeder
```

Every arrow above is an entry point; the concrete list is in section 6. The cloud boundary is deliberately narrow: the cloud must never receive raw names, raw student numbers, page images, templates, or database rows. The local edge is "trusted" only relative to the cloud; it is still subject to malware, theft, and insider risk.

---

## 4. Assets

| ID | Asset | Why it matters | Priority (C/I/A) | Owner |
|---|---|---|---|---|
| **AST-01** | Student identity and roster: name, Student Number, program/year/block, section | Direct personal data; used for matching and class-record placement. | High / High / Medium | Faculty / local edge |
| **AST-02** | Assessment data: scores, paper classification, submission date, course/section | Academic record; incorrect or leaked scores directly harm students and faculty. | High / Critical / High | Faculty / local edge |
| **AST-03** | Scan images of papers | Contain names, numbers, and scores; useful for review and audit. | High / High / Medium | Local edge |
| **AST-04** | Class record templates and populated workbooks | Contain roster, scores, and the instructor's formulas; corruption can break grading. | High / Critical / High | Faculty / local edge |
| **AST-05** | Pseudonym-to-student mapping | The key that re-identifies cloud-processed records. | Critical / Critical / High | Pseudonymizer / local DB |
| **AST-06** | Faculty credentials: password/PIN hashes, reset-token hashes | Account takeover leads to student-data access and record tampering. | Critical / Critical / Medium | Auth service / local DB |
| **AST-07** | Session tokens and signing key (`SECRET_KEY`/`secret.key`) | Forged or stolen tokens bypass authentication. | Critical / Critical / High | API / OS secret storage |
| **AST-08** | Audit and evaluation logs | Evidence of who did what; also contains PII and SQL/question text. | High / High / High | Local DB / researcher |
| **AST-09** | Configuration secrets: SMTP password, cloud API key | Leakage permits email abuse, cost abuse, or cloud data access. | Critical / Critical / Medium | OS environment / secret store |
| **AST-10** | Local database, images, templates, and backups | Aggregated data at rest; theft or corruption is a single point of failure. | Critical / Critical / Critical | Local edge / backup admin |
| **AST-11** | Feeder and hardware availability | A jam or actuator fault stops the workflow; unsafe control is a physical risk. | Low / High / High | Kiosk / maintainer |
| **AST-12** | Cloud AI and SMTP availability/integrity | Outage degrades validation/NLQ; spoofing can leak data or produce bad results. | High / High / High | External provider |
| **AST-13** | Application code and dependencies | Supply-chain compromise can bypass every application control. | High / Critical / Medium | Developer / maintainer |

**C/I/A** means confidentiality / integrity / availability priority. The asset owner is the role expected to protect it, not necessarily the role allowed to read it.

---

## 5. Actors and trust levels

| Actor | Trust level | Capabilities | Relevant threats |
|---|---|---|---|
| **Faculty (instructor)** | Authorized, scoped | Sign in, configure sessions, upload templates, scan, review own pages, query own records, export own data. | Account takeover, insider misuse, repudiation, accidental data export. |
| **Administrator** | Authorized, elevated operations; **no student scores by design** | Manage faculty accounts, reset passwords, change retention, view operational audit metadata. | Privilege abuse, audit over-exposure, account takeover. |
| **Kiosk operator** | Authorized at the device, shared physical context | Sign in with PIN/password, load paper, start/pause/resume, clear faults. | PIN observation, session sharing, unattended session, physical tampering. |
| **Student / data subject** | No account | Physically present; may see the screen or paper; may attempt to access the browser/device. | Shoulder surfing, screen capture, physical access. |
| **Cloud AI provider** | External processor, limited trust | Receives pseudonymized/non-identifying payloads; returns validation outcome or candidate SQL. | Data retention, re-identification, provider breach, prompt injection. |
| **SMTP provider** | External processor | Receives faculty email address and reset link when email reset is enabled. | Email interception, link leakage, provider breach. |
| **Local OS administrator / maintainer** | Highly trusted | Can read the database, files, secrets, logs, and backups. | Insider misuse, accidental exposure, backup theft. |
| **Network attacker** | Untrusted | Can reach exposed services; may attempt credential stuffing, scanning, or DoS. | Spoofing, DoS, exploitation of exposed endpoints. |
| **Malicious insider** | Authenticated or privileged | Can misuse legitimate access, copy exports, or tamper with records. | Repudiation, tampering, data exfiltration. |
| **Supply-chain attacker** | Untrusted | Compromises a dependency, update channel, or cloud SDK. | Elevation, data theft, backdoor. |
| **Backup thief** | Physical/offline | Steals backup media or a disk image. | At-rest data exposure, secret recovery. |
| **Service accounts** | System | Kiosk service, OCR worker, validation worker, template engine. | Over-privilege, token leakage, path abuse. |

**Important distinction:** Students are **data subjects**, not users. There is no student login and no student-facing API. Any student access to records is a privacy failure, not a supported use case.

---

## 6. Entry points

| ID | Entry point | Exposure / authentication | Data or actions reached | Threat notes |
|---|---|---|---|---|
| **EP-01** | `POST /api/auth/register` | Public when `REGISTRATION_OPEN=true`; invite code optional | Creates faculty account, credentials, sections; first account becomes admin | Highest-risk public path if left open in production. |
| **EP-02** | `/api/auth/login`, `/api/auth/reset/request`, `/api/auth/reset/confirm`, `/api/auth/reset/pin` | Public | Password/PIN verification, email reset tokens, password change | Brute force, reset-token leakage, host-header poisoning in reset links. |
| **EP-03** | `POST /api/kiosk/auth/login` | Public on the kiosk device | PIN or username/password -> kiosk cookie | 6-digit PIN, shoulder surfing, shared device, per-IP throttling. |
| **EP-04** | `/portal/*`, `/shared/*` | Public static files | Portal UI, shared JS/CSS | XSS, clickjacking, stale cached UI. No direct data store. |
| **EP-05** | `/kiosk/*` | Public static files on localhost/kiosk | Kiosk UI | Physical access, screen capture, browser devtools, unattended session. |
| **EP-06** | `/api/account/*` | Portal session | Profile, password/PIN, sections, CSV roster import | Student PII, formula injection in exports, account takeover. |
| **EP-07** | `/api/portal/batches*`, `/api/portal/tree`, `/api/portal/records`, `/api/portal/export/*` | Portal session, scoped by faculty | Sessions, pages, records, exports | IDOR/cross-faculty exposure, bulk export, cache leakage. |
| **EP-08** | `/api/portal/pages/{page_id}/image` | Portal session, ownership join | Raw scan image | Path traversal, predictable IDs, browser cache, unauthorized viewing. |
| **EP-09** | `PATCH /api/portal/pages/{page_id}` (verify) and `POST /api/portal/pages/{page_id}/reject` | Portal session, ownership join | Student match, score, review flag, result write, rejection | Score tampering, duplicate overwrite, repudiation, rejected record later written. |
| **EP-10** | `/api/assistant/ask` | Portal session | Natural-language question -> SQL -> answer | Prompt injection, SQL guard bypass, PII in question, expensive query. |
| **EP-11** | `/api/kiosk/batches*`, `/faults`, `/start`, `/resume`, `/abort`, `/complete` | Kiosk session, ownership join | Feeder control, batch status, page creation | Shared session, hardware abuse, duplicate/lost pages. |
| **EP-12** | `/api/portal/instructors*` | Admin session | List instructors, reset instructor password | Privilege abuse, temp-password exposure. |
| **EP-13** | `/api/portal/retention`, `/api/portal/purge` | Admin session | Retention setting, destructive image purge | Accidental or malicious data deletion; repudiation. |
| **EP-14** | `/api/portal/audit` | Portal/admin session | Audit entries with actor, action, details | PII over-exposure to admin; log tampering. |
| **EP-15** | Template upload/validation (target) | Portal session, ownership | `.xlsx` parsing, roster/column mapping | Malicious workbook, path abuse, resource exhaustion. |
| **EP-16** | `data/smartdoc.db`, `data/images/`, `data/templates/`, `data/secret.key`, `.env`, logs, backups | Local OS access only | All local data and secrets | Theft, tampering, accidental copy, no encryption at rest. |
| **EP-17** | Feeder serial/USB interface | Local process / physical | Motor and sensor commands | Command injection, physical tampering, unsafe movement. |
| **EP-18** | Cloud AI outbound HTTPS | Outbound from local edge | Pseudonymized validation payloads, NLQ question/schema | PII leakage, provider retention, spoofed endpoint, key theft. |
| **EP-19** | SMTP outbound | Outbound when configured | Faculty email address, reset link | Email interception, spoofing, credential leakage. |
| **EP-20** | OS, SSH, Caddy, systemd, browser profile | Local/network administrative | Full control, TLS keys, logs, service configuration | Full compromise, misconfiguration, unpatched services. |
| **EP-21** | `GET /healthz` | Public | Liveness only | Reconnaissance; no data. Keep it minimal. |

---

## 7. STRIDE threats

The tables below use **L** = likelihood and **I** = impact. "Planned mitigation" includes the target control and, where relevant, a note on the current gap. Requirement IDs refer to `REQUIREMENTS.md`.

### 7.1 Spoofing

| ID | Threat | L | I | Planned mitigation | Requirements |
|---|---|---|---|---|---|
| **S-01** | An unauthenticated attacker guesses or credential-stuffs a faculty password and signs in as that instructor. | High | High | Argon2 password hashes; generic "incorrect username or password" response; per-IP **and per-account** throttling with backoff; audit of failed and successful logins; strong password policy; optional MFA/SSO if the university provides it. Current code has Argon2 and an in-memory limiter keyed by IP+username, but no MFA. | FR-01, NFR-SEC-01, OQ-18 |
| **S-02** | An attacker brute-forces the 6-digit kiosk PIN or observes it at the device. | High | High | Enforce 6-digit minimum; throttle by device **and** by account, not just source IP; short kiosk session (currently 30 minutes); require password re-entry before sensitive review/template actions; privacy screen and operator supervision; audit kiosk login/logout. Current limiter uses the kiosk IP, so one attacker can affect the shared device. | FR-01, NFR-SEC-01, OQ-18 |
| **S-03** | A session cookie is stolen or replayed through a shared kiosk, XSS, or an HTTP deployment. | Medium | High | `HttpOnly`, `SameSite=Lax/Strict`, `Secure` in production, strict CSP, short token TTL, logout clearing, no token in URLs, and server-side revocation/token versioning. Current code has HttpOnly/SameSite and configurable `Secure`, but no server-side revocation and `Secure` defaults to false. | FR-01, NFR-SEC-01 |
| **S-04** | A cloud AI or SMTP endpoint is spoofed, or an API key is stolen and used to submit data or send mail. | Medium | High | TLS certificate verification; fixed/allowlisted provider endpoints; outbound egress firewall; API keys in environment/secret store, never in frontend or logs; least-privilege provider keys; rotation procedure; validate all responses before use. Current code sends cloud requests server-side but the provider adapter is target work. | FR-17, FR-24, NFR-SEC-01 |

### 7.2 Tampering

| ID | Threat | L | I | Planned mitigation | Requirements |
|---|---|---|---|---|---|
| **T-01** | An authenticated faculty member uses another faculty member's IDs or query parameters to read or modify records (IDOR/ownership bypass). | Medium | High | Deny-by-default server-side authorization on every request; ownership resolved through `faculty_id` joins; return 404 for non-owned entities; never trust a client-supplied owner; cross-faculty tests with two accounts. Current code has ownership helpers for batches/courses/pages, but the audit view is broader for admins. | FR-02, FR-21, NFR-SEC-01 |
| **T-02** | SQL injection or a bypass of the NLQ guard produces a write, DDL, stacked statement, or cross-faculty read. | Medium | Critical | Exactly one `SELECT`; `sqlglot` parse/re-serialise and allowlist; scoped temporary views; `PRAGMA query_only`; SQLite authorizer; timeout and row limit; no database credentials or rows in the cloud model; adversarial query suite. Current code has an NLQ guard, but it must be re-tested against the target schema. | FR-25, NFR-SEC-03 |
| **T-03** | A path traversal or arbitrary path value reads/writes files outside the intended image or template directory. | Medium | High | Fixed storage roots; resolve and verify the final path is under the root; generated filenames; no user-supplied filesystem paths; template cell targets resolved from the validated mapping, never from the browser; atomic writes. Current `image_path()` guard exists; template upload/population is target work and needs the same guard. | FR-06, FR-23, NFR-SEC-01 |
| **T-04** | A malicious `.xlsx` template contains macros, external links, embedded objects, or formula injection that alters behavior or exfiltrates data. | Medium | High | Reject macros, embedded objects, and external links; validate the supported sheet/roster/column structure before saving; load with `data_only=False` and never execute formulas; write only mapped score cells; size limits; keep the original upload. Current template upload is not implemented. | FR-06, FR-23, NFR-COMPAT-02 |
| **T-05** | An attacker with local or backup access modifies the database, audit log, images, or backups to hide an action or change a score. | Low | High | Restrict file/directory permissions to the service user; append-only application behavior; periodic audit export or hash chain; encrypted backups; integrity checks before restore; separate backup credentials. Current audit is an ordinary SQLite table with no tamper-evident chain. | FR-04, FR-20, NFR-SEC-04 |
| **T-06** | A duplicate or conflicting scan silently overwrites a confirmed score, or a score is written before review. | Medium | High | Enforce the review gate; one result per page; detect duplicate `(session, student, paper column)` and route to review; apply the OQ-12 policy explicitly; transactional writes; audit before/after. Current schema has `UNIQUE(page_id)` on results, but duplicate-scan policy is unresolved. | FR-19, FR-22, OQ-12 |

### 7.3 Repudiation

| ID | Threat | L | I | Planned mitigation | Requirements |
|---|---|---|---|---|---|
| **R-01** | A faculty member denies reviewing, correcting, confirming, or writing a score. | Medium | High | Require an authenticated action for every review/write; record actor, timestamp, entity, before/after values, and outcome; no anonymous writes; audit entries are retained and exported for evaluation. Current code audits `PAGE_VERIFIED`/`PAGE_REJECTED` and writes `verified_by`, but the audit store is mutable. | FR-03, FR-04, NFR-SEC-04 |
| **R-02** | A kiosk action cannot be attributed because the device used a shared or unattended session. | Medium | High | Short kiosk session; re-authentication before review/template-changing operations; audit kiosk login/logout and device identity; clear the screen on timeout; require the operator to sign in again after inactivity. Current kiosk sessions last 30 minutes and there is no re-auth gate. | FR-03, OQ-18 |
| **R-03** | An administrator or cloud provider denies changing an account, retention setting, or processing outcome, or the result cannot be reproduced. | Low | Medium | Audit admin actions; record provider/model/version, prompt hash, and response for each validation/NLQ run; retain local fallback results; provider contract/DPA. Current audit records actions but not model/version. | FR-04, FR-17, FR-24 |

### 7.4 Information disclosure

| ID | Threat | L | I | Planned mitigation | Requirements |
|---|---|---|---|---|---|
| **I-01** | A faculty member reads another faculty member's records through a list, aggregate, export, image, or NLQ result. | Medium | Critical | Server-side ownership filter on every query; scoped views for NLQ; 404 for non-owned IDs; test matrix with two faculty accounts and one unauthenticated client; no client-supplied owner IDs. Current code has ownership joins on main record paths, but every new endpoint must be added to the access-control test. | FR-02, FR-21, NFR-SEC-01 |
| **I-02** | Raw student names, numbers, OCR text, or page images leave the edge for the cloud AI. | High | Critical | Edge tokenization; strip names/numbers from validation payloads; never send page images or templates; redact student identifiers in NLQ questions; intercept outbound requests in tests and assert zero raw identifiers; provider DPA and zero-retention configuration. Current: tokenization and the cloud validation client are implemented; tests assert the outbound payload has zero raw names/numbers. Cloud calls are off unless configured, so a live-provider interception run remains target work. | FR-16, FR-17, NFR-SEC-02, OQ-07, OQ-17 |
| **I-03** | Scan images or templates are exposed through a static mount, predictable URL, directory listing, or browser cache. | Medium | High | Keep `data/` outside static mounts; deliver images only through an authenticated, ownership-checked endpoint; use the path guard; no directory listing; `Cache-Control: private, no-store` for sensitive responses or a short private cache with clear-on-logout. Current image endpoint is authenticated and path-guarded, but returns `private, max-age=300`. | FR-02, FR-21 |
| **I-04** | The mini PC, disk, or backup media is stolen, exposing the database, images, templates, and signing key. | Medium | Critical | Full-disk encryption; encrypted backups; restrictive file permissions; service account only; secure storage of backup media; rotate `SECRET_KEY` after a suspected compromise; test restore. Current code has no encryption at rest by default; `secret.key` is generated on disk with `0600`. | FR-20, OQ-17 |
| **I-05** | Stored or reflected XSS in the portal/kiosk steals a session or displays attacker-controlled content. | Medium | High | Strict CSP (`script-src 'self'`, no inline script); output encoding; use `textContent`/DOM APIs instead of untrusted `innerHTML`; validate imported CSV/template text; dependency review; HttpOnly cookies; UI security tests. Current CSP exists, but frontend rendering must be reviewed against every new data field. | FR-21, NFR-SEC-01 |
| **I-06** | Logs, audit details, or error messages expose student PII, generated SQL, secrets, or scores to a broader audience than intended. | High | High | Structured logging with explicit redaction; generic client errors; do not log raw names/numbers or full prompts; separate academic audit from security audit; redact student names/scores from the administrator's audit view; restrict log file permissions and retention. Current code stores question/SQL and `PAGE_VERIFIED`/`PAGE_REJECTED` details in `audit_log`; verification details now store student ids rather than names, but admin currently sees all entries. | FR-02, FR-04, NFR-SEC-02 |
| **I-07** | A password-reset token leaks through email, browser history, referrer headers, logs, or a spoofed Host header. | Medium | High | One-time token stored only as SHA-256; 30-minute expiry; mark used on reset; clear other reset links when a password changes; set `PORTAL_BASE_URL` or validate the Host header; `Referrer-Policy: same-origin`; never log the raw token; SMTP over TLS. Current code hashes and expires tokens and clears them on PIN reset, but `_reset_link()` falls back to `request.base_url` when `PORTAL_BASE_URL` is empty. | FR-01, OQ-18 |
| **I-08** | The cloud provider retains, reuses, or re-identifies pseudonymized data, or a provider breach exposes assessment records. | Medium | High | Minimal payload; no images/templates; pseudonymous tokens only; provider DPA and zero-retention/limited-use terms; review provider data-processing configuration; record provider/model/version; local fallback if terms are unacceptable. | FR-16, NFR-SEC-02 |
| **I-09** | A CSV/XLSX export or browser cache leaves student data on a shared faculty computer. | Medium | High | Require authentication and ownership; audit every export; `Content-Disposition: attachment`; `Cache-Control: no-store`; limit rows; clear browser data on logout; faculty handling policy; avoid shared downloads folder. Current export is authenticated and audited, but the file persists wherever the browser saves it. | FR-21 |

### 7.5 Denial of service

| ID | Threat | L | I | Planned mitigation | Requirements |
|---|---|---|---|---|---|
| **D-01** | Repeated failed logins or reset attempts lock out a legitimate user or exhaust the limiter's resources. | High | Medium | Per-account and per-IP counters; exponential backoff; prune expired entries; avoid a single global kiosk IP lock that lets one attacker disable the device; admin unlock procedure; monitor 429 rates. Current limiter is in-memory and keyed by source IP (+ username for portal); a kiosk attacker shares the device IP. | FR-01, NFR-SEC-01 |
| **D-02** | A large or malicious template/roster/file upload consumes memory, CPU, or disk and blocks the kiosk. | Medium | High | Request size limits; `.xlsx`/CSV type validation; row/sheet limits; parse in a bounded worker with timeout; temp-file cleanup; disk quota/alerts. Current roster import caps 200k characters and 1000 rows; template upload is target work. | FR-06, FR-21 |
| **D-03** | A slow or unavailable cloud AI service stalls feeding, validation, or NLQ and grows an unbounded queue. | High | High | DB-backed validation queue; per-call timeout; retry with backoff and a retry cap; local scan/OCR/storage continue; backpressure/queue-depth alarm; local NLQ template fallback. Current pipeline is simulated/local; the target architecture defines the queue. | NFR-AVAIL-04, OQ-20 |
| **D-04** | An expensive NLQ query consumes CPU or holds a database lock long enough to affect the kiosk. | Medium | Medium | One SELECT; allowlisted tables/functions; query timeout; row limit; `query_only`; short-lived connection; complexity limits; run against read-only views. Current NLQ has a guard, but limits should be written into the target configuration. | FR-25, NFR-SEC-03 |
| **D-05** | Disk full, WAL corruption, power loss, or an interrupted template write corrupts the database or class record. | Medium | Critical | Disk-space monitoring; retention of images; WAL and short transactions; atomic temp-file write then replace; backup and restore test; integrity check; stop accepting pages before disk exhaustion. Current retention purges images only; results/audit/reset rows are not purged. | NFR-AVAIL-02, NFR-AVAIL-05 |
| **D-06** | A feeder jam, multi-feed, empty tray, skew, or physical tampering stops the scan and loses/duplicates pages. | High | Medium | Detect faults and pause; preserve accepted pages; require sensor-clear before resume; watchdog/emergency stop; enclosure and key/lock; audit each fault; test fault injection. Current code has a simulated fault taxonomy and pause/resume behavior. | FR-10, NFR-PERF-05, OQ-14 |

### 7.6 Elevation of privilege

| ID | Threat | L | I | Planned mitigation | Requirements |
|---|---|---|---|---|---|
| **E-01** | Open self-registration lets an attacker create a faculty account, and the first registrant becomes administrator. | High | Critical | Set `REGISTRATION_OPEN=false` in production; require an invitation code and/or administrator approval; bootstrap the first administrator offline; make first-admin creation atomic; audit account creation; monitor unexpected registrations. Current default is `REGISTRATION_OPEN=true` with no registration code, and the first account receives `admin`. This is the highest-priority configuration gap. | FR-01, NFR-SEC-01 |
| **E-02** | A kiosk-scoped session is used against portal or administrator APIs. | Medium | High | Separate cookie names and JWT scopes; server-side scope/audience check; kiosk-only dependencies; short kiosk TTL; tests that a kiosk token cannot call portal/admin endpoints. Current `read_token()` checks the scope and kiosk/portal cookies are separate. | FR-01, FR-02 |
| **E-03** | A parser bug or allowlist gap in the NLQ guard lets a generated query write, read another faculty's data, or call a dangerous function. | Low | Critical | Defense in depth: parser allowlist, scoped temp views, read-only connection, SQLite authorizer, timeout/row limit, no writes, regression/adversarial tests, pinned/updated `sqlglot`. Current guard exists but must be treated as security-critical code. | FR-25, NFR-SEC-03 |
| **E-04** | Prompt injection makes the cloud model ignore the schema, leak system instructions/secrets, or return an unsafe SQL statement. | Medium | High | Send only allowlisted schema and pseudonymized question; never send secrets, rows, or tool credentials; validate the returned SQL structurally; ignore model instructions outside the schema; red-team prompt-injection tests; record model/version. | FR-24, FR-25 |
| **E-05** | Compromise of the OS or service account gives full access to the database, files, signing key, and cloud credentials. | Low | Critical | Least-privilege service account; systemd hardening (`NoNewPrivileges`, `ProtectSystem`, `PrivateTmp`, single writable data dir); patch OS/dependencies; SSH keys only; host firewall; file permissions; secrets outside the repo; monitor unusual access. | NFR-SEC-01, NFR-AVAIL-01 |
| **E-06** | A compromised dependency or leaked cloud API key allows code execution, data exfiltration, or cost abuse. | Low | Critical | Pin/lock dependencies; review upgrades; minimal dependency set; vulnerability scanning; secret scanning; cloud key restrictions and rotation; never put provider keys in frontend code; build from trusted sources. Current requirements are version-ranged rather than fully locked, and the key is read from environment. | NFR-SEC-01 |
| **E-07** | An administrator uses the "reset instructor password" feature to obtain a temporary password and sign in as that instructor. | Medium | High | Record and alert admin password resets; return the temporary password only to the instructor (email/one-time link) or force a change at first sign-in; add a break-glass procedure; keep administrators out of academic records by default; audit the subsequent sign-in. Current endpoint returns the temporary password to the administrator. | FR-01, FR-02, NFR-SEC-01 |

---

## 8. Priority threats

These are the threats that should drive implementation and test effort before the pilot/evaluation.

| Rank | Threat | Why it is prioritized | Required evidence before evaluation |
|---|---|---|---|
| 1 | **E-01** - open registration / first-admin bootstrap | A default-open public endpoint can create an administrator account. This is a configuration and release-blocking risk. | Production config has registration closed or invite/admin-approved; first-admin creation is offline/atomic; test proves no public path creates an admin. |
| 2 | **I-02** - raw PII to cloud | Directly violates FR-16/NFR-SEC-02 and RA 10173 expectations. | Intercepted payloads contain zero raw names/numbers/images; NLQ question redaction test passes. |
| 3 | **I-04** - local disk/backup theft | All student data, templates, audit, and the signing key are on one mini PC. | Encryption-at-rest decision is recorded; backups encrypted; file permissions verified; restore tested. |
| 4 | **I-01** - cross-faculty exposure | Any missed ownership check discloses another instructor's class records. | Two-faculty access matrix with 0 cross-faculty successes across all endpoints, including exports and NLQ. |
| 5 | **T-02 / E-03** - NLQ SQL guard bypass | A single bypass can read another faculty's data, write records, or expose the database. | Adversarial query suite: 100% allowlist pass, 0 writes/DDL/multi-statement executions, 0 cross-faculty rows. |
| 6 | **I-06** - audit/log/admin over-exposure | Audit currently contains before/after names and scores, and admins can read all of it. | Admin audit view is redacted to metadata; logs contain no raw identifiers; log access is restricted. |
| 7 | **D-03** - cloud outage stalls ingestion | Cloud latency must not stop the feeder or corrupt accepted records. | Outage simulation: local scanning/OCR/storage continue; queue drains; 0 corrupted records; no auto-confirm. |
| 8 | **R-02** - shared kiosk attribution | A shared 30-minute session weakens non-repudiation and review accountability. | Kiosk login/logout audit, timeout behavior, and re-auth for review/template actions are tested. |

---

## 9. Data inventory

This inventory describes both the **current implementation** and the **target architecture**. Current behavior is stated first where it differs. "TBD" means the thesis has not set a value; the open question is referenced rather than guessed.

### 9.1 Personal data stored

| Data category | What is stored | Why it is stored | Retention period | Who can access it |
|---|---|---|---|---|
| **Faculty account and profile** | Username, full name, email, department, role, created timestamp | Authentication, attribution of records, account management, password-reset email | Current: account lifetime; no self-delete. Target: account lifetime plus audit retention (**TBD**, OQ-18/OQ-20). | Faculty member (own profile); administrator sees username/name/email/department/role via the instructor list; password/PIN hashes are never returned by the API. |
| **Faculty credentials and reset records** | Argon2 password hash, Argon2 PIN hash, keyed `pin_lookup`, reset-token SHA-256, reset method, expiry, used timestamp | Sign-in, kiosk PIN lookup, password recovery | Current: hashes for account lifetime; reset rows are not purged, but tokens expire after 30 minutes. Target: purge expired/used reset rows after a defined audit window (**TBD**, OQ-18). | Auth service and local DB only. Administrators can issue a temporary password but cannot read stored hashes. |
| **Student roster** | Student Number, full name, course/section association | Match an extracted paper to a student and place the score in the correct class-record row | Current: until the section/course is deleted; deletion is blocked when scans exist. Target: academic-record retention (**TBD**, OQ-20). | Owning faculty; local kiosk service; no administrator access by design; never sent to the cloud. |
| **Assessment records** | Score, maximum score, date recorded, assessment/paper classification, student, section/course, batch/session | Academic record, class-record population, retrieval, NLQ | Current: results persist indefinitely; only images are purged. Target: **TBD** (OQ-20). | Owning faculty; local validation/template workers; NLQ scoped to owner. Target: administrator has no score access. |
| **OCR/extraction data** | Raw OCR JSON, extracted name text, score text, confidence, review flag, verifier identity/timestamp | Review, audit, extraction-quality evaluation (O2a-O2d) | Current: with the page row, effectively indefinite. Target: same as page/assessment retention (**TBD**). | Owning faculty; local OCR/validation workers. Target cloud payload: pseudonymized fields only, no raw OCR text/name. |
| **Scan images** | Page image containing name, number, score, and possibly other visible fields | Visual review and audit of extraction/matching | Current: `RETENTION_DAYS` default **180 days** (configurable 1-3650); daily purge deletes the file and nulls `raw_image_path`, but keeps the page row. Target: **TBD** (OQ-17/OQ-20). | Owning faculty through an authenticated image endpoint; kiosk service; local OS administrator. Never sent to cloud in the target design. |
| **Class record templates and populated workbooks** | Uploaded `.xlsx`, roster rows, scores, formulas, formatting, original and populated versions | Template population (O3b), formula preservation, audit | Current: template upload/population is not implemented. Target: original plus populated versions until faculty deletion or retention (**TBD**, OQ-13/OQ-20). | Owning faculty; local template engine; local OS administrator. Never sent to cloud. |
| **Pseudonym mapping** | Local `student_id` to opaque `pseudonym_token` link, creation/retirement timestamps | Satisfy FR-16 while allowing local re-identification for display and template writes | Current: implemented in migration `0001` and `backend/services/pseudonym.py`; one active token per student, retired tokens retained. Target: while the student/assessment is retained (**TBD**, OQ-17). | Pseudonymizer/API only. Not exposed to the portal, administrator, cloud, or logs. |
| **Cloud validation outcomes and staging buffer** | Validation attempt number, model/version, request hash, outcome, reason code, validated model output; quarantined pseudonymized payload and token; review resolution, resolver, and timestamp | Prove FR-17 outcomes and hold uncertain records outside the ledger until review | Current: implemented in migrations `0002` and `0003`; rows persist with the page. Target: **TBD** (OQ-20). | Local validation worker and the owning faculty member through `GET /api/portal/batches/{id}/pages`; faculty can accept or reject a staged page. No raw names/numbers in these rows. |
| **Audit and evaluation logs** | Actor, action, entity, timestamp, outcome, `detail_json` (may include question text, SQL, before/after names and scores) | Accountability, FR-04, evaluation evidence, incident investigation | Current: indefinite; no purge job for `audit_log`. Target: audit retention **TBD**; evidence retention must be defined for the study. | Current: faculty see their own/scoped entries; administrators see all entries. Target: faculty own entries; administrator sees redacted operational metadata, not student scores. |
| **NLQ query logs** | Question text, generated SQL, status, latency, row count, model/version (target) | O2e/O2f evaluation, debugging, abuse detection | Current: question/SQL stored in `audit_log`; target `nlq_queries` retention **TBD** (OQ-20). | Faculty own queries; researcher for aggregate evaluation; administrator metadata only. No database rows are stored in the cloud. |
| **Session tokens and signing key** | JWT in HttpOnly cookie; `SECRET_KEY` or `data/secret.key` | Authenticate portal/kiosk requests | Current: portal session 8 hours, "remember me" 30 days; kiosk 30 minutes; no server-side session store. Key persists until rotated. Target: session timeout/revocation **TBD** (OQ-18). | Cookie is held by the client; server verifies it. Local OS administrator can read the key file. No administrator UI access. |
| **Backups** | Copy of SQLite DB, images, templates, and possibly configuration/secrets | Recovery from disk failure, corruption, or accidental deletion | Current: no scheduled backup implementation in scope. Target: nightly encrypted backup with a defined retention (**TBD**, OQ-20). | Backup administrator; encrypted at rest; restore should be logged and performed by an authorized maintainer. |
| **Evaluation ground truth** | Predictions, ground-truth labels, per-field match decisions, benchmark outputs | Compute and reproduce O2a-O2d metrics | Target: study/evaluation retention **TBD**; delete or anonymize when the thesis is complete. | Researcher only; use anonymized/synthetic data where possible (assumption A-10, OQ-23). |

### 9.2 Data minimization rules

- Only the seven defined fields are extracted. Essays, free-form answers, and multi-page documents are not processed.
- The cloud receives the minimum validation payload: pseudonymous token plus non-identifying assessment fields. Page images, templates, raw OCR text, and database rows stay local.
- NLQ sends a schema description and a pseudonymized question, not rows. Student identifiers in the question are tokenized before egress.
- Student accounts are not created. Students are data subjects, not users.
- The system does not compute grades or final ratings outside the template's existing formulas (FR-23).
- Evaluation exports must use anonymized/synthetic data unless RA 10173 authorization covers real records.

### 9.3 Current versus target retention summary

| Data | Current behavior | Target behavior |
|---|---|---|
| Scan images | Purged after `RETENTION_DAYS` (default 180); path nulled, DB page remains | Policy **TBD** (OQ-20) |
| Results/scores | Retained indefinitely | Policy **TBD**; academic-record retention to be defined |
| OCR raw JSON | Retained with page | Same as page retention |
| Cloud validation rows and staging buffer | Retained with the page; no purge job yet | Same as page/assessment retention **TBD** (OQ-20) |
| Audit log | Retained indefinitely; no purge | Audit retention **TBD**; separate academic/security retention |
| Password-reset rows | Retained; token expires in 30 min | Purge expired/used rows after audit window |
| Templates | Not implemented | Original + populated retained until deletion/retention **TBD** |
| Backups | No scheduled implementation | Encrypted nightly backup; retention **TBD** |
| Encryption at rest | Not enabled by default | Decision **TBD** (OQ-17) |

---

## 10. Current control gaps to close before deployment

This section is deliberately blunt: the current repository is a working baseline, not a production-hardened system. These gaps do not all block development, but they must be resolved or explicitly accepted before the pilot/evaluation.

| # | Gap | Current evidence | Required action |
|---|---|---|---|
| 1 | Self-registration is open by default and the first account becomes admin. | `REGISTRATION_OPEN` defaults to `True`; `REGISTRATION_CODE` defaults to empty; `register()` assigns `admin` when `COUNT(*) == 0`. | Set registration closed or invite/admin-approved in production; bootstrap the first admin offline; add a test that no public path creates an admin. |
| 2 | A kiosk PIN can reset the portal password. | `POST /api/auth/reset/pin` accepts username + PIN + new password. | Treat the PIN as a password-equivalent secret; consider requiring an additional factor for reset, or restrict PIN reset to a trusted device. |
| 3 | Kiosk sessions have no re-authentication gate. | Kiosk cookie TTL is 30 minutes; review/template-changing actions do not ask for the password again. | Add re-auth before review confirmation/template changes, or shorten the session and require sign-in per operator. |
| 4 | Sessions cannot be revoked server-side. | Signed JWT is stateless; password change does not invalidate existing cookies. | Add a session version/`not_before` claim or a server-side session table; invalidate on password change and logout-all. |
| 5 | Login limiter is keyed by source IP. | `LoginLimiter` key is `portal:{ip}:{username}` or `kiosk:{ip}`. | Add per-account/device counters; prevent one attacker from locking the shared kiosk IP; monitor 429s. |
| 6 | `COOKIE_SECURE` defaults to false. | `settings.COOKIE_SECURE = _bool("COOKIE_SECURE", False)`. | Require `true` in production; fail closed or warn loudly if HTTPS is enabled without it. |
| 7 | Administrator audit view exposes student identifiers and scores. | `GET /api/portal/audit` returns all entries to admin; `PAGE_VERIFIED` detail now stores student ids instead of names but still includes scores. | Redact student identifiers/scores for administrators; give them operational metadata only, or add a documented break-glass process. |
| 8 | Audit log is mutable and has no tamper evidence. | `audit_log` is an ordinary SQLite table; no hash chain/WORM/export. | Add periodic signed/hashed audit export, restricted DB permissions, and restore/verification procedure. |
| 9 | Retention only purges images. | `retention.purge_old_images()` deletes image files and nulls `raw_image_path`; results, audit, reset rows, and OCR JSON persist. | Define retention for each data category (OQ-20); implement purge/anonymization jobs and audit them. |
| 10 | No encryption at rest by default. | SQLite DB, images, templates, and `secret.key` are plain files under `data/`. | Decide RA 10173 requirement (OQ-17); use full-disk encryption and encrypted backups at minimum. |
| 11 | Reset links fall back to the request Host header. | `_reset_link()` uses `PORTAL_BASE_URL` if set, otherwise `request.base_url`. | Require a configured public base URL or validate allowed hosts; test Host-header poisoning. |
| 12 | Sensitive images are cached by the browser. | Image endpoint returns `Cache-Control: private, max-age=300`. | Use `no-store` for sensitive images or a short cache with explicit clear-on-logout; document the choice. |
| 13 | Cloud validation and the review gate are implemented, but template controls are not. | The validation client, strict response schema, validation log, staging buffer, and faculty review/reject endpoints exist. Cloud calls are disabled unless `CLOUD_AGENT_URL` is set; no live-provider run has been recorded. Review still lacks seven-field confidence display, Student Number candidate matching, rejected-history browsing, and the OQ-12 duplicate policy. Template upload/population is still missing. | Run a live-provider interception test with a real endpoint; close the remaining review-queue gaps; build FR-06/22/23 template controls. |
| 14 | No MFA/SSO. | Password or 6-digit PIN only. | Record as an accepted risk for the thesis, or integrate university SSO if available (OQ-18). |
| 15 | Dependency versions are ranges, not a locked set. | `requirements.txt` uses lower/upper bounds. | Produce a lockfile for evaluation; scan and review dependencies; keep `sqlglot`/FastAPI patched. |
| 16 | Backup/restore procedure is not implemented. | No scheduled backup job in the current code. | Add encrypted backup, retention, restore test, and an audit record; keep backup media off the kiosk. |
| 17 | Administrator can obtain a temporary instructor password. | `POST /api/portal/instructors/{id}/reset` returns a temporary password to the admin. | Send a one-time reset link to the instructor or force a password change at next sign-in; audit and alert the reset; keep admin access to academic records disabled by default. |

---

## 11. Residual risks and open decisions

Even after the planned mitigations, the following risks remain. They should be tracked in the thesis limitations/security section.

| Risk | Why it remains | Decision needed |
|---|---|---|
| **OS compromise** | An attacker with administrator/root on the mini PC can read the DB, images, signing key, and cloud credentials. | Accept as low-likelihood/catastrophic; harden the host and restrict physical/SSH access. |
| **Cloud-provider breach or retention** | Pseudonymized data is still assessment data; provider controls are contractual, not technical. | Select a provider with acceptable DPA/zero-retention terms; keep payloads minimal; document the residual risk. |
| **Physical theft of kiosk/backup** | The device and backup media can be stolen. | Decide on full-disk encryption, locked enclosure, and encrypted off-site backup (OQ-17/OQ-20). |
| **No MFA/SSO** | Password/PIN remains the only factor. | Accept for the thesis or integrate university SSO (OQ-18). |
| **Administrator audit access** | Current admin can see student PII in audit details. | Decide whether administrators need any academic-record visibility; default to no (least privilege). |
| **Retention undefined** | Image/DB/audit retention is not specified in the thesis. | Resolve OQ-20 before using real student records. |
| **Kiosk PIN entropy** | A 6-digit PIN is guessable if throttling fails and observable at the device. | Add re-auth, device binding, and physical privacy controls. |
| **Faculty device security** | Faculty browsers may be shared, infected, or left signed in. | Session timeout, no-store responses, logout, user policy, avoid long "remember me" on shared devices. |
| **Prompt injection** | The cloud model may be influenced by question text; output filtering is probabilistic. | Keep the SQL allowlist and local execution guard authoritative; red-team tests; never give the model tools or secrets. |
| **LLM accuracy** | A valid but wrong query/answer can mislead faculty. | Report accuracy/latency (O2e/O2f), show generated SQL/checks, and require clarification when uncertain (OQ-19). |
| **Network-level DoS** | The kiosk can be cut off from the cloud/network. | Local scanning/OCR/storage continue; document offline behavior (OQ-20). |
| **Insider misuse** | A legitimate faculty/admin can copy or misuse data they are authorized to see. | Audit exports/views, least privilege, handling policy, and RA 10173 training. |

### 11.1 Open questions that affect this threat model

- **OQ-07:** Exactly which data crosses the cloud boundary (pseudonymous ID only, OCR text, cropped images, full page images)?
- **OQ-12:** What is the duplicate-scan policy (overwrite, reject, flag, keep both)?
- **OQ-13:** What is the exact supported template structure and cell map?
- **OQ-17:** What pseudonymization technique and encryption-at-rest requirement apply?
- **OQ-18:** What authentication method, session timeout, and account-provisioning process are required?
- **OQ-19:** Do uncertain NLQ answers require confidence flags/review, or only extraction/validation?
- **OQ-20:** What are the retention, availability, recovery, and offline-operation targets?
- **OQ-23:** Will real student records be used, or only anonymized/synthetic data?

---

## 12. Review and verification plan

This threat model should be reviewed:

- before the first pilot/evaluation with real or realistic records;
- whenever a new endpoint, data field, cloud provider, or deployment component is added;
- when retention/encryption/session decisions are made (OQ-17, OQ-18, OQ-20);
- after any security incident or near miss;
- at thesis finalization, as part of the limitations and RA 10173 discussion.

### 12.1 Minimum security tests before evaluation

| Test | Evidence expected |
|---|---|
| Unauthenticated access matrix | 0 unauthenticated successes on every protected page/API; no student data in public responses. |
| Two-faculty isolation matrix | 0 cross-faculty reads/writes/exports/NLQ results; 403/404 without record data. |
| Cloud payload inspection | 0 raw student names, 0 raw student numbers, 0 images/templates in outbound requests and cloud logs. |
| NLQ adversarial suite | 100% of generated SQL passes allowlist; 0 writes/DDL/multi-statement executions; 0 cross-faculty rows. |
| Review gate test | 0 low-confidence/unmatched pages written to the class record before explicit faculty confirmation. |
| Template write test | Correct cell per confirmed page; 0 formula cells changed; 0 partial writes after failure. |
| Cloud outage test | 0 corrupted/lost accepted records; feed/OCR/storage continue; queue recovers. |
| Restart/durability test | 100% of accepted records survive restart; 0 duplicate/lost page sequence numbers. |
| Audit completeness test | 100% of defined events produce actor/timestamp/entity/action/outcome; admin view redacted. |
| Open-registration test | Production config cannot create a public admin/faculty account without the approved provisioning path. |

---

## 13. Summary

The highest-risk areas are not exotic attacks: they are **default configuration**, **the cloud boundary**, **local data at rest**, **ownership checks**, and **the NLQ guard**. The architecture already places the right boundaries (edge pseudonymization, local system of record, read-only SQL); this threat model makes the required controls and the remaining gaps explicit so they can be implemented and tested before the thesis evaluation.
