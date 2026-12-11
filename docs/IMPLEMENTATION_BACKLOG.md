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

**Progress update (2026-12-11):** Added the first Temporal-backed implementation slice on the M0.3 feature branch: a season parent workflow, per-episode child workflows, an activity retry policy, queryable progress state, stable child workflow IDs, a worker entrypoint, and a PostgreSQL activity-result table with a unique workflow/activity key and conflict-safe insert. Added Temporal SDK configuration and migration 0006. Unit tests cover episode selection and deterministic activity-key construction. Backend CI run [48779495649](https://github.com/Jj-spec143/AIVideoDrama/actions/runs/48779495649) passes Ruff, pytest, API container build, and clean PostgreSQL migrations.

**Known validation gap:** An attempted integration test using Temporal's time-skipping test server stalled in the hosted runner and was removed from the default CI suite rather than leaving a hanging/flaky test. Therefore the workflow definitions and database migration compile and pass the existing quality gates, but parent/child execution, retry behavior, query/cancellation, duplicate delivery, and worker-restart recovery are not yet proven end-to-end. M0.3 remains open. Next: establish a reproducible Temporal dev/test service, then add bounded integration tests for each acceptance criterion before adopting Temporal.


**Progress update (2026-12-11):** Repository inspection confirms this spike is not implemented yet: the backend has no worker package, workflow-engine dependency, durable job model, or workflow service in the current foundation. Added [ADR-0004](adr/0004-workflow-orchestration-evaluation.md) to compare Temporal with a PostgreSQL-backed queue and Redis-backed queue. Temporal remains a candidate only; no engine is adopted. The next code task is a minimal parent/child workflow proof with restart recovery, transient retry, idempotent persisted output, query, and cancellation. M0.3 remains open until those behaviors pass automated integration tests and operational findings are recorded.


Acceptance:
- Workflow survives worker restart.
- Transient activity failure retries.
- Duplicate activity execution does not duplicate persisted output.
- Workflow can be queried and cancelled.
- Operational complexity and recommendation are documented.

### M0.4 — Media assembly spike
**Priority:** P0  
**Deliverable:** FFmpeg worker assembles licensed fixture clips and audio.

Acceptance:
- Output duration and stream metadata are validated.
- Missing/corrupt input produces a clear failure.
- Re-running with the same manifest produces a valid output.
- Intermediate files are cleaned only after successful validation.

### M0.5 — Offline sync spike
**Priority:** P1  
**Deliverable:** One project metadata record can be edited offline and synchronized.

Acceptance:
- Local outbox persists through app restart.
- Replayed operations are idempotent.
- Version conflict is surfaced without silent overwrite.
- Sync cursor resumes after interruption.

---

## Milestone 1 — Repository and engineering foundation

**Progress update (2026-12-11):** The earlier GitHub Actions failures were pre-runner allocation failures (zero steps and no assigned runner). A minimal hosted-runner probe subsequently passed, confirming runner allocation recovered. Backend CI passes dependency installation, Ruff lint, pytest, and Docker image build; a PostgreSQL 16 service job applies all migrations to a clean database and verifies the current revision. Flutter CI passes analysis and widget tests after migrating to the standalone Material/Cupertino packages required by Flutter 3.50. M0.2 API/database validation is complete for this foundation slice. M0.1 remains open until native/web builds and manual platform checks are verified.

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
- [x] **P1** Add Docker Compose PostgreSQL development service (API container orchestration remains future work).
- [ ] **P1** Add ADR template and initial decision records.

**Exit criteria:** A new contributor can start the API and database locally, run migrations, execute tests, and build the client.

## Milestone 2 — Identity and project management

- [x] **P0** Integrate OIDC-compatible bearer-token validation (RS256/JWKS, issuer, audience, and required claims).
- [x] **P0** Implement local user profile provisioning and authenticated profile endpoint.
- [ ] **P0** Complete client sign-in, secure token storage, refresh, and provider logout lifecycle.
- [x] **P0** Implement project create/read/update/archive operations.
- [x] **P0** Implement project ownership and authorization on all current project endpoints.
- [ ] **P0** Implement project membership and shared-project authorization.
- [x] **P0** Implement season create/read/update.
- [x] **P0** Implement episode create/read/update and unique numbering (episode numbers 1–120).
- [x] **P0** Add append-only audit events for project, season, and episode mutations.
- [ ] **P1** Add device registration.
- [ ] **P1** Add project export/delete lifecycle.

**Progress update (2026-12-11):** Added provider-neutral OIDC resource-server validation, local user profile synchronization, an authenticated /auth/me endpoint, project owner references, and owner-scoped project create/list/read/update/archive routes. Added owner-scoped season and episode create/read/update endpoints, unique season and episode numbering, a 120-episode numbering limit, and a 180-second default episode target. Tests cover missing authentication, cross-user project isolation, duplicate numbering, invalid episode numbers, and audit event creation for resource mutations. The identity provider has not yet been selected or configured, and the Flutter client is not yet connected to sign-in or project APIs. See [ADR-0003](adr/0003-oidc-api-authentication.md).

**Exit criteria:** Authorized users can create project, season, and episode records, and cannot access another user's private project.

## Milestone 3 — Story bible and script generation

**Progress update (2026-12-11):** Added versioned Pydantic schemas for series bibles, characters and relationships, season arc plans, season outline batches, episode outlines, script scenes, dialogue, and episode scripts. Added a provider-neutral structured text-generation protocol and deterministic queued-response mock provider. Story documents now have append-only versioned persistence, schema validation, content hashes, and owner-scoped API endpoints. Added a provider-neutral generation service for series-bible generation, season arc planning, bounded-concurrency episode outline generation (default 120 episodes), and episode script generation. Added a configurable runtime estimator and tests for complete arc coverage, bounded concurrency, outline ordering, and runtime estimates. The service is not yet connected to a durable background workflow or an end-to-end API command; persistence orchestration, resumability, progress reporting, continuity retrieval, and a real provider adapter remain open. Latest CI run 48774225122 passed lint, pytest, Docker build, and clean PostgreSQL migration/revision verification.

- [x] **P0** Define versioned series-bible schema.
- [x] **P0** Define character and relationship schemas.
- [x] **P0** Define structured episode-outline schema.
- [x] **P0** Define structured script and scene schemas.
- [x] **P0** Implement provider-neutral text-generation interface.
- [x] **P0** Implement mock text provider for tests.
- [ ] **P0** Implement real text provider adapter after provider selection.
- [ ] **P0** Implement series-bible generation workflow.
- [ ] **P0** Implement season arc planning workflow.
- [ ] **P0** Implement 120-episode outline generation with bounded concurrency.
- [ ] **P0** Implement episode script generation.
- [x] **P0** Implement immutable script versioning.
- [x] **P0** Implement script schema validation.
- [x] **P0** Implement runtime estimation.
- [ ] **P1** Implement continuity retrieval and validation.
- [ ] **P1** Implement targeted episode regeneration.
- [ ] **P1** Implement Markdown and structured script export.

**Exit criteria:** A season workflow can create and save 120 outlines and scripts using mock providers; a selected real provider can then be enabled.

## Milestone 4 — Story continuity and approvals

- [ ] **P1** Define canonical story-event schema.
- [ ] **P1** Implement character knowledge-state tracking.
- [ ] **P1** Implement story chronology.
- [ ] **P1** Implement open plot-thread tracking.
- [ ] **P1** Implement retrieval of relevant canon for an episode.
- [ ] **P1** Implement continuity validation reports with evidence and severity.
- [ ] **P1** Implement review/approval states for bible, outline, and scripts.
- [ ] **P1** Ensure drafts cannot silently replace approved canon.

**Exit criteria:** Deliberately injected timeline, knowledge, and relationship contradictions are detected and surfaced for review.

## Milestone 5 — Production planning and asset library

- [ ] **P0** Define scene and shot schemas.
- [ ] **P0** Implement script-to-scene breakdown.
- [ ] **P0** Implement shot list and production instructions.
- [ ] **P0** Implement character reference asset association.
- [ ] **P0** Implement private object-storage integration.
- [ ] **P0** Implement upload sessions and signed access.
- [ ] **P0** Implement asset metadata, checksums, and versioning.
- [ ] **P1** Implement storyboard image generation adapter.
- [ ] **P1** Implement storyboard review and approval.
- [ ] **P1** Implement asset search and reuse.

**Exit criteria:** An approved script produces a versioned scene/shot plan and all references are traceable to project assets.

## Milestone 6 — AI media generation

- [ ] **P0** Define media provider capability registry.
- [ ] **P0** Implement image generation adapter.
- [ ] **P0** Implement video generation adapter.
- [ ] **P0** Implement speech/voice adapter.
- [ ] **P1** Evaluate and integrate lip-sync capability.
- [ ] **P1** Evaluate music and sound-effect generation.
- [ ] **P0** Implement provider job polling/webhook handling.
- [ ] **P0** Implement retries, timeouts, and provider rate limits.
- [ ] **P0** Persist prompt and generation provenance.
- [ ] **P1** Implement provider health and fallback policies.
- [ ] **P1** Implement cost estimates and hard budget limits.
- [ ] **P1** Implement review and selective regeneration.

**Exit criteria:** A scene can generate or import required media, preserve provenance, and recover from a transient provider failure.

## Milestone 7 — Episode assembly and export

- [ ] **P0** Define episode timeline manifest.
- [ ] **P0** Implement media probing and normalization.
- [ ] **P0** Implement FFmpeg assembly worker.
- [ ] **P0** Implement audio mixing.
- [ ] **P0** Implement subtitle synchronization/rendering.
- [ ] **P0** Implement export profiles.
- [ ] **P0** Implement output integrity and duration checks.
- [ ] **P1** Implement preview-quality renders.
- [ ] **P1** Implement final-quality render queue.
- [ ] **P1** Implement render cancellation and recovery.

**Exit criteria:** One approved script can be converted into a complete, validated episode targeting approximately 180 seconds and exported.

## Milestone 8 — Season-scale automation

- [ ] **P1** Implement parent season workflow and child episode workflows.
- [ ] **P1** Add bounded concurrency and queue priorities.
- [ ] **P1** Add pause, resume, cancel, and partial completion.
- [ ] **P1** Add per-episode job dashboard.
- [ ] **P1** Add retry policy by error category.
- [ ] **P1** Add season and episode budget controls.
- [ ] **P1** Add production summaries and failure reports.
- [ ] **P1** Add idempotency and duplicate-output prevention.
- [ ] **P1** Add human approval gates before expensive generation.

**Exit criteria:** A user can start a season workflow, monitor progress, close the app, return later, and recover correct state without duplicate work.

## Milestone 9 — Cross-platform product experience

- [ ] **P1** Implement shared navigation and state.
- [ ] **P1** Implement dashboard and project workspace.
- [ ] **P1** Implement series bible and character screens.
- [ ] **P1** Implement script editor and episode browser.
- [ ] **P1** Implement storyboard and asset browser.
- [ ] **P1** Implement production queue and job detail screens.
- [ ] **P1** Implement media preview and export workflows.
- [ ] **P1** Implement desktop file handling and shortcuts.
- [ ] **P1** Implement mobile touch layouts and notifications.
- [ ] **P1** Implement responsive web layouts.
- [ ] **P2** Implement advanced desktop timeline editing.

**Exit criteria:** Core project and script workflows pass automated and manual checks on all four target platforms.

## Milestone 10 — Liquid Glass design system

- [ ] **P1** Define design tokens and typography.
- [ ] **P1** Implement glass surface variants and fallbacks.
- [ ] **P1** Implement navigation, buttons, cards, sheets, and dialogs.
- [ ] **P1** Implement production progress and timeline components.
- [ ] **P1** Implement light and dark modes.
- [ ] **P1** Implement reduced-motion behavior.
- [ ] **P1** Test contrast and screen-reader semantics.
- [ ] **P2** Optimize blur and animation on lower-powered devices.

**Exit criteria:** All primary workflows use consistent components and remain readable with visual effects reduced.

## Milestone 11 — Offline and synchronization

- [ ] **P1** Implement SQLite local schema and migrations.
- [ ] **P1** Implement local project cache.
- [ ] **P1** Implement durable local outbox.
- [ ] **P1** Implement server change feed and cursors.
- [ ] **P1** Implement idempotent sync operations.
- [ ] **P1** Implement conflict detection and resolution UI.
- [ ] **P1** Implement asset download and offline availability indicators.
- [ ] **P2** Integrate local text inference on supported desktop hardware.
- [ ] **P2** Evaluate local image inference by platform.
- [ ] **P2** Evaluate local video generation only for validated hardware/model combinations.
- [ ] **P1** Test airplane mode, intermittent connectivity, and app restarts.

**Exit criteria:** Supported offline edits synchronize without silent data loss, and unsupported cloud tasks are clearly queued.

## Milestone 12 — Security, operations, and release

- [ ] **P0** Complete threat model and permission review.
- [ ] **P0** Add secret management and rotation procedures.
- [ ] **P0** Add database and object-storage backups.
- [ ] **P0** Test restore and disaster recovery.
- [ ] **P0** Add monitoring, metrics, tracing, and alerts.
- [ ] **P0** Add dependency and container scanning.
- [ ] **P0** Add load and recovery tests.
- [ ] **P1** Add subscription and usage management if required for launch.
- [ ] **P1** Add localization and accessibility review.
- [ ] **P1** Prepare desktop installers and mobile store submissions.
- [ ] **P1** Prepare production runbooks and user documentation.
- [ ] **P1** Complete release readiness review.

**Exit criteria:** Critical security, data-integrity, recovery, accessibility, and product acceptance tests pass.

---

## First 10 tickets to execute

1. **Create monorepo scaffold** — establish folders, ownership boundaries, and contributor instructions.
2. **Add ADR template and ADR-0001** — document modular monolith decision and revisit criteria.
3. **Build Flutter platform spike** — verify all four target builds.
4. **Build FastAPI skeleton** — health endpoint, configuration, logging, and test setup.
5. **Add PostgreSQL and migrations** — initial schema and clean-database test.
6. **Add provider contracts and mock provider** — deterministic tests without paid API calls.
7. **Build durable workflow spike** — prove restart, retry, cancellation, and idempotency.
8. **Build FFmpeg assembly spike** — assemble licensed fixture media and validate output.
9. **Build local outbox spike** — persist and sync one entity with conflict handling.
10. **Run first vertical-slice demo** — project → structured script → production plan → media → export.

## Backlog maintenance

Every issue created from this backlog should include user outcome, scope/non-goals, dependencies, data/API impact, security/privacy impact, offline behavior, failure/retry behavior, acceptance criteria, automated test plan, estimate, and owner.

Do not mark an item complete because a screen or stub exists. Complete means acceptance criteria pass and behavior is integrated.
