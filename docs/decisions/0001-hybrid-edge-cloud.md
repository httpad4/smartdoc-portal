# ADR-0001: Hybrid edge/cloud processing split

- **Status:** Proposed
- **Date:** 2026-11-05
- **Related requirements:** FR-12, FR-13, FR-16, FR-17, FR-24, FR-25; NFR-SEC-02, NFR-PERF-03

## Context

The thesis requires edge-based OCR, edge-side student pseudonymization, a cloud-hosted AI validation agent, and a cloud-assisted schema-bounded NLQ interface. Sending raw page images or student identities to the cloud would conflict with RA 10173 and FR-16. Sending nothing to the cloud would remove the cloud AI agent required by O1.

The split must also keep the kiosk usable when the cloud is slow or unavailable, and must make response latency measurable for O2f.

## Options considered

1. **All-edge processing.** Run OCR, validation, and NLQ with local models only.
   - Strongest privacy and offline behavior, but requires large models, more compute, and probably lower extraction/NLQ quality.
2. **All-cloud processing.** Send images and extracted data to cloud OCR/validation.
   - Best potential model quality, but raw student data and page images leave the edge, violating FR-16 and NFR-SEC-02.
3. **Hybrid edge/cloud.** Edge handles capture, OCR, extraction, pseudonymization, storage, review, and template writes; cloud handles validation and SQL generation.
   - Keeps identifiers local, uses cloud where it adds value, and has a clear privacy boundary.

## Decision

Adopt the **hybrid edge/cloud** split:

- **Edge:** feeder control, image capture, OCR, seven-field extraction, confidence scoring, pseudonymization, local SQLite, review queue, template population, audit.
- **Cloud:** schema validation of pseudonymized records and conversion of a pseudonymized question into a candidate read-only SQL statement.
- **Local API and edge workers:** the only components allowed to write the database or template; the API and validation worker validate all cloud responses and enforce authorization.

Raw student names, student numbers, page images, and template files never cross the cloud boundary.

## Consequences

### Positive

- Supports FR-16 and NFR-SEC-02 by construction.
- Local scanning, OCR, storage, and review continue if the cloud is unavailable.
- Cloud latency affects validation/NLQ, not the physical feed loop.
- The boundary is testable by intercepting outbound payloads.

### Negative / risks

- Two environments to deploy and monitor.
- Cloud validation can be a throughput bottleneck.
- NLQ quality depends on a cloud model; question text may still contain identifiers unless redacted.
- The exact cloud/edge split and “agentic schema” remain dependent on OQ-05 and OQ-06.

### Mitigations

- Use a DB-backed validation queue so the feeder does not wait on the cloud (ADR-0010).
- Redact identifiers in NLQ questions before egress (ADR-0004).
- Record cloud latency and timeout separately in the evaluation metrics.
- Keep a local template-based NLQ fallback for common questions.
