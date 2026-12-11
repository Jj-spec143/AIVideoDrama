# AI Drama Studio — Technical Master Specification v1.0

> **Status:** Proposed architecture  
> **Version:** 1.0  
> **Date:** 2026-12-11  
> **Repository:** Jj-spec143/AIVideoDrama  
> **Parent:** [Product & Engineering Roadmap](ROADMAP.md)

This specification defines the proposed architecture, engineering boundaries, data model, API surface, AI provider contracts, workflow orchestration, offline behavior, security controls, delivery strategy, and acceptance criteria.

It is a design baseline, not evidence that any component has been implemented. Technology choices marked proposed must pass the validation gates below before becoming irreversible commitments.

## 1. Product and system scope

### 1.1 Product outcome

AI Drama Studio enables a user to:

1. Create a drama project and define its creative brief.
2. Generate a series bible, characters, relationships, and season plan.
3. Generate 120 episode scripts targeting approximately 180 seconds each.
4. Review, revise, and approve scripts independently of video production.
5. Convert an approved script into scenes, shots, and production instructions.
6. Generate or import images, video clips, dialogue, music, and sound effects.
7. Assemble, validate, preview, and export an episode.
8. Start and monitor long-running production workflows.
9. Access supported project workflows on desktop, iOS, Android, and web.
10. Continue supported work offline and synchronize safely when connectivity returns.

### 1.2 First-release non-goals

The first release will not attempt to train a proprietary foundation video model, guarantee perfect character identity from prompts alone, guarantee local video generation on every device, render an entire season in one synchronous request, replace mature nonlinear editing software, publish directly to every social platform, or assume every AI provider supports identical capabilities and commercial rights.

### 1.3 Product invariants

- 120 episodes per season is the default target; episode count remains configurable.
- 180 seconds is the default episode runtime target; tolerance is configurable.
- Script generation and video rendering are separate workflows.
- Every generated artifact has provenance and a version.
- Every long-running task is durable, observable, retryable, and attributable to a project.
- Provider failure must not corrupt approved scripts or completed assets.
- Client applications never contain provider secret keys.
- Offline and cloud capabilities are explicitly distinguished.
- Users retain review and approval control over expensive production steps.

## 2. Proposed technology baseline

| Layer | Proposed technology | Responsibility |
|---|---|---|
| Cross-platform client | Flutter / Dart | Shared UI for iOS, Android, desktop, web |
| API | Python / FastAPI | Authenticated product API |
| Primary database | PostgreSQL | Users, projects, scripts, jobs, metadata |
| Vector retrieval | pgvector, if validated | Story-memory retrieval |
| Workflow orchestration | Temporal candidate | Durable multi-step workflows |
| Cache / transient coordination | Redis, if needed | Caching, rate limits, ephemeral coordination |
| Media object storage | S3-compatible storage | Images, video, audio, exports |
| Media assembly | FFmpeg | Probing, transcoding, muxing, audio, subtitles |
| Local structured storage | SQLite | Offline cache and pending changes |
| Containers | Docker | Reproducible API and worker environments |
| CI | GitHub Actions | Formatting, tests, builds, security checks |

### 2.1 Rationale and validation

**Flutter:** A shared UI codebase is attractive for four targets. Validate web accessibility and performance, desktop windowing and file handling, native plugin maturity, and timeline interaction performance before committing.

**FastAPI:** Python has a strong ecosystem for AI SDKs, media workflows, validation, and orchestration. Keep API handlers thin; expensive work belongs in workers.

**PostgreSQL:** Use relational integrity for project and story structures. Use JSONB for provider-specific metadata only when a stable relational schema is inappropriate.

**Temporal:** Season generation and video production are long-running workflows needing durable retries, timers, child workflows, and recovery. Compare operational cost and developer experience against a simpler queue before adoption.

**FFmpeg:** Use as a deterministic media assembly tool, not as the AI generation engine.

**SQLite:** Enables local project work. It is not the cloud source of truth.

### 2.2 Required technical spikes

- Prove the selected Flutter approach across all four targets.
- Prove desktop file handling and large-media preview.
- Assemble a three-minute test episode reproducibly with FFmpeg.
- Recover a workflow after worker and service restarts.
- Synchronize one local SQLite entity safely with PostgreSQL.
- Verify a candidate media provider's reference-image support, duration limits, and output formats.

