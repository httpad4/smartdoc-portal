# SmartDoc

Paper-scanning kiosk and faculty web portal. One Python server (FastAPI + SQLite) serves two web UIs:

| UI | Address | Used on |
|---|---|---|
| **Kiosk** (touchscreen) | `http://localhost:8000/kiosk/` | the 7-inch screen on the Mini PC |
| **Web portal** | `http://localhost:8000/portal/login.html` | instructors' browsers |

The UIs are plain HTML, CSS and JavaScript. There is **no build step**: edit a file, refresh the browser.

> **Scanner and OCR are simulated.** Out of the box the feeder and the OCR step are replaced by a simulator, so every screen works without an Arduino. See *Connecting the real scanner* below.

---

## Quick start (any computer)

```bash
python3 -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m backend.seed               # optional demo account: demo / demo-pass-123, kiosk PIN 246810
python -m uvicorn backend.main:app --reload
```

Open <http://localhost:8000/portal/login.html> and <http://localhost:8000/kiosk/?dev=1>.
Add `?dev=1` to the kiosk address to get three small test buttons (Jam, Double feed, Empty tray) for trying the alert pop-up.

Run the tests:

```bash
pip install -r requirements-dev.txt && python -m pytest tests          # API tests
cd tests/ui && npm install && npm test                                  # UI click-through (server must be running, see file header)
```

---

## Folder guide

```
smartdoc/
├── frontend/                       Everything the browser loads
│   ├── shared/                     Used by BOTH UIs
│   │   ├── css/tokens.css          Colours (light and dark). Change the look here.
│   │   ├── css/fonts.css           Roboto (self-hosted, works offline)
│   │   ├── css/base.css            Reset and typography
│   │   ├── css/components.css      Buttons, inputs, tables, tags, dialogs, toasts
│   │   ├── js/api.js               The one place that talks to the server
│   │   ├── js/theme.js             Light / dark mode
│   │   ├── js/ui.js                Toasts and confirm dialogs
│   │   ├── js/dom.js               Small helpers (escape text, format dates)
│   │   ├── js/forms.js             Shared form error/busy-state helpers
│   │   ├── img/icons.svg           All icons and the SmartDoc logo
│   │   └── fonts/                  Roboto files
│   └── portal/                     Web portal (one HTML page per screen)
│       ├── login.html  register.html  forgot.html  reset.html
│       │   batches.html  ledgers.html  assistant.html  audit.html  settings.html
│       ├── css/portal.css          Sidebar and page layout
│       ├── css/login.css           Split sign-in layout (sign in / forgot / reset)
│       └── js/
│           ├── layout.js           Sidebar + session check, used by every signed-in page
│           ├── auth-art.js         Illustration shared by the sign-in pages
│           ├── auth-page.js        Common setup for the signed-out pages
│           └── pages/              One script per page (login.js, batches.js, …)
├── backend/                        The server
│   ├── main.py                     App, security headers, serves the two UIs
│   ├── config.py                   All settings (read from environment variables)
│   ├── db.py                       SQLite tables and connection helpers
│   ├── migrations.py               Forward-only migration runner
│   ├── schemas.py                  Request models and public-field serializers
│   ├── sessions.py                 Signed portal/kiosk cookie helpers
│   ├── devmail.py                  Local SMTP catcher for testing reset emails
│   ├── security.py  deps.py        Passwords, tokens, throttling, "who is signed in"
│   ├── routers/
│   │   ├── auth.py  reset.py       Portal sign-up/sign-in and password reset
│   │   ├── account.py              Settings, sections, rosters
│   │   ├── portal/                 Portal API split by feature:
│   │   │   ├── batches.py          Review queue and scan images
│   │   │   ├── records.py          Ledgers, search, CSV/XLSX export
│   │   │   ├── audit.py            Activity log and retention
│   │   │   └── admin.py            Instructor account management
│   │   └── assistant.py            AI assistant endpoint
│   ├── services/
│   │   ├── email.py                Sends reset emails over SMTP (off until SMTP_HOST is set)
│   │   ├── hardware.py             Paper feeder  (SIMULATED, replace for real hardware)
│   │   ├── pipeline.py             OCR / scan processing (SIMULATED)
│   │   ├── pseudonym.py            Local-only FR-16 tokens and cloud payload builder
│   │   ├── cloud_agent.py          FR-17 outbound validation client + strict schema
│   │   ├── nlq.py                  AI assistant question → safe SQL
│   │   ├── retention.py            Deletes old scan images
│   │   └── storage.py              Safe paths under the image directory
│   └── seed.py                     Optional demo data
├── migrations/                     Numbered forward-only schema changes (0001_…, 0002_…, 0003_…)
├── deploy/                         smartdoc.service, Caddyfile
├── tests/                          API tests (pytest) and UI click-through (tests/ui)
├── data/                           Created at run time: database, scan images, secret key
├── requirements.txt  .env.example
```

