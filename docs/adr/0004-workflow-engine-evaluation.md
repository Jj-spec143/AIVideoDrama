# ADR-0004: Durable workflow engine evaluation

- **Status:** Proposed — conditional recommendation
- **Date:** 2026-12-11
- **Scope:** Backend orchestration for long-running story generation and media-production jobs

## Context

The product must run work that can span minutes or hours, fan out a season into episode-level tasks, report progress, retry transient failures, cancel work, and recover after worker or process restarts. Side effects must remain idempotent when an activity commits but its acknowledgement is lost.

The current M0.3 spike implements a Temporal season workflow with episode child workflows and a PostgreSQL activity-result table. The live CI suite exercises parent/child execution, progress queries, retry after a committed side effect, duplicate-safe persistence, cancellation, graceful worker shutdown, and abrupt worker-process exit followed by a replacement worker.

## Options considered

| Option | Strengths | Trade-offs for this product |
|---|---|---|
| Temporal | Durable workflow history and replay; explicit workflow and activity boundaries; retries, timers, signals/queries, cancellation, child workflows, and worker recovery are first-class. | Requires a Temporal service/cluster, worker deployment and versioning discipline, operational monitoring, and workflow compatibility practices. More infrastructure than a simple queue. |
| PostgreSQL-backed job state machine | Minimal additional infrastructure; application owns schema and semantics; easy to inspect with existing database tooling. | The team must implement leasing, heartbeats, scheduling, retry/backoff, cancellation races, dependency graphs, replay/recovery semantics, and operational tooling. Complex parent/child orchestration becomes custom code. |
| Celery / RQ / Dramatiq with Redis or broker | Familiar task-queue model; broad ecosystem; straightforward for independent background tasks and conventional retries. | Durable multi-step workflow state, long-lived orchestration, deterministic recovery, child workflow semantics, and cancellation/progress require additional patterns or libraries. Broker and result-backend operations add infrastructure. |

## Evaluation against requirements

| Requirement | Temporal | DB state machine | Task queue |
|---|---|---|---|
| Long-running durable orchestration | Native workflow model | Custom implementation | Usually composed from tasks and external state |
| Parent/child episode fan-out | Native child workflows | Custom dependency graph | Application-managed task graph |
| Retry and idempotent side effects | Native retry policy; idempotency remains application responsibility | Custom | Task retries; idempotency remains application responsibility |
| Progress and cancellation | Workflow query/signal/cancel primitives | Custom API and race handling | Usually application-managed |
| Worker restart/process loss | Workflow history resumes with replacement workers | Custom lease/reclaim/replay logic | Broker redelivery plus application recovery state |
| Operational footprint | Highest of the three in a small deployment | Lowest infrastructure, highest custom engineering | Moderate; broker plus workers and result/state backend |
| Best fit | Multi-step durable production pipelines | Small, bounded jobs with simple transitions | Independent background jobs and short task pipelines |

## Decision / recommendation

**Recommend Temporal as the preferred engine for the product's long-running, multi-step generation and production workflows, subject to an operational-readiness gate.** The product's season → episode → scene/shot → media → assembly hierarchy maps directly to durable parent/child orchestration. The spike now demonstrates recovery and idempotent database side effects under the failure cases in the M0.3 acceptance tests.

This is a conditional recommendation, not authorization to roll out a production Temporal cluster or an assertion that the full generation pipeline is implemented. Keep the workflow interfaces provider-neutral and keep side effects idempotent so the choice can be revisited.

## Required before production adoption

1. Run Temporal in a representative staging environment and document deployment topology, persistence/backup, upgrades, namespace/task-queue isolation, and worker scaling.
2. Add metrics, structured logs, tracing, alerting, and operational runbooks for stuck workflows, retry exhaustion, task-queue backlog, and service unavailability.
3. Define workflow versioning and safe worker deployment practices before changing long-lived workflow code.
4. Add load tests for season-scale fan-out and enforce bounded concurrency, provider rate limits, and cost budgets.
5. Review security, retention, and access controls for workflow history and payloads; store large media outside workflow payloads.
6. Reassess operational cost after the first end-to-end script-generation and single-episode media vertical slice.

## Consequences

- Continue the Temporal spike on the feature branch and integrate it incrementally behind provider-neutral generation services.
- Do not put media binaries or large prompts in workflow history; pass durable object references and compact identifiers.
- PostgreSQL remains the source of truth for application records and idempotent business outputs; Temporal owns orchestration state.
- Revisit this decision if the deployment cannot support Temporal operations or if measured workload complexity is materially simpler than the roadmap anticipates.
