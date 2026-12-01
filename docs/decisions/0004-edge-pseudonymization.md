# ADR-0004: Edge-side tokenization with local mapping

- **Status:** Accepted
- **Date:** 2026-11-05
- **Implemented:** 2026-11-09
- **Related requirements:** FR-16, FR-20, FR-24; NFR-SEC-02, O1

## Context

FR-16 requires student names and numbers to be pseudonymized before cloud transmission, with the re-identification mapping kept local. The cloud validator still needs to reason about a record, and the NLQ model may receive a question containing a student name. Sending raw identifiers in either path would violate NFR-SEC-02.

## Options considered

1. **Send raw identifiers to the cloud.**
   - Simplest integration, but conflicts with RA 10173 and FR-16.
2. **Irreversible hashing only.**
   - Reduces disclosure, but the local system still needs to re-identify for display and template population; a plain hash is also vulnerable to dictionary attacks on student numbers.
3. **Reversible opaque token with a local mapping.**
   - Cloud sees an opaque token; the edge can resolve it for display and writes.
4. **Format-preserving encryption.**
   - Keeps the field shape, but adds key-management complexity and still risks exposing a reversible identifier outside the edge.
5. **Local-only model for all AI.**
   - Avoids egress, but removes the cloud AI agent required by O1 and may reduce quality.

## Decision

Use **random opaque tokens** with a local mapping:

- `student_pseudonyms(student_id, pseudonym_token, created_at, retired_at)` stores the only link.
- Cloud validation receives the token plus non-identifying assessment fields; the student name is replaced, not sent.
- NLQ questions are scanned locally for student names/numbers and any match is replaced with the token before the cloud call.
- Local read-only views resolve the token for query execution; the final displayed answer is re-identified locally.
- The token table is never exported, logged, or sent to the cloud.

## Implementation (2026-11-09)

- `migrations/0001_student_pseudonyms.sql` creates the mapping table with a unique token and a partial unique index for one active token per student.
- `backend/migrations.py` applies numbered migrations once and records them in `schema_migrations`.
- `backend/services/pseudonym.py` provides `get_or_create()`, `resolve()`, and `pseudonymized_payload()`.
- `backend/services/pipeline.py` mints a token for matched roster students only.
- Tests in `tests/test_pseudonym.py` assert that a generated cloud payload contains zero raw names and zero raw student numbers.
- The cloud caller is still pending FR-17; the payload builder is the enforced boundary it must use.

## Consequences

### Positive

- Satisfies FR-16 by construction and gives a concrete payload test (zero raw identifiers).
- Works for both validation and NLQ.
- Tokens can be rotated/retired without changing assessment rows.

### Negative / risks

- The mapping table is sensitive; a local database compromise still exposes identities.
- NLQ redaction adds complexity and can miss unusual identifier formats.
- Token resolution in generated SQL must be implemented carefully.
- Exact technique and retention remain subject to OQ-17/OQ-20.

### Mitigations

- Restrict database file permissions to the service user.
- Test redaction with names, student numbers, and mixed-case variants.
- Use a local view that maps token to student only inside the read-only query connection.
- Keep raw identifiers out of cloud logs, error traces, and evaluation exports.
