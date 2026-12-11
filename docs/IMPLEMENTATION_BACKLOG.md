# AI Drama Studio — Implementation Backlog

> **Status:** Active — project-foundation milestone partially implemented  
> **Version:** 1.0  
> **Parent documents:** [Roadmap](ROADMAP.md) · [Technical Master Specification](TECHNICAL_SPEC.md)

This backlog converts the roadmap and technical specification into ordered, testable work. Items are proposed; they are not claims of completed implementation.

## How to use this backlog

- Work top to bottom within each milestone unless dependencies indicate otherwise.
- Keep pull requests small and independently testable.
- Do not start expensive full-season media generation before the single-episode vertical slice passes.
- Use mock providers in CI. Real provider credentials belong only in protected environments.
- Every ticket should have an owner, estimate, acceptance tests, and dependency links before implementation.
- Revisit estimates after the technical spikes.

## Priority definitions

- **P0 — Foundation blocker:** required for the first vertical slice.
- **P1 — Product-critical:** required for season automation or public beta.
- **P2 — Expansion:** required for full cross-platform/offline product maturity.
- **P3 — Later:** valuable but not necessary for initial release.

---

## Milestone 0 — Technical validation

### M0.1 — Cross-platform framework spike
**Priority:** P0  
**Deliverable:** Minimal Flutter application running on iOS, Android, desktop, and web.

Acceptance:
- Build and launch on each target.
- Demonstrate navigation and responsive layout.
- Demonstrate secure configuration and file selection where supported.
- Record web performance, accessibility, plugin, and desktop limitations.
- Publish findings and recommendation in ADR-0002.

### M0.2 — API and database spike
**Priority:** P0  
**Deliverable:** FastAPI service connected to PostgreSQL.

Acceptance:
- Health and readiness endpoints.
- Database migration runs from clean state.
- Typed request/response validation.
- Automated API and repository tests.

### M0.3 — Workflow engine spike
**Priority:** P0  
**Deliverable:** Durable sample workflow with child activities.

**Progress update (2026-12-11):** Added a first Temporal-backed M0.3 implementation slice on the feature branch: a season parent workflow, per-episode child workflows, activity retry policy, queryable progress, stable child workflow IDs, worker entrypoint, and PostgreSQL activity-result persistence with a unique workflow/activity key and conflict-safe insert. Added Temporal configuration, local development service, and migration 0006. The live integration test runs against a Temporal CLI development server and PostgreSQL in CI. The integration test verifies parent/child execution, a progress query while an activity is blocked, retry after a committed database write, and exactly one persisted row per workflow/activity key.

**Progress update (2026-12-11):** Added heartbeat-based activity cancellation and live integration coverage for parent/child execution, progress queries, transient retry after a committed database write, duplicate-safe persistence, cancellation, and recovery after a worker instance is shut down and replaced. The restart test stops worker 1 while an activity is in progress, starts worker 2 on the same Temporal service/task queue, and verifies the workflow completes.

**Progress update (2026-12-11):** Added a subprocess integration test that commits an activity result and then terminates worker 1 abruptly before it can acknowledge completion. Temporal detects the missed heartbeat, retries the activity on worker 2, and the test verifies the parent workflow completes with exactly one persisted activity-result row. ADR-0004 documents the recovery evidence and provisional Temporal recommendation. Production adoption remains gated on persistence/HA, backup/restore, monitoring, upgrade, and worker-versioning procedures.

Acceptance:
- [x] Workflow survives graceful worker shutdown and replacement.
- [x] Workflow recovers after abrupt worker-process termination and replacement.
- [x] Transient activity failure retries.
- [x] Duplicate activity execution does not duplicate persisted output.
- [x] Workflow can be queried.
- [x] Workflow can be cancelled and cancellation is observable.
- [x] Operational complexity comparison and provisional recommendation are documented.

### M0.4 — Media assembly spike
**Priority:** P0  
**Deliverable:** Manifest-driven FFmpeg worker assembles ordered synthetic fixture clips and audio. Production asset ingestion and worker-queue integration remain separate follow-up work.

