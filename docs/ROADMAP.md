# AI Video Drama — Product & Engineering Roadmap

> **Status:** Planning  
> **Document:** Master roadmap v1.0  
> **Repository:** [Jj-spec143/AIVideoDrama](https://github.com/Jj-spec143/AIVideoDrama)

## Product vision

Build a cross-platform AI drama production studio that turns a drama concept into a complete season of short-form episodes. The target production format is **120 episodes per season, approximately 3 minutes per episode** (about 6 hours of finished content per season).

The product will combine long-form story planning, script generation, character and scene continuity, AI media generation, video assembly, project management, and export. It will run on desktop, iOS, Android, and the web, with a hybrid online/offline operating model and a Liquid Glass-inspired visual system.

This is a product and engineering plan, not a claim that the capabilities are already implemented.

## Product goals

1. **AI Drama Video Generator** — turn production-ready scripts into assembled drama episodes.
2. **One-click Season Script Generator** — create and validate a 120-episode season, with each episode targeting approximately 3 minutes.
3. **Cross-platform application** — support desktop, iOS, Android, and web from a shared product foundation.
4. **Liquid Glass-inspired design** — deliver a coherent, premium interface with translucent materials, depth, motion, and accessibility.
5. **Online and offline operation** — support cloud AI and local workflows, with reliable synchronization.
6. **Production-grade foundation** — build the backend, database, orchestration, storage, security, testing, deployment, and operations needed to support the product.

## Product principles

- **Build a working vertical slice first.** Prove the complete path from project creation to one finished three-minute episode before scaling.
- **Separate writing from rendering.** A user must be able to generate, review, revise, and export a season of scripts without generating video.
- **Use provider adapters.** Avoid hard-coupling the product to one AI vendor or model.
- **Treat generation as durable background work.** Long-running jobs must survive app closure, worker restarts, retries, and temporary provider outages.
- **Preserve creative control.** Support previews, approvals, revisions, and per-episode production controls.
- **Make costs visible.** Estimate and track model, storage, and rendering costs before expensive batch operations.
- **Design for graceful degradation.** Offline mode must clearly distinguish features that work locally from cloud-only features.

---

# Goal 1 — AI Drama Video Generator

## Target outcome

A user selects an approved episode script and the system produces a complete, reviewable video with scenes, character performances, dialogue, music, sound effects, subtitles, and export settings.

## Production pipeline

1. **Script interpretation**
   - Parse episode metadata, scene headings, dialogue, action, characters, and locations.
   - Validate required fields and identify missing production information.
2. **Scene and shot planning**
   - Break scenes into shots with target durations.
   - Define shot size, camera angle, camera movement, lighting, composition, and transitions.
   - Keep the total target runtime close to 180 seconds.
3. **Character identity and continuity**
   - Maintain stable character IDs and canonical visual profiles.
   - Store approved reference images, voice profiles, wardrobe, age range, and permitted variations.
   - Track story-state changes such as injuries, costumes, relationships, and time progression.
4. **Storyboard and visual references**
   - Generate storyboard frames and scene reference images.
   - Allow users to approve or regenerate references before expensive video generation.
5. **Media generation**
   - Integrate image, video, voice, music, and sound-effect providers through adapters.
   - Support provider-specific capabilities, limits, aspect ratios, durations, and safety rules.
   - Record model/provider, prompt, seed when available, settings, and output metadata.
6. **Performance and synchronization**
   - Generate character dialogue and narration.
   - Support lip-sync where the selected provider and workflow allow it.
   - Align dialogue, sound effects, music, and subtitles to the edit timeline.
7. **Episode assembly**
   - Assemble generated clips in timeline order.
   - Apply transitions, audio mixing, subtitles, title/end cards, and export presets.
   - Use FFmpeg or an equivalent rendering layer for deterministic media assembly.
8. **Quality assurance**
   - Detect missing or duplicate shots, duration mismatches, silent tracks, subtitle timing problems, corrupt files, and failed generations.
   - Provide human review checkpoints for subjective quality and continuity.
9. **Export and archive**
   - Export configured formats and resolutions.
   - Preserve source assets, edit decisions, and generation metadata for future revisions.

## Character consistency data

Each character should have:
- Stable character ID and display name.
- Narrative role, biography, personality, and relationships.
- Canonical appearance description and approved reference images.
- Voice profile and language/accent settings where supported.
- Wardrobe and appearance variants.
- Timeline-aware state (age, injuries, status, and other story changes).
- Links to scenes and episodes in which the character appears.

Character consistency cannot be guaranteed by text prompts alone. The implementation should combine reference assets, provider-supported reference conditioning, structured continuity data, and review tools.

## Video-generator subgoals

- [ ] Define a provider-neutral media generation interface.
- [ ] Integrate an initial image generation provider.
- [ ] Integrate an initial video generation provider.
- [ ] Integrate an initial speech/voice provider.
- [ ] Evaluate lip-sync and music providers.
- [ ] Define scene, shot, and timeline schemas.
- [ ] Build character identity and reference asset management.
- [ ] Build storyboard generation and approval.
- [ ] Build shot generation, retries, and regeneration.
- [ ] Build audio mixing and subtitle synchronization.
- [ ] Build episode assembly and export.
- [ ] Add automated media validation and human review checkpoints.

**Acceptance criterion:** From an approved script, the system can generate and assemble one complete episode targeting 180 seconds, with all required assets tracked and failed steps recoverable.

---

# Goal 2 — One-Click 120-Episode Script Generator

## Target outcome

One user action starts a managed workflow that creates a series bible, a season-wide story architecture, 120 episode outlines, and 120 production-ready scripts. The user can review and revise the result before video production begins.

“One click” means starting a durable workflow—not sending all 120 scripts in one enormous model request.

## Generation hierarchy

1. **Drama brief**
   - Title, premise, genre, tone, target audience, language, themes, and content boundaries.
2. **Series bible**
   - World rules, locations, main cast, supporting cast, relationships, motivations, and character arcs.
3. **Season architecture**
   - Season premise, beginning/middle/end, major reveals, turning points, escalation, and finale.
4. **Episode map**
   - 120 episode titles, synopses, hooks, conflicts, key developments, and cliffhangers.
5. **Episode scripts**
   - Scene headings, action, dialogue, character cues, emotional beats, and target runtime.
6. **Production breakdown**
   - Characters per scene, locations, props, shot suggestions, sound cues, and visual directions.
7. **Validation and revision**
   - Check continuity, chronology, character knowledge, unresolved plot threads, repeated beats, and approximate runtime.
   - Regenerate or revise only affected sections when possible.

## Season structure

A useful default is twelve story arcs of ten episodes each. This is a starting template, not a fixed creative rule.

| Arc | Episodes | Narrative function |
|---|---:|---|
| 1 | 1–10 | Introductions and inciting incident |
| 2 | 11–20 | Early conflict and stakes |
| 3 | 21–30 | Relationship and character development |
| 4 | 31–40 | First major revelation |
| 5 | 41–50 | Escalation and complications |
| 6 | 51–60 | Midseason turning point |
| 7 | 61–70 | New goals and consequences |
| 8 | 71–80 | Betrayal or major reversal |
| 9 | 81–90 | Confrontation and fallout |
| 10 | 91–100 | Climax preparation |
| 11 | 101–110 | Final conflict |
| 12 | 111–120 | Resolution and season finale |

## Three-minute episode target

- Target runtime: approximately 180 seconds.
- Runtime should be calculated from dialogue, action, pauses, transitions, and scene timing—not a fixed word count alone.
- Support configurable runtime tolerance and pacing profiles.
- Validate script timing before sending an episode to media generation.

## Story memory and continuity

Use structured story state plus retrieval, rather than continually appending the entire season to a prompt.

Track:
- Events and chronology.
- Character knowledge and secrets.
- Relationships and relationship changes.
- Open plot threads and promises.
- Locations, objects, and evidence.
- Character goals and motivations.
- Reveals already shown to the audience.
- Future planned beats that must remain protected.

## Script-generator subgoals

- [ ] Define the drama brief schema.
- [ ] Build series-bible generation.
- [ ] Build character and relationship generation.
- [ ] Build season arc planning.
- [ ] Build 120-episode outline generation.
- [ ] Build episode script generation.
- [ ] Build runtime estimation and validation.
- [ ] Build structured story memory.
- [ ] Build continuity and chronology checks.
- [ ] Build targeted revision and regeneration.
- [ ] Build batch orchestration, progress, pause, and resume.
- [ ] Add script export (Markdown and other formats as needed).

**Acceptance criterion:** One action starts a recoverable workflow that produces 120 saved, reviewable episode scripts with target runtimes and continuity validation.

---

# Goal 3 — Desktop, iOS, Android, and Web

## Target outcome

Users can access the same projects and production state across supported platforms, with interfaces and capabilities appropriate to each device.

## Proposed architecture

Use a shared application core and design system, backed by versioned APIs. Select the cross-platform UI framework after a short technical proof of concept.

**Candidate approach:** Flutter/Dart can provide broad UI reuse across iOS, Android, desktop, and web. Validate web performance, desktop media workflows, platform plugins, accessibility, and native integration before committing. A web-first frontend plus native wrappers is an alternative if browser delivery or advanced desktop editing becomes the dominant requirement.

## Platform responsibilities

| Platform | Primary experience |
|---|---|
| Desktop | Full production workspace, asset management, editing, local model and render integrations |
| iOS | Project and script management, previews, approvals, notifications, supported local workflows |
| Android | Project and script management, previews, approvals, notifications, supported local workflows |
| Web | Browser-based project management, writing, production monitoring, and supported editing |

## Shared modules

- Authentication and account settings.
- Project and season management.
- Script and episode editor.
- Character and story bible management.
- Storyboard and asset browser.
- Production queue and job details.
- Video preview and review.
- Export and download management.
- Device registration and synchronization.
- Notifications and preferences.

## Cross-platform subgoals

- [ ] Complete framework proof of concept on all four targets.
- [ ] Define shared navigation, state, and API client.
- [ ] Implement authentication and session handling.
- [ ] Implement project, season, and episode workflows.
- [ ] Implement script and character workspaces.
- [ ] Implement production monitoring and notifications.
- [ ] Implement file import/export per platform.
- [ ] Add desktop keyboard shortcuts and window behavior.
- [ ] Add mobile touch layouts and lifecycle handling.
- [ ] Add responsive web layouts and browser compatibility.
- [ ] Add cross-device sync and conflict handling.
- [ ] Prepare desktop installers and mobile store releases.

**Acceptance criterion:** A user can sign in on each supported platform and access consistent project data, with platform-specific workflows tested and documented.

---

# Goal 4 — Liquid Glass-Inspired Design System

## Target outcome

Create an original premium visual language inspired by translucent layered materials and depth, while remaining readable, accessible, and performant on every platform.

Liquid Glass is an Apple design language. This product should implement a cross-platform interpretation rather than assume identical native materials or rendering behavior on every OS.

## Design principles

- Translucent surfaces used selectively.
- Layered depth and restrained reflections.
- Background blur with performance fallbacks.
- Clear typography and readable contrast.
- Consistent corner radii, spacing, and elevation.
- Floating navigation where it improves workflow.
- Purposeful motion and transitions.
- Light and dark appearance support.
- Reduced-motion and accessibility support.

## Core screens

1. Home dashboard and recent projects.
2. Drama creation and series setup.
3. Drama workspace and season overview.
4. Script studio and episode editor.
5. Character studio.
6. Storyboard and scene planner.
7. AI production center and job queue.
8. Video preview and editing workspace.
9. Asset library.
10. AI model/provider center.
11. Offline and synchronization center.
12. Settings and administration.

## Design-system subgoals

- [ ] Define color, typography, spacing, and radius tokens.
- [ ] Define glass/material variants and blur fallbacks.
- [ ] Build buttons, fields, cards, dialogs, sheets, and navigation.
- [ ] Build timeline, progress, job status, and media preview components.
- [ ] Define responsive behavior for phone, tablet, desktop, and web.
- [ ] Define light/dark themes.
- [ ] Implement accessibility, contrast, and reduced motion.
- [ ] Benchmark blur and animation performance on lower-powered devices.

**Acceptance criterion:** All primary workflows use a documented, reusable design system and remain usable with effects reduced or disabled.

---

# Goal 5 — Online and Offline Operation

## Target outcome

The application remains useful without a network connection and uses cloud services when available. Cloud-only capabilities must be clearly identified.

## Online capabilities

- Cloud language, image, video, and voice models.
- Remote production workers and rendering.
- Cloud media storage and backup.
- Cross-device synchronization.
- Provider updates and model discovery.
- Centralized monitoring and billing/usage tracking.

## Offline capabilities

- Open and edit locally available projects.
- Read, write, and revise scripts.
- Edit character profiles and story outlines.
- Browse downloaded assets and generated videos.
- Run compatible downloaded language or image models.
- Assemble existing media locally where hardware and codecs permit.
- Queue cloud-dependent work for later.
- Preserve changes until synchronization is available.

Full local video generation is hardware- and model-dependent. Mobile devices should not be assumed capable of producing a complete 120-episode season locally.

## Hybrid architecture

- Local database and project cache.
- Local media and model storage.
- Local inference adapter.
- Cloud API and provider adapters.
- Durable local and remote job queues.
- Synchronization engine.
- Conflict detection and resolution.
- Explicit job ownership and idempotency.
- Retry and recovery after connectivity loss.

## Offline/online subgoals

- [ ] Define offline feature matrix by platform.
- [ ] Implement local database and migrations.
- [ ] Implement local project and asset storage.
- [ ] Implement secure credential handling.
- [ ] Implement local model download and compatibility checks.
- [ ] Integrate an initial local inference runtime.
- [ ] Implement offline script workflows where supported.
- [ ] Implement local media assembly where supported.
- [ ] Implement queued cloud jobs.
- [ ] Implement background synchronization.
- [ ] Implement conflict resolution and user-visible sync status.
- [ ] Test airplane mode, intermittent networks, and interrupted transfers.
- [ ] Add storage quotas, cleanup, and backup controls.

**Acceptance criterion:** Users can edit and save supported project data offline, then synchronize safely when online. Offline AI and rendering capabilities are explicitly tested per device.

---

# Goal 6 — Full Engineering Foundation

## 6.1 Backend and API

- [ ] Establish repository conventions and environments.
- [ ] Design versioned REST APIs (and realtime transport where needed).
- [ ] Implement authentication and authorization.
- [ ] Implement users, projects, seasons, episodes, scripts, scenes, and characters.
- [ ] Implement validation, errors, pagination, and rate limits.
- [ ] Add API documentation and migrations.

## 6.2 Data and storage

Use PostgreSQL for structured application data, object storage for media, and a retrieval/search layer for story memory.

Core entities:
- Users and devices.
- Projects and seasons.
- Episodes and script versions.
- Scenes and shots.
- Characters and relationships.
- Story arcs, events, and memories.
- Assets and asset versions.
- AI providers and model configurations.
- Generation jobs and render jobs.
- Usage records and audit events.

## 6.3 AI orchestration

- [ ] Define provider adapter contracts.
- [ ] Build model/provider registry.
- [ ] Build prompt and structured-output templates.
- [ ] Validate model outputs against schemas.
- [ ] Add provider fallback and health checks.
- [ ] Track token, generation, and cost usage.
- [ ] Add model capability and availability metadata.
- [ ] Add local model adapter.

## 6.4 Durable job system

Every long-running task should record:
- Job ID and idempotency key.
- Project, season, episode, scene, and parent job IDs.
- Task type and dependency state.
- Provider/model and configuration.
- Queue priority and progress.
- Attempt count and retry policy.
- Error details and timestamps.
- Output asset references.

Support pending, queued, running, retrying, completed, failed, and cancelled states. Jobs must be resumable and observable.

## 6.5 Asset management

- [ ] Store images, videos, audio, and documents in object storage.
- [ ] Track metadata, checksums, ownership, and versions.
- [ ] Generate thumbnails and previews.
- [ ] Support search, reuse, and safe deletion.
- [ ] Track provenance and generation settings.
- [ ] Define retention and storage-cost policies.

## 6.6 Rendering

- [ ] Build media probing and validation.
- [ ] Build deterministic timeline assembly.
- [ ] Support audio mixing and subtitle rendering.
- [ ] Define output resolution, frame-rate, and codec presets.
- [ ] Build render workers and queue controls.
- [ ] Support interrupted-render recovery.
- [ ] Validate final file integrity and duration.

## 6.7 Security and privacy

- [ ] Protect secrets and provider API keys.
- [ ] Encrypt data in transit and sensitive data at rest.
- [ ] Enforce project-level authorization.
- [ ] Secure media download links.
- [ ] Add audit logging and abuse controls.
- [ ] Define data retention, export, and deletion.
- [ ] Add backup and disaster recovery procedures.
- [ ] Review licensing, consent, likeness, and copyright safeguards.

## 6.8 Quality and operations

- [ ] Unit, integration, API, and database tests.
- [ ] UI and end-to-end tests on all platforms.
- [ ] Offline and synchronization tests.
- [ ] AI output schema and continuity tests.
- [ ] Media duration, audio, subtitle, and file integrity tests.
- [ ] Load, performance, and security tests.
- [ ] CI/CD for development, staging, and production.
- [ ] Monitoring, structured logs, tracing, and alerting.
- [ ] Admin tools and operational runbooks.
- [ ] User and developer documentation.

## 6.9 Product operations

Additional modules to plan:
- Usage limits and subscription/billing integration.
- Cost estimation and budget controls.
- Notifications and production alerts.
- Analytics and product telemetry with privacy controls.
- Localization.
- Accessibility.
- Admin console.
- Publishing/export workflows.

---

# Development phases and indicative schedule

The following is a planning estimate for a focused, experienced team. It is not a delivery commitment. Provider access, team size, platform constraints, and local model requirements can materially change the schedule.

| Phase | Indicative timing | Main deliverable |
|---|---:|---|
| 1. Foundation | Weeks 1–3 | Architecture, repo setup, database, backend, authentication |
| 2. App skeleton | Weeks 4–6 | Cross-platform shell, navigation, initial design system |
| 3. Script generator | Weeks 7–10 | Series bible, season outline, episode scripts |
| 4. Story intelligence | Weeks 11–13 | Character memory, continuity, validation |
| 5. AI media engine | Weeks 14–18 | Image, video, voice, and provider adapters |
| 6. Episode production | Weeks 19–22 | Scene pipeline, assembly, subtitles, export |
| 7. Season automation | Weeks 23–26 | Batch orchestration, queues, retries, cost controls |
| 8. Offline and sync | Weeks 27–30 | Local data, local models, synchronization |
| 9. Platform completion | Weeks 31–34 | Desktop, iOS, Android, web hardening |
| 10. Release readiness | Weeks 35–38 | Security, performance, QA, deployment, documentation |

Phases may overlap after architecture and interfaces stabilize. A solo developer should expect a longer schedule.

## Release checkpoints

| Checkpoint | Exit condition |
|---|---|
| Alpha 1 | Create a project and generate a structured script |
| Alpha 2 | Generate and assemble one three-minute episode |
| Beta 1 | Generate and validate a full 120-episode script season |
| Beta 2 | Run automated multi-episode media production |
| Beta 3 | Core workflows work on desktop, iOS, Android, and web |
| Beta 4 | Offline editing and safe synchronization work |
| v1.0 | Security, operations, documentation, and release criteria pass |

---

# Definition of done

The product is not complete merely because screens exist. Release acceptance should include:

- 120 episode records and scripts can be generated and exported.
- Each script targets approximately 180 seconds, with configurable tolerance.
- Season continuity checks detect known contradiction classes.
- A script can be converted into a scene/shot plan.
- A complete episode can be assembled from generated or supplied assets.
- Generation jobs survive restarts and support retry/resume.
- Users can inspect estimated and actual production costs.
- Character reference assets and continuity state are preserved.
- Core project workflows work on all four target platforms.
- Offline edits persist and synchronize without silent data loss.
- Accessibility and performance baselines are met.
- Security, backup, monitoring, and recovery procedures are documented.

# Recommended first vertical slice

Do not start by building every screen or attempting to render 120 episodes.

Build this complete, narrow workflow first:

1. Create a drama project.
2. Generate a series bible and a small cast.
3. Generate a 120-episode outline.
4. Generate and validate all 120 scripts.
5. Select Episode 1 and create its scene/shot plan.
6. Generate or import the required visual and audio assets.
7. Assemble a three-minute episode.
8. Preview, revise, export, and reopen the project.

Once this works reliably, expand the media workflow to additional episodes and then add large-scale batch production.

## Key architectural decisions to validate early

1. **AI providers:** Select initial providers based on quality, API availability, licensing, latency, cost, and commercial terms.
2. **Cross-platform UI:** Run a Flutter proof of concept against web, desktop media handling, and native mobile requirements before locking the framework.
3. **Media pipeline:** Validate actual clip-duration limits, reference-image support, voice/lip-sync quality, and export requirements.
4. **Storage and cost:** Estimate the storage and generation budget for a six-hour season before enabling one-click full-season video rendering.
5. **Offline scope:** Define exactly which models and workflows are supported on each device class.

## Immediate next steps

1. Add this roadmap to the repository.
2. Inspect the current repository and document the existing stack (if any).
3. Write the technical master specification: architecture, repository structure, data model, APIs, provider interfaces, job lifecycle, offline sync, and deployment.
4. Create a prioritized implementation backlog with testable issues.
5. Start the foundation and vertical-slice implementation.

---

**North-star workflow:** Drama concept → series bible → 120 episode scripts → scenes and shots → AI-generated media → assembled episodes → season export.
