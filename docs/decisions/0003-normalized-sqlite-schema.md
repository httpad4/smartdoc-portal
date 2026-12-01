# ADR-0003: Normalized local SQLite schema

- **Status:** Proposed
- **Date:** 2026-11-05
- **Related requirements:** FR-04, FR-14, FR-18–FR-23; O2a–O2f, O3a, O3b

## Context

The system must trace a paper from feed event to page, extraction, validation, review, and final class-record cell. It must also compute extraction metrics, feed success, throughput, review workload, and query latency. A single “scan result” table or JSON blob would make those queries fragile and would hide ownership and review state.

## Options considered

1. **Single wide table or JSON document per page.**
   - Fast to start, but poor constraints, difficult audit, and repeated/nullable columns for template mappings.
2. **Normalized relational schema in SQLite.**
   - Strong constraints, clear ownership, straightforward evaluation queries, and explicit review/result states.
3. **Document database (MongoDB, etc.).**
   - Flexible documents, but adds an external service and weak relational integrity for faculty/student/template relationships.

## Decision

Use a **normalized relational schema in SQLite**, with:

- Separate entities for programs, blocks, courses, sections, students, enrollments, templates, roster rows, paper columns, sessions, feed events, pages, extractions, field confidences, validation runs, review tasks, results, pseudonyms, NLQ queries, and audit events.
- Foreign keys enabled; WAL mode; UTC ISO-8601 timestamps.
- Explicit unique constraints for natural keys and duplicate prevention.
- Indexes matched to the actual queue, history, matching, and audit query paths.
- No unique constraint on `(session_id, student_id, template_column_id)` until the duplicate-scan policy is resolved (OQ-12).

## Consequences

### Positive

- Referential integrity for faculty ownership, template mapping, and results.
- Evaluation metrics can be computed from events rather than log scraping.
- Review state is explicit and auditable.
- Indexes can be added without changing application semantics.

### Negative / risks

- More tables and joins than a prototype would need.
- Schema migrations become necessary as the template and review models evolve.
- SQLite’s single-writer model still applies.
- Over-indexing can slow down insert-heavy kiosk writes.

### Mitigations

- Keep migrations small and versioned; back up before migration.
- Index only known query paths; use partial indexes for open review tasks.
- Add schema tests and a migration smoke test.
- Revisit the duplicate-scan constraint after OQ-12 is answered.