Record results in Architecture Decision Records (ADRs).

## 3. System architecture

### 3.1 Logical architecture

~~~text
+---------------------------------------------------------------+
| CLIENTS: Flutter iOS | Android | Desktop | Web                |
| UI / State / Local Cache / Offline Outbox / Media Preview     |
+-------------------------------+-------------------------------+
                                |
                     HTTPS / SSE or WebSocket
                                |
+-------------------------------v-------------------------------+
| API LAYER                                                      |
| Auth | Projects | Scripts | Characters | Assets | Jobs        |
| Validation | Authorization | Usage | Notifications             |
+-------------------------------+-------------------------------+
                                |
+-------------------------------v-------------------------------+
| APPLICATION / DOMAIN SERVICES                                  |
| Project | Story | Script | Continuity | Production Planner    |
| Asset | Cost Estimator | Sync | Export                         |
+-------------------------------+-------------------------------+
                                |
+-------------------------------v-------------------------------+
| DURABLE WORKFLOW ENGINE                                        |
| Season | Episode | Scene | Provider Calls | Retries | Recovery |
+-------------------------------+-------------------------------+
                                |
+-------------------------------v-------------------------------+
| WORKERS                                                        |
| LLM | Image | Video | Speech | Music | Lip Sync | FFmpeg       |
| Validation | Thumbnail | Transcode | Archive                   |
+-------------------------------+-------------------------------+
                                |
+-------------------------------v-------------------------------+
| DATA SERVICES                                                  |
| PostgreSQL | Object Storage | Optional Vector Index | Cache    |
| Local SQLite per device | Provider / Model Registry            |
+---------------------------------------------------------------+
~~~

### 3.2 Service boundaries

Start with a **modular monolith** for the API and domain services, plus independently scalable worker processes. Do not split every domain into microservices at the beginning.

Modules:

- identity: users, sessions, devices, permissions.
- projects: projects, seasons, episodes, memberships.
- story: series bibles, characters, relationships, arcs, story events.
- scripts: script documents, versions, scene breakdowns, validation.
- production: production plans, shot lists, approvals.
- providers: provider registry, adapters, capabilities, credential references.
- workflows: durable job definitions and lifecycle.
- assets: metadata, storage references, versions, access control.
- rendering: timeline, media assembly, export profiles.
- sync: device cursors, change log, conflict resolution.
- billing_usage: estimates, usage events, quotas.
- observability: structured logs, traces, metrics, audit events.

Each module owns its domain rules and repository interfaces. Modules communicate through explicit service interfaces or domain events.

### 3.3 Trust boundaries

- Clients are untrusted; authenticate and authorize every operation.
- API services validate all input and enforce project membership.
- Workers receive scoped job payloads and retrieve secrets server-side.
- Provider credentials never leave the backend.
- Object storage is private by default; clients receive short-lived authorized URLs.
- Webhooks are authenticated, replay-protected, and idempotent.
- Local data is protected by platform security controls.

## 4. Repository and code organization

Recommended monorepo structure:

~~~text
AIVideoDrama/
├── README.md
├── docs/
│   ├── ROADMAP.md
│   ├── TECHNICAL_SPEC.md
│   ├── IMPLEMENTATION_BACKLOG.md
│   └── adr/
│       ├── 0001-modular-monolith.md
│       ├── 0002-client-framework.md
│       ├── 0003-workflow-orchestration.md
│       └── 0004-offline-sync-model.md
├── apps/
│   └── client/                 # Flutter application
├── services/
│   ├── api/                    # FastAPI application
│   └── worker/                 # Workflow activities and media workers
├── packages/
│   ├── contracts/              # OpenAPI/shared API contracts
│   ├── domain/                 # Shared domain schemas where appropriate
│   └── test-fixtures/
├── infra/
│   ├── docker/
│   ├── compose/
│   ├── terraform/              # Add after cloud selection
│   └── monitoring/
├── scripts/
│   ├── dev/
│   └── maintenance/
├── tests/
│   ├── contract/
│   ├── integration/
│   └── e2e/
└── .github/
    └── workflows/
~~~

### 4.1 Organization rules