`smartdoc-kiosk/` is a sibling folder holding the kiosk-only pieces. Keep it next
to `smartdoc/`: the server imports its routers and serves its UI from there.

```text
smartdoc-kiosk/
├── smartdoc_kiosk/backend/routers/   kiosk.py, kiosk_auth.py
├── frontend/kiosk/                  touchscreen UI (index.html, css/, js/)
└── deploy/                          kiosk-launch.sh, kiosk.desktop
```

### Where do I change…?

| I want to change | Edit |
|---|---|
| Colours, light/dark look, button colours | `frontend/shared/css/tokens.css` |
| Font | `frontend/shared/css/fonts.css` and `tokens.css` (`--font`) |
| Logo or any icon | `frontend/shared/img/icons.svg` |
| Kiosk screen text, buttons or layout | `smartdoc-kiosk/frontend/kiosk/js/screens/<screen>.js` and `css/kiosk.css` |
| Kiosk top bar or menu items | `smartdoc-kiosk/frontend/kiosk/js/components/shell.js` |
| Kiosk auto-logout default (15 s) | `smartdoc-kiosk/frontend/kiosk/js/core/idle.js` |
| Assessment names on the kiosk (Quiz 1, …) | `ASSESSMENTS` at the top of `smartdoc-kiosk/frontend/kiosk/js/screens/setup.js` |
| Fault messages | `smartdoc-kiosk/frontend/kiosk/js/components/fault-modal.js` |
| A portal page | `frontend/portal/<page>.html` (structure) and `js/pages/<page>.js` (behaviour) |
| Portal sidebar items | `NAV` in `frontend/portal/js/layout.js` |
| Server settings | `.env` (see `.env.example`) |

---

## Deploying

Assumes Ubuntu/Debian on the Mini PC, the project in `/opt/smartdoc`, the kiosk
folder in `/opt/smartdoc-kiosk`, and a `smartdoc` system user. Run the copy
commands from the folder that contains both `smartdoc/` and `smartdoc-kiosk/`.

1. **Install**
   ```bash
   sudo useradd --system --home /opt/smartdoc smartdoc
   sudo cp -r smartdoc /opt/ && sudo cp -r smartdoc-kiosk /opt/ && cd /opt/smartdoc
   sudo python3 -m venv .venv && sudo .venv/bin/pip install -r requirements.txt
   sudo chown -R smartdoc /opt/smartdoc/data
   ```
2. **Configure** – `sudo cp .env.example /etc/smartdoc.env`, then edit it. At minimum set `COOKIE_SECURE=true` (when using HTTPS) and a `REGISTRATION_CODE`.
3. **Run as a service**
   ```bash
   sudo cp deploy/smartdoc.service /etc/systemd/system/
   sudo systemctl daemon-reload && sudo systemctl enable --now smartdoc
   ```
