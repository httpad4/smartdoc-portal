# ADR-0008: Single-node systemd + Caddy deployment

- **Status:** Proposed
- **Date:** 2026-11-05
- **Related requirements:** FR-01, FR-20; NFR-AVAIL-01/02/03; O1, O3a

## Context

The research setting is one kiosk at the BUP Engineering and Technology Department, with faculty accessing a local web portal. The study lasts six months and the team needs a deployment that can be installed, demonstrated, backed up, and recovered without a platform team.

## Options considered

1. **Bare-metal Ubuntu/Debian + systemd + Caddy.**
   - Minimal moving parts, direct hardware access, easy local recovery.
2. **Docker Compose.**
   - Reproducible, but adds container runtime and volume/permission complexity for the serial device.
3. **Kubernetes.**
   - Strong orchestration, far beyond a single-kiosk scope.
4. **Cloud-hosted backend.**
   - Remote access, but adds dependency, latency, and a larger PII boundary; inappropriate for local scanning.

## Decision

Deploy as a **single node**:

- Ubuntu/Debian mini PC.
- `systemd` runs Uvicorn on `127.0.0.1:8000`.
- Caddy terminates TLS on `:443` and reverse-proxies the portal.
- Chromium runs full-screen against `http://localhost:8000/kiosk/`.
- SQLite, images, and templates live under a single `data/` directory.
- Nightly encrypted backups go to a NAS or offline disk; restores are tested.
- Cloud AI is reached only by outbound HTTPS.

## Consequences

### Positive

- Simple to install, demonstrate, and troubleshoot.
- Direct access to the serial feeder.
- No container/network complexity for a single kiosk.
- Easy to back up the entire state.

### Negative / risks

- Single point of failure; no high availability.
- Manual updates and migrations.
- SQLite and local files limit multi-kiosk scaling.
- Hardware failure requires restore on a spare machine.

### Mitigations

- Document a restore runbook and test it before evaluation.
- Keep a spare mini PC or disk image.
- Use `systemd` restart-on-failure and health checks.
- Move to PostgreSQL + shared storage if multiple kiosks are later required.