- Keep generated code separate from hand-authored code.
- Pin runtime and dependency versions.
- Use environment-specific configuration; never commit secrets.
- Keep migrations in version control.
- Provide local development without paid AI credentials.
- Provide mock provider adapters for automated tests.
- Document lint, format, test, run, migrate, and build commands.
- Use small, properly licensed fixture media.

## 5. Domain model and database design

### 5.1 Entity relationship overview

~~~text
User ----< ProjectMember >---- Project
                                  |
                                  +----< Season ----< Episode
                                  |                       |
                                  |                       +----< ScriptVersion
                                  |                       +----< Scene ----< Shot
                                  |
                                  +----< Character
                                  +----< CharacterRelationship
                                  +----< StoryArc
                                  +----< StoryEvent
                                  +----< Asset
                                  +----< ProductionJob
                                  +----< Approval
                                  +----< DeviceSyncChange
~~~

### 5.2 Core tables

Use stable UUID primary keys unless an external provider requires a separate identifier. Include created_at and updated_at on mutable records. Use soft deletion only where recovery or audit requirements justify it.

| Table | Important fields | Notes |
|---|---|---|
| users | id, email, display_name, status | Identity profile |
| devices | id, user_id, platform, last_seen_at | Registered sync clients |
| projects | id, owner_id, title, description, settings, version | Main workspace |
| project_members | project_id, user_id, role | Project authorization |
| seasons | id, project_id, season_number, episode_target, runtime_target_seconds, status | Season configuration |
| episodes | id, season_id, episode_number, title, target_runtime_seconds, status | Unique season/episode number |
| series_bibles | id, project_id, version, content_json, status | Versioned creative canon |
| characters | id, project_id, name, profile_json, canonical_asset_id, status | Stable identity |
| character_relationships | id, project_id, from_character_id, to_character_id, type, state_json | Character relationships |
| story_arcs | id, season_id, title, episode_start, episode_end, outline_json | Narrative arc |
| story_events | id, project_id, episode_id, event_type, story_time, details_json | Canonical continuity events |
| scripts | id, episode_id, current_version_id | Logical script identity |
| script_versions | id, script_id, version_number, content_json, plain_text, runtime_estimate_seconds, validation_status | Immutable versions |
| scenes | id, script_version_id, scene_number, location, duration_target_seconds, content_json | Scene breakdown |
| shots | id, scene_id, shot_number, duration_target_seconds, direction_json | Production shot |
| assets | id, project_id, asset_type, storage_key, mime_type, size_bytes, checksum, metadata_json | Asset catalog |
| asset_versions | id, asset_id, version_number, storage_key, generation_metadata | Asset revisions |
| provider_configs | id, provider_key, capability, config_json, enabled | No plaintext secrets |
| generation_jobs | id, project_id, episode_id, job_type, status, progress, workflow_id | Durable job projection |
| job_attempts | id, job_id, attempt_number, provider_key, status, error_code, usage_json | Retry history |
| approvals | id, project_id, target_type, target_id, decision, reviewer_id | Human approval gates |
| usage_events | id, project_id, job_id, provider_key, units, estimated_cost, actual_cost | Cost accounting |
| device_sync_state | device_id, project_id, last_server_cursor | Incremental sync |
| sync_changes | id, project_id, entity_type, entity_id, entity_version, operation, payload_json | Ordered change feed |
| audit_events | id, actor_id, project_id, action, target, metadata_json | Accountability |

### 5.3 Data integrity

- Unique season_id + episode_number.
- Unique script_id + version_number.
- Unique asset_id + version_number.
- Foreign keys for owned relationships.
- Check project authorization before resolving object storage keys.
- Approved script versions and generated outputs are immutable; edits create new versions.
- Use optimistic concurrency with a monotonically increasing version or ETag.
- Store timestamps in UTC; represent story-world chronology separately.
- Do not store large binary media in PostgreSQL.
- Index common filters: project, season, episode, status, created time, and job ID.
- Define retention policies for transient provider payloads and logs.

### 5.4 Structured script contract

Scripts are validated structured documents, not only free-form text.

~~~json
{
  "schema_version": "1.0",
  "episode_id": "uuid",
  "title": "The First Secret",
  "target_runtime_seconds": 180,
  "language": "en",
  "scenes": [
    {
      "scene_number": 1,
      "location_id": "uuid",
      "time_of_day": "night",
      "target_duration_seconds": 35,
      "characters": ["character-uuid"],
      "action": "A character enters an empty apartment.",
      "dialogue": [
        {
          "character_id": "character-uuid",
          "text": "I know what happened.",
          "delivery": "quiet, controlled"
        }
      ],
      "production_notes": {
        "mood": "suspenseful",
        "visual_direction": "Close framing, low-key lighting"
      }
    }
  ]
}
~~~

