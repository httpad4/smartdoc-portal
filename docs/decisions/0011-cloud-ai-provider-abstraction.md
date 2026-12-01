# ADR-0011: Provider-agnostic cloud AI adapter

- **Status:** Proposed
- **Date:** 2026-11-05
- **Related requirements:** FR-17, FR-24, FR-26; NFR-PERF-02, NFR-PERF-03; O2e, O2f

## Context

The architecture needs a cloud model for schema validation and NLQ SQL generation, but the thesis does not require a specific vendor. The evaluation must record which model/version produced a result, and the system should not be locked to one provider if latency, cost, or data-processing terms change.

## Options considered

1. **Hard-code one provider.**
   - Simplest integration, but creates lock-in and makes provider comparisons difficult.
2. **Provider-agnostic adapter.**
   - One internal interface for validation and SQL generation; provider-specific code stays behind the adapter.
3. **Local model only.**
   - Avoids cloud egress, but removes the cloud AI agent required by O1 and may reduce quality.
4. **Multiple providers in production.**
   - Adds failover, but increases testing and prompt-maintenance cost for a single kiosk.

## Decision

Use a **small provider adapter**:

- Internal interfaces: `validate_record(payload)` and `generate_sql(schema, question)`.
- The current baseline uses Anthropic Claude; the adapter may be replaced without changing the review, template, or NLQ guard layers.
- Every validation run and NLQ query records the provider, model identifier, and prompt/version hash for reproducibility.
- No provider receives raw student identifiers; the adapter only receives pseudonymized/non-identifying payloads.
- The local template fallback remains available if the provider is unreachable.

## Consequences

### Positive

- Avoids hard-coding vendor-specific response parsing into the domain logic.
- Makes O2e/O2f evaluation reproducible by recording model/version.
- Allows a provider change if data-processing terms or latency change.

### Negative / risks

- An abstraction layer adds code and contract tests.
- Providers differ in prompt behavior, token limits, and response formats.
- Supporting multiple live providers is still out of scope; only one is active at a time.

### Mitigations

- Keep the adapter surface small (two methods plus a health check).
- Use recorded fixtures for contract tests; do not call the live provider in normal tests.
- Record model/version with every measured result.
- Fail closed to review or a clarification when the provider response is invalid.
