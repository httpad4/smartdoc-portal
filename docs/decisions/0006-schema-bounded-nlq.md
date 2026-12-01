# ADR-0006: LLM + SQL guard + scoped read-only views

- **Status:** Proposed
- **Date:** 2026-11-05
- **Related requirements:** FR-24, FR-25, FR-26; NFR-SEC-03; O2e, O2f

## Context

Faculty need natural-language questions over their own class records, but the interface must be limited to authorized read operations and pre-calculated aggregations on a specific SQLite schema. Free-form model-generated SQL is too dangerous; fixed templates alone are not natural-language enough.

## Options considered

1. **Execute free-form LLM-generated SQL.**
   - Maximum flexibility, unacceptable write/exfiltration risk.
2. **Fixed intent/template library only.**
   - Safe and predictable, but limited coverage and weaker “natural language” claim.
3. **LLM + SQL validator + scoped read-only views.**
   - Flexible generation, multiple independent safety layers, measurable.
4. **Semantic layer / query DSL.**
   - Safe, but requires a full semantic model and more implementation effort.

## Decision

Use **LLM-generated SQL with a local guard**:

- The cloud model receives only the allowed schema and a pseudonymized question.
- It must return one candidate `SELECT`.
- `sqlglot` parses and re-serializes the statement; only allowlisted tables/functions are accepted; writes, DDL, comments, and stacked statements are rejected.
- Execution uses temporary views scoped to the authenticated faculty member, a read-only connection (`PRAGMA query_only`), an authorizer, a timeout, and a hard row limit.
- The model never receives database rows and never executes SQL.
- A local template fallback handles common questions when the model is unavailable or produces invalid SQL.

## Consequences

### Positive

- Preserves natural-language coverage while keeping execution bounded.
- Defense in depth: parser, allowlist, scoped views, read-only connection, authorizer, timeout, row limit.
- Query text, SQL, latency, and outcome are recorded for O2e/O2f.

### Negative / risks

- The guard and schema summary must be maintained as the schema evolves.
- LLM may generate valid but semantically wrong SQL; accuracy must be measured.
- NLQ question redaction adds a preprocessing step.
- Cloud latency affects O2f.

### Mitigations

- Keep a golden question set with expected answers and negative/unsafe questions.
- Log the generated SQL and checks for review.
- Fail closed: unsupported questions get a clarification, not a fabricated answer.
- Run the guard tests in CI on every schema/allowlist change.