The production schema must use real UUIDs and JSON Schema/Pydantic validation. Example identifiers are illustrative.

## 6. API design

### 6.1 Conventions

- Base path: /api/v1.
- JSON bodies except media uploads.
- UUID resource identifiers.
- UTC ISO-8601 timestamps.
- Cursor pagination for large collections.
- Standard error envelope with stable machine-readable codes.
- Idempotency keys for workflow starts and other non-idempotent operations.
- Optimistic concurrency using If-Match or explicit version.
- Generate OpenAPI from API code and validate it in CI.
- Never expose provider credentials or internal storage credentials.

### 6.2 Error envelope

~~~json
{
  "error": {
    "code": "VERSION_CONFLICT",
    "message": "The resource changed since it was last loaded.",
    "request_id": "request-uuid",
    "details": {
      "current_version": 8
    }
  }
}
~~~

Do not expose stack traces, secrets, provider credentials, or infrastructure details in client-facing errors.

### 6.3 Initial endpoint inventory

| Method | Endpoint | Purpose |
|---|---|---|
| GET | /me | Current user profile |
| GET/POST | /projects | List or create projects |
| GET/PATCH/DELETE | /projects/{projectId} | Read, update, archive/delete |
| GET/POST | /projects/{projectId}/seasons | List or create seasons |
| GET/PATCH | /seasons/{seasonId} | Read or update season |
| GET/POST | /seasons/{seasonId}/episodes | List or create episodes |
| GET/PATCH | /episodes/{episodeId} | Read or update episode metadata |
| POST | /projects/{projectId}/series-bible/generate | Start bible workflow |
| GET/PATCH | /projects/{projectId}/series-bible | Read or revise bible |
| GET/POST | /projects/{projectId}/characters | List or create characters |
| GET/PATCH | /characters/{characterId} | Read or update character |
| POST | /seasons/{seasonId}/season-plan/generate | Start season outline workflow |
| POST | /seasons/{seasonId}/scripts/generate | Start script batch workflow |
| GET | /episodes/{episodeId}/script | Get current script |
| POST | /episodes/{episodeId}/script/versions | Create script revision |
| POST | /script-versions/{versionId}/validate | Validate script |
| POST | /script-versions/{versionId}/production-plan | Create scenes/shots plan |
| POST | /episodes/{episodeId}/production | Start episode production |
| GET | /jobs/{jobId} | Read job state |
| POST | /jobs/{jobId}/cancel | Request cancellation |
| POST | /jobs/{jobId}/retry | Retry eligible failed job |
| GET | /projects/{projectId}/assets | Search project assets |
| POST | /uploads | Create authorized upload session |
| POST | /exports | Start export workflow |
| GET | /sync/changes | Fetch changes after cursor |
| POST | /sync/push | Submit offline changes |
| GET | /providers/capabilities | List enabled capabilities |
| GET | /projects/{projectId}/usage-estimate | Estimate production cost |

Final request/response schemas must be documented in OpenAPI and covered by contract tests.

### 6.4 Realtime updates

Use Server-Sent Events or WebSockets for job progress. The client must always be able to recover state with GET /jobs/{jobId}; realtime events are an optimization, not the source of truth.

## 7. AI provider abstraction

### 7.1 Capability registry

Do not assume every provider supports every capability. Register metadata for:

- Text generation and structured output.
- Image generation and editing.
- Video generation and image-to-video.
- Reference-image conditioning.
- Speech synthesis and voice cloning where permitted.
- Music and sound-effect generation.
- Lip-sync.
- Moderation and safety checks.

For each model, record supported inputs, output formats, duration limits, aspect ratios, resolutions, async behavior, rate limits, pricing metadata, regions, and commercial-use terms.

### 7.2 Adapter contract

Conceptual Python interface:

