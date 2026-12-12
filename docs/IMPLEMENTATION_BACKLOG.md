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

**Progress update (2026-12-11):** Added a first Temporal-backed M0.3 implementation slice on the feature branch: a season parent workflow, per-episode child workflows, activity retry policy, queryable progress, stable child workflow IDs, worker entrypoint, and PostgreSQL activity-result persistence with a unique workflow/activity key and conflict-safe insert. Added Temporal configuration, local development service, and migration 0006. The live integration test runs against a Temporal CLI development server and PostgreSQL in CI. Run [48782698275](https://github.com/Jj-spec143/AIVideoDrama/actions/runs/48782698275) passes Ruff, unit tests, API Docker build, clean migrations, and the live workflow integration test. The integration test verifies parent/child execution, a progress query while an activity is blocked, retry after a committed database write, and exactly one persisted row per workflow/activity key.

**Progress update (2026-12-11):** Added heartbeat-based activity cancellation and live integration coverage for parent/child execution, progress queries, transient retry after a committed database write, duplicate-safe persistence, cancellation, and recovery after a worker instance is shut down and replaced. The restart test stops worker 1 while an activity is in progress, starts worker 2 on the same Temporal service/task queue, and verifies the workflow completes. CI run [48783941551](https://github.com/Jj-spec143/AIVideoDrama/actions/runs/48783941551) passes quality, API container build, clean migrations, and all live Temporal integration tests.

**Progress update (2026-12-11):** Added a subprocess integration test that commits an activity result and then terminates worker 1 abruptly with `os._exit` before it can acknowledge completion. Temporal detects the missed heartbeat, retries the activity on worker 2, and the test verifies the parent workflow completes with exactly one persisted activity-result row. Push run [48784862973](https://github.com/Jj-spec143/AIVideoDrama/actions/runs/48784862973) and PR run [48784870074](https://github.com/Jj-spec143/AIVideoDrama/actions/runs/48784870074) both pass the full quality, Docker, migration, and live integration jobs. ADR-0004 now documents the recovery evidence and provisional Temporal recommendation. Production adoption remains gated on persistence/HA, backup/restore, monitoring, upgrade, and worker-versioning procedures.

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

**Progress update (2026-12-11):** Added `backend/app/services/media_assembly.py`, a manifest-driven FFmpeg worker CLI, and `docs/MEDIA_ASSEMBLY_SPIKE.md`. The assembler normalizes clips, concatenates them, muxes optional audio (or silent audio), validates output streams/dimensions/duration with ffprobe, and only replaces an existing output after validation. Failures during rendering/validation retain the temporary workspace; successful runs clean it. CI generates original synthetic clips/audio at test time and covers missing/corrupt inputs, repeat execution, output metadata/duration, failure cleanup behavior, preservation of an existing valid output, and the CLI. PR run [48791866514](https://github.com/Jj-spec143/AIVideoDrama/actions/runs/48791866514) passes Ruff, all backend tests, API Docker build, clean PostgreSQL migrations, and the live Temporal integration suite.

Acceptance:
- [x] Output duration and stream metadata are validated.
- [x] Missing/corrupt input produces a clear failure.
- [x] Re-running with the same manifest produces a valid output.
- [x] Intermediate files are cleaned only after successful validation; failed validation preserves the workspace and prior output.

### M0.5 — Offline sync spike
**Priority:** P1  
**Deliverable:** One project metadata record can be edited offline and synchronized.

**Progress update (2026-12-12):** Added the server-side sync foundation on `feat/m05-offline-sync-spike`: monotonic project versions, an append-only owner-scoped change feed with resumable integer cursors, idempotent operation IDs, and explicit 409 version-conflict responses. Standard project create/update/archive mutations publish change events. API tests cover replay, idempotency-key misuse, stale-version conflicts, cursor pagination, and owner isolation. A review found and fixed a cross-owner empty-feed cursor leak. Added a native SQLite client outbox with per-account isolation, stable operation IDs, persisted retry metadata, monotonic per-account cursors, duplicate-payload validation, acknowledgement, and restart-persistence tests. The HTTP transport and ordered replay runner acknowledge successes, retain transient failures, and block later same-project edits after a conflict.

**Progress update (2026-12-12):** Backend CI and Flutter CI passed on PR #7 head `c8473ce`, including analysis, tests, and Android, Web, Linux, Windows, macOS, and iOS build jobs. The transport now accepts an injected `AccessTokenProvider`, resolves a fresh access token for each request, and fails closed when the provider returns a missing or blank token. Tests cover token changes between requests and verify unauthenticated requests never reach the API. This is an authentication seam, not a completed sign-in implementation: the identity provider is not selected, and provider-specific refresh, secure token persistence, session restoration, and logout remain unimplemented. Web persistence is still fail-closed. Change-feed application, conflict UI, scheduler, and live authenticated end-to-end flow remain open.

**Progress update (2026-12-12):** Added an authenticated single-project snapshot fetch to the Flutter sync transport, mapped the backend `ProjectRead` response into the owner-scoped local snapshot model, and introduced a distinct not-found exception. Added tests for bearer authorization, snapshot field mapping, 404 handling, and malformed response rejection. This supplies the server snapshot needed by the existing transactional outbox conflict resolver; UI/repository orchestration and end-to-end recovery remain open.

**Progress update (2026-12-12):** Added authenticated pull transport and a change-feed runner. Remote project create/update/archive events are validated and applied to the owner-scoped SQLite cache in a single transaction with the page cursor. Invalid events, missing prerequisite project snapshots, or a concurrent cursor change roll back the whole page; pending local fields are preserved rather than overwritten by remote updates. Added coverage for create/update application, optimistic local-field preservation, and cursor rollback on failed application. Existing SQLite databases are upgraded in place with premise, genre, and status columns.

**Progress update (2026-12-12):** Added `SyncCoordinator` to run one owner-scoped cycle in pull-then-push order. A failed change-feed pull prevents queued writes from being sent; the coordinator exposes idle/syncing/complete/failed state and the last error, rejects overlapping cycles, and validates the owner ID. Tests cover pull-before-push ordering, failed-pull safety, overlap rejection, and invalid owner handling. This is the orchestration layer only: app-session wiring, visible sync controls, automatic connectivity/lifecycle triggers, and durable Web storage remain open.

**Progress update (2026-12-12):** Added the first offline-first project read repository slice. The authenticated project-list transport maps the owner-scoped `GET /api/v1/projects` response into local snapshots; the repository reads the account-scoped SQLite cache, seeds only missing rows from the remote response, and falls back to cached data when the network is unavailable. Existing cached rows are deliberately not overwritten by list refreshes, preserving optimistic local edits until the change feed reconciles them. Repository tests cover cache seeding, offline fallback, stale remote data protection, account isolation, and invalid owner IDs. This is read-path integration only; project creation/edit UI, provider-backed sign-in/session lifecycle, and durable Web storage remain open.

**Progress update (2026-12-12):** Extended `ProjectRepository` with an offline-first project-title update operation. It validates account/project/operation identity and nonblank titles, then delegates to the existing SQLite transaction that updates the cached project and enqueues its idempotent outbox operation atomically. Added repository tests for optimistic local visibility, operation replay, operation-ID payload mismatch, account isolation, and invalid titles. This closes the repository-level title-edit write slice; project creation, editing additional metadata fields, sign-in/session wiring, and UI integration remain open. CI validation is running for the current branch head.

**Progress update (2026-12-12):** Added an injectable Flutter project workspace screen that reads through `ProjectRepository`, supports optimistic offline title edits with UUID operation IDs, exposes manual refresh and pull-before-push sync, reports sync outcomes, and presents the conflict-resolution panel for projects with queued 409 conflicts. The app shell accepts a workspace supplied by the authenticated session layer. This remains an integration seam rather than a fake sign-in: no identity provider or application session bootstrap is configured, so the default app launch remains on the starter screen until that layer supplies an owner-scoped workspace. Real-session end-to-end wiring remains open.

**Validation update (2026-12-12):** The workspace integration and conflict-resolution widget tests, transactional change-feed application tests, Flutter analysis/tests, and supported Flutter platform build jobs passed on PR #7 head `4a26b8d`. The conflict panel now surfaces explicit keep-local/use-server choices, and change-feed pages apply atomically before cursor advancement. M0.5 remains in progress: a configured OIDC provider, secure client token/session lifecycle, app-start session restoration, live authenticated offline-edit-to-sync round trip, and durable Web persistence are still outstanding.

**Identity-provider decision (2026-12-12):** Selected Firebase Authentication on Google's no-cost Spark plan, subject to its published quotas. The initial sign-in methods will be email/password and eligible no-cost federated methods; phone/SMS authentication is excluded to avoid per-message charges. ADR-0003 now records Firebase ID-token verification and the required issuer, audience, and public JWKS settings. The root `.env.example` contains the Firebase JWT verification template. The Firebase project ID `aidrama-98206` has now been supplied and the root `.env.example` contains its concrete OIDC issuer/audience values. Platform app registrations and generated per-platform client configuration are still required before Flutter SDK initialization, secure session restoration, and the live authenticated sync round trip can proceed. Do not add service-account keys or enable Cloud Billing.

**Progress update (2026-12-12):** Added the Web SQLite adapter using `sqflite_common_ffi_web`; the browser database image is persisted in IndexedDB through a shared worker. Added `docs/WEB_OFFLINE_STORAGE.md` and reconciled `docs/OFFLINE_SYNC_SPIKE.md` with the implementation. Flutter CI run [48937216559](https://github.com/Jj-spec143/AIVideoDrama/actions/runs/48937216559) passed analysis, tests, and Android, Web, Linux, Windows, macOS, and iOS build jobs on head `4831a8c`; the follow-up documentation commit does not change application code. A real-browser reload/account-isolation test and the authenticated live sync round trip remain acceptance gates; do not claim M0.5 complete.

Acceptance:
- [x] Local outbox persists through app restart (native SQLite implementation and restart test; Flutter CI passed).
- [x] Replayed server operations are idempotent (implementation and backend API tests; Backend CI passed).
- [x] Version conflict is surfaced without silent overwrite (runner retains conflicts; tested keep-local/use-server resolution UI).
- [x] Server sync cursor resumes across paginated requests (implementation and backend API tests; Backend CI passed).
- [x] Client sync cursor persists and resumes after app restart (native persistence and tests; Flutter CI passed).
- [x] Remote change-feed pages apply atomically to the local project cache before the cursor advances (Flutter tests and passing CI run 48937216559).
- [x] Web SQLite adapter configured to persist its database image in IndexedDB through a shared worker (Web build passes).
- [ ] Verify Web persistence across a real browser reload and verify account isolation in browser storage.
- [ ] Configure Firebase client sign-in, secure session restoration, refresh, and logout; complete a live authenticated offline-edit-to-sync round trip.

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

**Progress update (2026-12-11):** Added provider-neutral OIDC resource-server validation, local user profile synchronization, an authenticated /auth/me endpoint, project owner references, and owner-scoped project create/list/read/update/archive routes. Added owner-scoped season and episode create/read/update endpoints, unique season and episode numbering, a 120-episode numbering limit, and a 180-second default episode target. Tests cover missing authentication, cross-user project isolation, duplicate numbering, invalid episode numbers, and audit event creation for resource mutations. Firebase Authentication has been selected in ADR-0003; the Firebase project and Flutter client sign-in/session integration are not yet configured. See [ADR-0003](adr/0003-oidc-api-authentication.md).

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
