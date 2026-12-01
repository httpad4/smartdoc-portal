# ADR-0002: Keep FastAPI + SQLite + vanilla JS

- **Status:** Proposed
- **Date:** 2026-11-05
- **Related requirements:** FR-01–FR-27; O1, O3c

## Context

The repository already contains a working FastAPI + SQLite backend and two plain HTML/CSS/JavaScript UIs (kiosk and portal). The thesis has a six-month timeline, one kiosk, a small team, and a need to demonstrate a reliable end-to-end workflow rather than a large application platform.

The target architecture adds OCR, pseudonymization, cloud validation, template population, and review. Those additions do not require replacing the web stack.

## Options considered

1. **Keep FastAPI + SQLite + vanilla JS.**
   - Fastest path, low operational burden, no frontend build pipeline, existing tests and deployment scripts.
2. **Django + PostgreSQL + React.**
   - Strong admin/ORM and component ecosystem, but a larger rewrite, more dependencies, and a build pipeline the kiosk does not need.
3. **Node.js/TypeScript + PostgreSQL + Next.js.**
   - Strong frontend tooling, but the OCR/ML ecosystem is weaker and the existing Python services would need rewriting.
4. **Desktop application (Electron/Qt).**
   - Good hardware access, but duplicates the browser UI and complicates portal access from faculty browsers.

## Decision

Keep the existing stack:

- **Python 3.12 + FastAPI + Uvicorn** for the local API and orchestration.
- **SQLite in WAL mode** for the local system of record.
- **Plain HTML/CSS/JavaScript** for the kiosk and portal, with no build step.
- Add focused libraries: `openpyxl` for Excel, `sqlglot` for SQL validation, OpenCV/PaddleOCR for OCR, `httpx` for cloud calls, `argon2-cffi`/`PyJWT` for authentication.

## Consequences

### Positive

- Reuses working code, tests, deployment scripts, and UI patterns.
- Small dependency surface; easy to run on a mini PC.
- No frontend toolchain or transpilation step to maintain.
- Python is the natural home for OCR/ML integration.

### Negative / risks

- SQLite has a single-writer model; concurrent OCR/template writes need discipline.
- Vanilla JS requires manual state/UI consistency work.
- No built-in type checking or component framework.
- The stack does not scale to multiple kiosks without changes.

### Mitigations

- Keep writes serialized through the application data layer and transactions short; use WAL.
- Add lint/type checks (`ruff`, `mypy` or `pyright`) and UI smoke tests.
- Keep frontend state small and screen-scoped.
- Document the PostgreSQL migration path if multi-kiosk use is later required.