~~~python
class MediaProvider:
    async def get_capabilities(self) -> ProviderCapabilities:
        ...

    async def submit(self, request: GenerationRequest) -> ProviderJob:
        ...

    async def get_status(self, provider_job_id: str) -> ProviderJobStatus:
        ...

    async def fetch_result(self, provider_job_id: str) -> ProviderResult:
        ...

    async def cancel(self, provider_job_id: str) -> bool:
        ...
~~~

Implement provider adapters behind this boundary. Normalize job state, usage, and output metadata while preserving provider-specific metadata for diagnostics.

### 7.3 Provider selection

Selection should consider:
1. Required capability and input compatibility.
2. User-selected provider/model preferences.
3. Quality profile and reference support.
4. Estimated cost and remaining budget.
5. Latency and queue availability.
6. Region, privacy, and licensing constraints.
7. Provider health and rate limits.

Do not silently switch providers when cost, rights, privacy, or output behavior changes. Make fallback policy configurable and visible.

### 7.4 Generation provenance

For every output, store prompt template ID/version, effective prompt or protected reference, provider/model, parameters, reference asset IDs/versions, seed if supported, provider job ID, timestamps, usage/cost, safety result, and output asset IDs/checksums.

## 8. Season and episode workflow orchestration

### 8.1 Season script workflow

~~~text
Create Season
    |
Generate Series Bible
    |
Validate / Review Bible
    |
Generate Season Arc Plan
    |
Validate Arc Coverage
    |
Generate 120 Episode Outlines
    |
Validate Episode Map
    |
For each episode (bounded concurrency)
    |
Generate Script Draft
    |
Validate Structure and Runtime
    |
Check Story Continuity
    |
Revise if required (bounded attempts)
    |
Save Version / Mark Ready for Review
    |
Season Script Batch Summary
~~~

### 8.2 Workflow requirements

- Use bounded concurrency; never launch unlimited model calls.
- Make activities idempotent where possible.
- Persist workflow input/output references, not huge media blobs.
- Use provider-appropriate timeouts.
- Retry transient failures with exponential backoff and jitter.
- Do not retry permanent validation, permission, or policy failures automatically.
- Track per-episode completion independently.
- Permit pause, resume, cancel, and partial completion.
- Regenerate one episode without invalidating the entire season.
- Preserve approved versions; require explicit replacement or approval.
- Version workflow definitions so running jobs remain compatible with deployed code.

### 8.3 Job state model

~~~text
PENDING -> QUEUED -> RUNNING -> SUCCEEDED
                         |  \
                         |   -> WAITING_FOR_REVIEW
                         |
                         -> RETRY_WAIT -> QUEUED
                         |
                         -> FAILED
                         |
                         -> CANCEL_REQUESTED -> CANCELLED
~~~

The job projection in the database reflects workflow state. State transitions are validated centrally and written with timestamps and attempt history.

### 8.4 Episode production workflow

1. Verify the script version is approved.
2. Generate or load production breakdown.
3. Resolve character and location references.
4. Estimate provider costs and expected output.
5. Obtain user approval when required by budget policy.
6. Generate storyboard references.
7. Generate shot media with bounded concurrency.
8. Generate dialogue and other audio.
9. Validate each output.
10. Regenerate failed or rejected shots within configured limits.
11. Assemble the timeline.
12. Mix audio and synchronize subtitles.
13. Run technical QA.
14. Present review preview.
15. Export approved output.
16. Archive provenance and final manifest.

### 8.5 Cost controls

- Estimate work units and cost by capability/provider before batch start.
- Show a range when pricing or duration is variable.
- Require explicit approval above configurable thresholds.
- Support episode and season budgets.
- Pause when hard budget limits are reached.
- Record estimated versus actual usage.
- Do not promise exact cost until provider pricing and output constraints are verified.

## 9. Story intelligence and continuity

### 9.1 Canonical sources

Use this hierarchy of truth:

1. Approved series bible version.
2. Approved story events and timeline.
3. Approved episode scripts.
4. Approved character and relationship state.
5. Draft model output, which is never canonical until accepted.

A generated draft must not silently overwrite canon.

### 9.2 Memory retrieval

Retrieve relevant context using the current episode outline, prior events involving scene characters, character knowledge at that point, open plot threads, world/location rules, and approved future constraints.

Use relational queries for exact facts and semantic retrieval for relevant narrative passages. Embedding similarity alone must not determine canonical truth.

### 9.3 Validation categories

