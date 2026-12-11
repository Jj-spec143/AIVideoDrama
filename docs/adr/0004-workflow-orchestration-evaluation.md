# ADR-0004: Durable workflow orchestration evaluation

- **Status:** Proposed — M0.3 prototype validated; production adoption gated on operational readiness
- **Date:** 2026-12-11
- **Decision owners:** Project maintainers

## Context

The story-generation service can produce a series bible, season arc plan, episode outlines, and scripts, but it is currently an in-process service. It is not connected to a durable worker, job record, or API command. A process restart would therefore lose in-flight orchestration state.

The roadmap requires a sample workflow with child activities that survives worker restart, retries transient failures, prevents duplicate persisted output, can be queried and cancelled, and has documented operational trade-offs. The technical specification identifies Temporal as a candidate, not an approved dependency.

## Options

### Temporal

Advantages:
- Durable workflow history and replay across worker restarts.
- Native workflow timers, signals, queries, cancellation, retries, and child workflows.
- A natural fit for parent-season and child-episode orchestration.
- Keeps long-running workflow state out of ad hoc API process memory.

Costs and risks:
- Requires a Temporal service deployment and operational ownership.
- Adds SDK concepts, workflow determinism constraints, worker lifecycle, and versioning practices.
- Local development and CI need a reproducible Temporal test environment.
- Persisted side effects still require application-level idempotency.

### PostgreSQL-backed task queue

Advantages:
- Reuses the existing PostgreSQL service and SQLAlchemy stack.
- Lower initial infrastructure footprint.
- Straightforward to inspect job rows and integrate with current domain records.

Costs and risks:
- The project must own lease expiry, heartbeats, scheduling, retry backoff, cancellation races, worker recovery, queue fairness, and workflow versioning.
- Parent/child orchestration and long-lived timers become custom application code.
- A home-grown queue can appear simple initially but creates a durable orchestration subsystem to maintain.

### Redis-backed queue

Advantages:
- Familiar worker/queue ecosystem and fast transient coordination.

Costs and risks:
- Adds Redis operations and persistence/HA decisions.
- A basic queue does not by itself provide the workflow history, query, cancellation, and deterministic recovery required by this roadmap.
- Durable behavior still depends on the selected queue framework and configuration.

## Proposed direction

Run the M0.3 spike against Temporal before selecting a production workflow engine. Do not add a custom PostgreSQL or Redis queue as a shortcut, and do not mark Temporal adopted until the acceptance tests and operational review pass.

The spike should implement one parent workflow and at least two child activities using deterministic fixture inputs. Persist activity outputs through an idempotent application-side operation keyed by workflow/activity identity. Exercise worker termination and restart, a transient activity failure, duplicate activity delivery, workflow query, and cancellation. Record local-development and CI setup effort, service resource requirements, observability, deployment/upgrade burden, and developer ergonomics.

If Temporal fails the operational or recovery criteria, compare a maintained PostgreSQL-backed workflow library against the same acceptance suite. Do not compare only enqueue/execute throughput; recovery semantics are mandatory.

## Consequences

- M0.3 remains open until the spike passes all acceptance criteria.
- The existing text-generation service remains provider-neutral and independent of the workflow SDK.
- API handlers should eventually start/query/cancel workflow executions rather than execute season generation inline.
- Activity side effects must be idempotent even when workflow orchestration provides durable execution.
- Provider selection and paid provider integration remain separate decisions.
- The production engine choice must be recorded in a superseding accepted ADR after evidence is collected.

## M0.3 implementation evidence (validated prototype)

The feature branch contains a Temporal parent/child workflow, a worker entrypoint, an idempotent PostgreSQL activity-result operation, and a live integration test against the Temporal CLI development server plus PostgreSQL. CI run [48782698275](https://github.com/Jj-spec143/AIVideoDrama/actions/runs/48782698275) passed Ruff, unit tests, API container build, clean database migrations, and the live integration test. The test verifies parent/child execution, a progress query while an activity is blocked, a transient failure after the database write commits, retry, and one persisted row per workflow/activity key.

Live integration coverage now includes graceful worker shutdown/replacement and abrupt process termination. In the abrupt case, worker 1 commits the activity result and exits via `os._exit` before acknowledging completion; Temporal detects the missed heartbeat, worker 2 retries the activity, and the workflow completes with exactly one persisted result row. Temporal remains a provisional prototype recommendation, not a production adoption decision.

## Operational comparison and provisional recommendation

The live spike confirms that Temporal's parent/child workflows, activity retries, queries, cancellation, idempotent side effects, graceful worker replacement, and abrupt process recovery work with the current FastAPI/PostgreSQL codebase. The comparison below records architectural and operational trade-offs; it is not a production load or high-availability benchmark.

| Criterion | Temporal | PostgreSQL-backed queue | Redis-backed queue |
|---|---|---|---|
| Durable workflow history and replay | Native workflow history and replay | Must be implemented and versioned by this application | Depends on queue framework; not provided by a basic queue |
| Parent/child orchestration, timers, queries, cancellation | Native workflow concepts | Custom state machine, leases, timers, and API semantics | Requires an additional orchestration layer |
| Existing infrastructure reuse | Requires a Temporal service | Reuses PostgreSQL | Adds Redis infrastructure |
| Operational responsibility | Operate/upgrade Temporal service and workers; monitor workflow/task queues | Own leases, heartbeats, retries, stale-job recovery, fairness, and schema evolution | Operate Redis and queue framework; still own workflow-level durability and recovery |
| Fit for 120-episode long-running season jobs | Strong | Possible, but high custom orchestration burden | Possible with a workflow framework, but less direct than Temporal |

**Provisional recommendation:** Continue with Temporal for the season-generation workflow prototype. The workflow's hierarchy, long-running execution, retry, query, cancellation, and worker replacement needs align closely with Temporal's native model. Do not treat this as final production adoption yet. The abrupt-process recovery test now passes in CI: worker 1 commits the activity result and exits via `os._exit` before acknowledging completion; after Temporal detects the missed heartbeat, worker 2 receives the retry, the workflow completes, and PostgreSQL still contains exactly one row for the activity key. Production acceptance still requires documenting and validating persistence/HA, backup/restore, monitoring, upgrade, and worker-versioning procedures. If those operational requirements prove disproportionate, evaluate a maintained PostgreSQL workflow library against the same recovery tests rather than building an ad hoc queue.

CI evidence for abrupt process recovery: push run [48784862973](https://github.com/Jj-spec143/AIVideoDrama/actions/runs/48784862973) and PR run [48784870074](https://github.com/Jj-spec143/AIVideoDrama/actions/runs/48784870074) both pass quality, Docker build, clean PostgreSQL migrations, and the live Temporal integration suite.

## Acceptance checklist

- [x] Parent workflow starts and creates child activities.
- [x] Workflow state survives abrupt worker-process termination and replacement-worker restart.
- [x] Transient activity failure retries according to a documented policy.
- [x] Re-delivered activity does not duplicate persisted output.
- [x] Workflow state and progress can be queried.
- [x] Workflow can be cancelled and cancellation is observable.
- [x] Automated integration tests exercise graceful and abrupt worker recovery plus idempotency.
- [x] Operational comparison and provisional engine recommendation are documented.
