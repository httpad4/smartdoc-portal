# Architecture Decision Records

Short ADRs for the decisions that shape the SmartDoc Kiosk architecture. Each record uses the same structure: context, options, decision, consequences. The architecture document is [`../ARCHITECTURE.md`](../ARCHITECTURE.md).

| ADR | Title | Status |
|---|---|---|
| [ADR-0001](0001-hybrid-edge-cloud.md) | Hybrid edge/cloud processing split | Proposed |
| [ADR-0002](0002-fastapi-sqlite-vanilla-stack.md) | Keep FastAPI + SQLite + vanilla JS | Proposed |
| [ADR-0003](0003-normalized-sqlite-schema.md) | Normalized local SQLite schema | Proposed |
| [ADR-0004](0004-edge-pseudonymization.md) | Edge-side tokenization with local mapping | Accepted |
| [ADR-0005](0005-human-review-gate.md) | Human review gate for uncertain pages | Accepted |
| [ADR-0006](0006-schema-bounded-nlq.md) | LLM + SQL guard + scoped read-only views | Proposed |
| [ADR-0007](0007-excel-template-population.md) | `openpyxl` cell-mapped population | Proposed |
| [ADR-0008](0008-single-node-deployment.md) | Single-node systemd + Caddy deployment | Proposed |
| [ADR-0009](0009-role-model-least-privilege.md) | Faculty/admin/kiosk-service least privilege | Proposed |
| [ADR-0010](0010-db-backed-validation-queue.md) | DB-backed validation work queue | Proposed |
| [ADR-0011](0011-cloud-ai-provider-abstraction.md) | Provider-agnostic cloud AI adapter | Proposed |
| [ADR-0012](0012-cloud-validation-contract.md) | Cloud validation contract and quarantine thresholds | Accepted |

**Status values:** Proposed, Accepted, Superseded, Rejected. Update the record and this index when a decision is accepted or replaced.