- Character identity and role consistency.
- Knowledge-state violations.
- Timeline and chronology contradictions.
- Location and travel continuity.
- Relationship-state continuity.
- Repeated or conflicting plot events.
- Unresolved setup/payoff tracking.
- Episode runtime and scene duration.
- Script schema validity.

Continuity reports should provide evidence and severity, not just an opaque score. Human review remains necessary for narrative quality.

## 10. Media pipeline and rendering

### 10.1 Asset lifecycle

~~~text
REQUESTED -> GENERATING -> RECEIVED -> VALIDATING
                                      |
                              VALID / REJECTED
                                      |
                                VERSIONED ASSET
                                      |
                                   TIMELINE
                                      |
                                  RENDERING
                                      |
                                QA / REVIEW
                                      |
                                   EXPORTED
~~~

### 10.2 Episode media manifest

Each export should record episode and script version IDs, production plan version, ordered shot and asset IDs, timeline positions, audio/subtitle references, render profile and tool version, output checksum, codec, resolution, frame rate, duration, and provider provenance references.

### 10.3 Rendering rules

- Probe all inputs before assembly.
- Normalize media to a declared render profile.
- Use deterministic ordering and explicit timeline timestamps.
- Treat missing/corrupt sources as errors, not silent omissions.
- Keep intermediate files until export validation succeeds.
- Verify output duration, streams, codec, and checksum.
- Keep project assets separate from temporary render files.
- Provide preview and final-quality profiles.
- Make cancellation and cleanup safe.

The 180-second target is not a guarantee that providers return exact clip durations. The timeline planner accounts for clip lengths, dialogue, pauses, transitions, and edit handles. Validate final runtime after assembly.

## 11. Cross-platform client architecture

### 11.1 Client layers

- Presentation: screens, widgets, navigation, accessibility.
- Application: state management and user actions.
- Domain: client-side value objects and validation shared with API contracts.
- Data: API clients, local repositories, synchronization.
- Platform: filesystem, secure storage, notifications, media playback, background execution.

### 11.2 Feature modules

Dashboard; project workspace; season and episode manager; series bible and character studio; script editor; storyboard viewer; production queue; asset library; video preview/review; export manager; offline center; account and settings.

### 11.3 Platform expectations

**Desktop:** Large media preview, editing workspace, keyboard shortcuts, drag/drop where appropriate, local file import/export, optional local worker integration, and clear storage/GPU reporting.

**iOS and Android:** Touch-first project and script workflows, previews, approvals, notifications within OS limits, offline editing of supported data, and no assumption of unrestricted background rendering.

**Web:** Responsive project and writing workflows, browser-compatible media preview/upload, no dependency on native filesystem or unrestricted background execution, and clear messaging for desktop-only features.

## 12. Offline data and synchronization

### 12.1 Offline support levels

| Level | Supported behavior |
|---|---|
| Offline Basic | Read cached projects, edit supported metadata/scripts, view downloaded assets |
| Offline AI | Run compatible downloaded local text/image models on supported hardware |
| Offline Production | Assemble existing assets locally where platform and hardware support it |

Cloud-only providers cannot be used offline. Queued jobs must not appear to be running until submitted to a reachable service.

### 12.2 Local data

Each offline-capable client stores cached project entities, entity version and last server revision, local pending operations/outbox, last successful server cursor, asset metadata/download references, and sync error/conflict state.

Use SQLite with migrations and transactions. Protect local database files and cached assets with platform-appropriate security controls.

### 12.3 Sync protocol

1. Client requests changes after its last server cursor.
2. Server returns ordered changes and a new cursor.
3. Client applies changes transactionally.
4. Client submits queued operations with stable operation IDs and base entity versions.
5. Server validates authorization and versions.
6. Server accepts, rejects, or flags conflicts.
7. Client records acknowledgements and updates local state.

### 12.4 Conflict policy

- Immutable script versions: create a new version; never overwrite history.
- Concurrent edits to the same script: preserve both drafts and require explicit resolution or merge.
- Independent metadata fields: field-level merge only when semantics are safe.
- Character canon and approved story events: require review if concurrent changes alter canon.
- Asset binaries: use immutable versions; never overwrite by filename.
- Deletes: use tombstones until relevant devices acknowledge or retention expires.

Do not use last-write-wins for creative content; it can silently destroy user work.

### 12.5 Sync acceptance tests

