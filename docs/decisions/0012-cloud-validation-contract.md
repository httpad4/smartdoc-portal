# ADR-0012: Cloud validation contract and quarantine thresholds

- **Status:** Accepted
- **Date:** 2026-11-09
- **Related requirements:** FR-16, FR-17, FR-19, O1, NFR-SEC-02

## Context

FR-17 requires the cloud agent to validate each extracted record and return a
pass, needs-review, or reject outcome with a reason. FR-19 requires uncertain
records to stay out of the official ledger. FR-16 requires the outbound request
to carry no raw student identity.

The provider is not fixed by the thesis, so the client must not hard-code one
vendor's response shape. The confidence threshold and failure policy also need
to be explicit enough to test.

## Options considered

1. **Trust the model's own outcome only.** Simple, but a model can mark a
   low-confidence record as "pass"; that conflicts with FR-19.
2. **Keep validation local.** No egress risk, but removes the cloud AI agent
   required by O1.
3. **Cloud outcome plus a local confidence gate and quarantine buffer.**
   The cloud supplies validation and confidence; the edge applies its own
   threshold and decides where the row is written.

## Decision

Use option 3:

- The outbound body is built only from `pseudonym.pseudonymized_payload()`.
  `cloud_agent._assert_pseudonymous()` rejects raw identity keys and tokens that
  are not local `psn_` tokens before any HTTP call.
- The default request is OpenAI-compatible chat completions. The response parser
  also accepts Anthropic-style `content[].text` and a direct `output` string.
- The response is parsed into `CloudAssessment` with `extra="forbid"` and
  range-checked fields: score 0–100, confidence 0.0–1.0.
- The edge applies `CLOUD_AGENT_CONFIDENCE_THRESHOLD` (default **0.80**) to both
  score and classification confidence. Low confidence, a classification
  mismatch, `needs_review`, or `reject` sends the record to
  `staging_assessment_buffer`; it does not write `results`.
- Invalid JSON/schema gets one repair retry by default. Transport/HTTP failures
  are not retried in the request thread; they are quarantined so the feeder
  cannot stall.
- Every cloud-enabled processed page gets a `validation_runs` row with outcome,
  reason, model version, and a SHA-256 hash of the pseudonymized request.

## Consequences

### Positive

- The ledger contains only strict passes; uncertain records are reviewable.
- The boundary is testable: tests assert zero raw names/numbers in the outbound
  body and assert staging reasons for each failure mode.
- Changing providers is configuration plus a parser adapter, not a rewrite.
- Request logs use a hash, not the payload.

### Negative / risks

- The staging buffer and validation log have no faculty UI yet.
- The 0.80 threshold is a project decision, not a thesis-mandated number; it
  must be reported in the methodology.
- A live provider run is still required; mocked tests do not prove provider
  behaviour, latency, or retention.
- Cloud outages reduce throughput because affected pages wait for review.