4. **HTTPS for the portal** – install [Caddy](https://caddyserver.com), put `deploy/Caddyfile` in `/etc/caddy/Caddyfile` (change the name), `sudo systemctl reload caddy`.
5. **Kiosk screen** – log the Mini PC into a desktop session as a limited `kiosk` user, install `chromium` and `unclutter`, then
   ```bash
   mkdir -p ~/.config/autostart && cp /opt/smartdoc-kiosk/deploy/kiosk.desktop ~/.config/autostart/
   ```
   The UI now opens full-screen at boot. If taps land in the wrong place, calibrate the touch panel with `xinput`.
6. **First account** – open the portal, choose *Create account*. The first account becomes the administrator (can change data retention). Back up the `data/` folder regularly.

The kiosk always uses `http://localhost:8000` directly; instructors use the HTTPS address.

---

## Connecting the real scanner

Both simulated services keep a small, fixed interface, so replacing them does not touch any UI code.

* `backend/services/hardware.py` – implement `start`, `status`, `halt`, `resume` with `pyserial` (see the docstring at the top for the exact return values and fault codes: `PAPER_JAM_ERROR`, `MULTI_FEED_DETECTED`, `TRAY_EMPTY`). Resume must only succeed when both sensors read clear.
* `backend/services/pipeline.py` – implement `process_page(batch_id, sequence_index)` with OpenCV + PaddleOCR-VL. It must insert a row in `pages` (and in `results` when confidence ≥ `REVIEW_THRESHOLD` and a student matched).
* Set `SIMULATE_HARDWARE=false` once the serial controller is in place; until then starting a scan returns a clear error.

## AI assistant

Without a key, the assistant understands common questions (below/above a score, averages, top N, who has not been scanned). Add `ANTHROPIC_API_KEY` to `.env` to answer free-form questions. Either way every query must pass the same checks before it runs: one `SELECT`, only the four class tables, no comments or functions outside a safe list, and it runs against views that contain only the signed-in instructor's data, in a read-only SQLite connection with a time and row limit.

## Password reset

Instructors who forget their password can get back in three ways. Only the first needs no setup:

1. **Kiosk PIN** (always available). On the sign-in page choose *Forgot password?* → *Use my kiosk PIN*, then enter the username, the 6-digit PIN they already use at the scanner, and a new password.
2. **Emailed link** (needs SMTP). *Forgot password?* → *Email me a link* sends a one-time link that expires after `RESET_TOKEN_MINUTES` (30 by default). Fill in the `SMTP_*` settings to switch it on; without `SMTP_HOST` the option is hidden and the page offers the PIN instead. To try it locally, with no mail account:
   ```bash
   python -m backend.devmail --port 1025 --save data/mailbox   # prints each message and saves a .eml
   ```
   and set `SMTP_HOST=127.0.0.1`, `SMTP_PORT=1025`, `SMTP_STARTTLS=false` in `.env`.
3. **Administrator**. An administrator opens *Account settings* → *Instructor accounts* and issues a temporary password for a locked-out colleague, who changes it after signing in.

## Security notes

* Passwords and PINs are stored as Argon2 hashes. Sessions are signed, HttpOnly, SameSite cookies; the kiosk and portal use separate sessions.
* A password can be reset three ways (kiosk PIN, emailed one-time link, administrator). Only the SHA-256 hash of an emailed token is stored, each link works once and expires, and every reset is written to the audit log. Asking for an emailed link never reveals whether an account exists.
* Sign-in is locked for `LOCKOUT_SECONDS` after `MAX_LOGIN_FAILURES` wrong attempts.
* Every state-changing request needs the `X-SmartDoc` header (CSRF protection) and the server sends a strict Content-Security-Policy. Keep scripts in `.js` files and avoid inline `onclick=` attributes.
* A PIN identifies the instructor on the kiosk, so each PIN must be unique. Registration tells a person if their chosen PIN is already taken; set `REGISTRATION_CODE` so only staff can create accounts.
* Raw scan images are deleted after `RETENTION_DAYS` (daily job and *Purge now*); scores are kept. Every scan, review, export, AI question and purge is written to the audit log.