Test two devices editing different fields offline, two devices editing the same script, extended offline periods, duplicate sync requests, network failure during upload/acknowledgement, revoked project access, edits to deleted items, and device restore from an old cursor.

## 13. Security, privacy, and compliance

### 13.1 Minimum controls

- OIDC/OAuth-compatible authentication or managed identity.
- Short-lived access tokens and secure refresh-token rotation.
- Server-side authorization on every project and asset operation.
- Role-based project permissions.
- TLS for all network traffic.
- Encryption at rest for databases, object storage, and backups.
- Secret manager for provider credentials.
- Short-lived signed media URLs.
- Input validation, rate limits, and abuse protection.
- Audit records for sensitive actions.
- Dependency and container vulnerability scanning.
- Backup restore drills.
- Account export and deletion workflows.

### 13.2 AI-specific safeguards

- Validate user-provided content and model outputs.
- Apply provider and product safety policies.
- Track consent and rights for likeness/voice assets.
- Require appropriate rights and consent for voice cloning or realistic likeness workflows.
- Track source and licensing metadata for uploaded or generated assets.
- Provide retention and deletion controls.
- Label generated content where required by policy or law.

### 13.3 Privacy defaults

- Private projects and assets by default.
- Do not use private user content for model training without separate informed and lawful opt-in.
- Minimize retained provider payloads.
- Avoid putting sensitive script content in ordinary logs.
- Define regional storage and processing requirements before launch.

## 14. Observability and operations

### 14.1 Required telemetry

**Metrics:** API latency/error rate, workflow duration/completion, queue depth/age, provider error/timeout rate, retries, render duration/failure, cost per project/episode/provider, storage growth, sync lag/conflicts.

**Logs:** Structured JSON, request/correlation IDs, workflow/job IDs, provider/model identifiers, and redaction of secrets and sensitive creative content.

**Tracing:** Trace request through API, workflow, worker, provider call, asset persistence, and render.

### 14.2 Operational runbooks

Create runbooks for provider outage, workflow backlog, failed/stuck render, storage alert, database restore, compromised provider key, sync incident, data deletion request, and release rollback.

## 15. Testing strategy

### 15.1 Test layers

- Unit tests for domain rules and validators.
- API tests for authorization, schemas, and errors.
- Contract tests for provider adapters and client/server schemas.
- Integration tests for database, object storage, workflow engine, and workers.
- Workflow tests with deterministic fake providers.
- Media tests using small, licensed fixture clips.
- Client widget and state tests.
- End-to-end tests for the vertical slice.
- Offline and synchronization tests.
- Load, security, accessibility, and recovery tests.

### 15.2 Required scenarios

1. Generate a series bible with a mock text provider.
2. Generate 120 outlines with bounded concurrency.
3. Generate and validate one episode script.
4. Retry a transient provider failure without duplicate output.
5. Resume a workflow after worker restart.
6. Cancel a workflow and verify no new child tasks start.
7. Reject an invalid script structure.
8. Detect a deliberately injected continuity contradiction.
9. Assemble a test episode with known input durations.
10. Reject corrupt or missing media.
11. Prevent one user accessing another user's project.
12. Synchronize offline changes without data loss.
13. Enforce budget limits before expensive work.
14. Recover from object storage and provider outages.

### 15.3 Release quality gates

A release cannot pass if critical authorization tests fail, migrations cannot run from a clean environment, workflow recovery fails, media validation fails, offline sync silently drops changes, secrets are present in source/build artifacts, or core accessibility checks fail.

## 16. Deployment and environments

### 16.1 Environments

- **Local:** Docker Compose for API, database, workflow engine, and mock providers.
- **Development:** Shared integration environment.
- **Staging:** Production-like environment with test provider accounts and synthetic data.
- **Production:** Hardened environment with backups, monitoring, access controls, and cost alerts.

### 16.2 Deployment principles

- Use infrastructure as code after selecting the cloud provider.
- Scale API and workers independently.
- Use private networking for databases and internal services.
- Store media in object storage, not application containers.
- Run migrations as a controlled release step.
- Use rolling or blue/green deployment where practical.
- Maintain rollback procedures.
- Do not run destructive migrations without backup and recovery plans.
- Keep development, staging, and production credentials separate.

### 16.3 CI pipeline