**Progress update (2026-12-11):** Added a manifest-driven FFmpeg worker CLI. The assembler normalizes clips, concatenates them, muxes optional audio (or silent audio), validates output streams/dimensions/duration with ffprobe, and only replaces an existing output after validation. CI covers missing/corrupt inputs, repeat execution, output metadata/duration, failure cleanup behavior, preservation of an existing valid output, and the CLI.

Acceptance:
- [x] Output duration and stream metadata are validated.
- [x] Missing/corrupt input produces a clear failure.
- [x] Re-running with the same manifest produces a valid output.
- [x] Intermediate files are cleaned only after successful validation; failed validation preserves the workspace and prior output.

### M0.5 — Offline sync spike
**Priority:** P1  
**Deliverable:** One project metadata record can be edited offline and synchronized.

**Progress update (2026-12-12):** Added the server-side sync foundation on `feat/m05-offline-sync-spike`: monotonic project versions, an append-only owner-scoped change feed with resumable integer cursors, idempotent operation IDs, and explicit 409 version-conflict responses. Standard project create/update/archive mutations publish change events. API tests cover replay, idempotency-key misuse, stale-version conflicts, cursor pagination, and owner isolation. A review found and fixed a cross-owner empty-feed cursor leak. Added a native SQLite client outbox with per-account isolation, stable operation IDs, persisted retry metadata, monotonic per-account cursors, duplicate-payload validation, acknowledgement, and restart-persistence tests. The HTTP transport and ordered replay runner acknowledge successes, retain transient failures, and block later same-project edits after a conflict.

**Progress update (2026-12-12):** Backend CI and Flutter CI now pass on the current PR head, including analysis, tests, and Android, Web, Linux, Windows, macOS, and iOS build jobs. The transport now accepts an injected `AccessTokenProvider`, resolves a fresh access token for each request, and fails closed when the provider returns a missing or blank token. Tests cover token refresh/change between requests and unauthenticated requests never reaching the API. This is an authentication seam, not a completed sign-in implementation: the identity provider is not selected, and provider-specific refresh, secure token persistence, session restoration, and logout remain unimplemented. Web persistence is still fail-closed. Change-feed application, conflict UI, scheduler, and live authenticated end-to-end flow remain open.

Acceptance:
- [x] Local outbox persists through app restart (native SQLite implementation and restart test; Flutter CI passed).
- [x] Replayed server operations are idempotent (implementation and backend API tests; Backend CI passed).
- [ ] Version conflict is surfaced without silent overwrite (runner retains and reports conflicts; user-facing resolution UI remains open).
- [x] Server sync cursor resumes across paginated requests (implementation and backend API tests; Backend CI passed).
- [x] Client sync cursor persists and resumes after app restart (native persistence and tests; Flutter CI passed).

---

## Milestone 1 — Repository and engineering foundation

**Progress update (2026-12-11):** Backend CI passes dependency installation, Ruff lint, pytest, Docker image build, clean PostgreSQL migrations, and live Temporal integration tests. Flutter CI passes analysis and widget tests. M0.2 API/database validation is complete for this foundation slice. M0.1 remains open until manual platform launch, responsive-layout, accessibility, and web-performance checks are documented.

- [x] **P0** Create initial monorepo folder structure from the technical specification.
- [x] **P0** Add development setup instructions and environment variable examples.
- [ ] **P0** Add formatting and static type checks.
- [x] **P0** Add Ruff linting and run it in backend CI.
- [x] **P0** Add CI workflow for backend and Flutter tests.
- [ ] **P0** Add automated security scanning.
- [x] **P0** Add FastAPI application skeleton.
- [x] **P0** Add PostgreSQL connection and Alembic migration tooling; clean-database migration is verified in CI.
- [ ] **P0** Add structured logging and request IDs.
- [x] **P0** Add liveness and database-backed readiness endpoints.
- [x] **P0** Add mock AI provider interface.
