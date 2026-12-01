# ADR-0009: Faculty/admin/kiosk-service least privilege

- **Status:** Proposed
- **Date:** 2026-11-05
- **Related requirements:** FR-01, FR-02, FR-03, FR-21; NFR-SEC-01, O3c

## Context

The source requires authorized access and limits each faculty member to their own records. The existing deployment also has an administrator who can manage instructor accounts. The architecture needs a simple role model that does not accidentally give the administrator access to student scores.

## Options considered

1. **Single role for everyone.**
   - Simplest, but violates record isolation and gives administrators unnecessary data access.
2. **Faculty + administrator.**
   - Matches the existing operational need; keeps roles small.
3. **Full RBAC with many custom roles.**
   - Flexible, but over-engineered for one kiosk and a six-month study.
4. **Per-device roles only.**
   - Useful for the kiosk, but does not cover faculty portal access.

## Decision

Use three principals:

- **Faculty:** own sections, templates, sessions, review items, records, and NLQ queries.
- **Administrator:** account administration, operational audit metadata, and operational settings such as retention if retained; **no student scores or class-record content by default**.
- **Kiosk service:** device-scoped, acts only for the currently signed-in faculty member; can control the feeder and write session/page data, but cannot manage accounts or run NLQ.

The cloud AI is an external service principal with no database or filesystem access.

Authorization is enforced server-side on every request; “own” is resolved through `faculty_id` joins, not by trusting a client-supplied ID.

## Consequences

### Positive

- Enforces FR-02 and reduces the blast radius of an administrator account.
- Small, understandable role set.
- Clear separation between the kiosk device and the portal.

### Negative / risks

- Administrator cannot help a faculty member inspect a problematic record; that may be operationally inconvenient.
- A future need for co-teaching or department-level access would require a new role/relationship.
- Kiosk service is a powerful local principal; its session must be short-lived.

### Mitigations

- Add an explicit, audited break-glass procedure if administrators ever need record access.
- Keep kiosk sessions short and bind them to one faculty member/session.
- Add cross-faculty access tests to the API suite.