On pull requests: format/lint, static types, unit tests, API/schema validation, dependency/security scan, build artifacts, and integration tests against disposable dependencies.

On release: build immutable artifacts, run migration checks, deploy staging, run smoke and end-to-end tests, require release approval, deploy production, verify health, and monitor errors.

## 17. Non-functional requirements

Initial targets are provisional and should be revised after baseline measurements.

| Area | Initial requirement |
|---|---|
| API responsiveness | Typical non-generation reads/writes feel responsive; establish measured p95 targets after prototype |
| Workflow reliability | Recover from worker restart and transient provider failure |
| Data integrity | No silent loss of approved scripts or offline edits |
| Security | Project-level authorization and secret isolation |
| Scalability | Bounded concurrency and independently scalable workers |
| Portability | Provider adapters and storage abstractions reduce unnecessary lock-in |
| Accessibility | Keyboard, screen-reader, contrast, and reduced-motion support |
| Observability | Every request/job traceable by correlation/job ID |
| Cost control | Estimates, budgets, and actual usage visible |
| Media quality | Validate file integrity, duration, streams, and output profile |

Do not claim numeric uptime, latency, or throughput guarantees until the deployed system has measurements and an operational plan.

## 18. Architecture decisions to record

Each ADR should include context, options, decision, consequences, validation evidence, and revisit triggers.

| ADR | Decision | Current position |
|---|---|---|
| 0001 | Modular monolith vs microservices | Start modular monolith plus workers |
| 0002 | Cross-platform client framework | Flutter candidate; prove all targets |
| 0003 | Durable workflow engine | Temporal candidate; compare operational cost |
| 0004 | Offline synchronization | SQLite outbox + server change feed + explicit conflicts |
| 0005 | Media storage | Private S3-compatible object storage |
| 0006 | Story memory | Relational canon plus retrieval; vector search optional |
| 0007 | Provider abstraction | Capability-based adapters |
| 0008 | Rendering | FFmpeg worker pipeline |

## 19. Implementation sequence

### Phase A — Technical validation
- Prove client framework viability.
- Prove API/database foundation.
- Prove durable workflow recovery.
- Prove one provider integration.
- Prove FFmpeg assembly.
- Prove offline sync for one editable entity.

### Phase B — First vertical slice
- Create project and season.
- Generate series bible and outline with mock and real provider adapters.
- Generate one structured script.
- Create a scene/shot plan.
- Generate or import media.
- Assemble, preview, and export one episode.

### Phase C — Season-scale writing
- Generate 120 outlines.
- Generate 120 scripts with bounded concurrency.
- Validate runtime and continuity.
- Add partial retry, pause, resume, and approval.

### Phase D — Production scale
- Expand media generation to all scenes.
- Add cost controls and provider fallbacks.
- Add review and regeneration.
- Add batch season production.

### Phase E — Platform and offline expansion
- Complete desktop, mobile, and web workflows.
- Add local model support by capability.
- Add synchronization and conflict resolution.
- Harden security, accessibility, performance, and deployment.

## 20. Definition of ready for implementation

A feature is ready when it has a user outcome and scope, owner module, request/response or domain contracts, data ownership and migration impact, authorization requirements, failure/retry behavior, offline behavior where applicable, observability requirements, acceptance tests, and cost/provider implications.

## 21. Definition of done

A feature is complete only when code is merged and reviewed, automated tests pass, API/client contracts are updated, migrations and rollback considerations are documented, errors and operational signals are observable, security checks pass, user-facing behavior is documented, cross-platform/offline behavior is tested where relevant, and the feature is deployed to the intended environment.

## 22. Immediate engineering deliverables

1. Add monorepo scaffolding and development instructions.
2. Add ADR templates and initial decision records.
3. Add FastAPI service skeleton and health endpoint.
4. Add PostgreSQL schema/migration baseline.
5. Add provider-neutral interfaces and mock providers.
6. Add workflow orchestration proof of concept.
7. Add Flutter cross-platform proof of concept.
8. Add FFmpeg assembly proof of concept using licensed fixture media.
9. Add SQLite offline outbox and one-entity sync proof of concept.
10. Demonstrate the first end-to-end vertical slice before expanding scope.

**North-star workflow:** Drama brief → approved series bible → 120-episode plan → 120 validated scripts → production plan → AI media → assembled and reviewed episodes → season export.
