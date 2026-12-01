# ADR-0005: Human review gate for uncertain pages

- **Status:** Accepted
- **Date:** 2026-11-05
- **Implemented:** 2026-11-09 (review/reject gate; seven-field matching and template mapping still pending)
- **Related requirements:** FR-13, FR-18, FR-19, FR-22; O3b, O3c

## Context

The source requires low-confidence or unmatched results to be referred to faculty before they are considered valid. The system must not silently write an uncertain score into the class record. At the same time, requiring manual review for every page would undermine the throughput objective (O3a).

## Options considered

1. **Auto-accept everything above a single OCR confidence threshold.**
   - Fast, but ignores student matching and schema errors.
2. **Manual review for every page.**
   - Safest, but defeats the automation objective and creates unnecessary workload.
3. **Risk-based review gate.**
   - Auto-accept only when all conditions pass; route everything else to review.
4. **Auto-reject everything uncertain.**
   - Avoids bad writes but loses valid papers and forces re-scanning.

## Decision

Adopt a **risk-based review gate**:

A page may be auto-confirmed only when all of the following are true:

- all seven fields are present;
- every field confidence meets the configured threshold;
- the cloud/schema validation returns `pass`;
- Student Number matches exactly one enrolled student;
- the paper classification maps to exactly one template column;
- no duplicate/conflicting result exists under the resolved OQ-12 policy.

Otherwise, create a `review_task` and write no `assessment_result` until the owning faculty member confirms or corrects the page.

## Consequences

### Positive

- Matches FR-18/FR-19 and protects class-record accuracy.
- Keeps high-confidence pages on the fast path for throughput.
- Review actions are auditable and feed the evaluation.

### Negative / risks

- Threshold tuning affects both accuracy and faculty workload.
- Review queue can become a bottleneck if extraction quality is poor.
- Duplicate/conflict handling depends on OQ-12.

### Mitigations

- Measure review rate and review time during the pilot.
- Tune the threshold on the held-out benchmark, not on the evaluation set.
- Show candidate matches and confidence reasons in the review UI.
- Add negative tests proving no result row is created before confirmation.
