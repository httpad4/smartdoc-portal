# ADR-0010: DB-backed validation work queue

- **Status:** Proposed
- **Date:** 2026-11-05
- **Related requirements:** FR-10, FR-13, FR-17, FR-27; NFR-AVAIL-04, NFR-PERF-04; O3a

## Context

Cloud validation is slower and less reliable than local OCR. If each page waits synchronously for the cloud, a slow or unavailable API reduces feed throughput and can stall the kiosk. The system needs to keep accepting pages, retry transient failures, and leave uncertain pages reviewable.

## Options considered

1. **Synchronous cloud call inside the page request.**
   - Simple, but ties feed throughput to cloud latency and failure.
2. **In-process fire-and-forget background task.**
   - Non-blocking, but work can be lost on restart and is hard to observe.
3. **DB-backed work queue.**
   - Durable state in SQLite, restart-safe, observable, no extra service.
4. **External broker (Redis/Celery/RabbitMQ).**
   - Scalable, but adds operational complexity for one kiosk.

## Decision

Use a **DB-backed validation queue**:

- A page enters `validation_pending` after OCR/extraction.
- A bounded background worker claims pending pages, calls the cloud validator, and records each attempt in `validation_runs`.
- Transient failures retry with backoff; permanent failures or low confidence create a `review_task`.
- The feeder loop never waits for the cloud; it only waits for local OCR/storage.
- On restart, pending pages are resumed; idempotency is enforced by page/attempt keys.

## Consequences

### Positive

- Feed throughput is decoupled from cloud latency.
- Work survives process restarts.
- Validation attempts and errors are observable in the database.
- No Redis/Celery dependency.

### Negative / risks

- SQLite write contention between OCR, worker, and portal.
- At-least-once processing requires idempotent validation handling.
- Queue depth can grow during a cloud outage.
- The worker must be monitored.

### Mitigations

- Keep transactions short; use WAL and a single writer process.
- Store `request_hash` and use unique page/attempt keys to deduplicate.
- Surface queue depth and oldest pending age in operational logs.
- Cap retries and route exhausted pages to review.
