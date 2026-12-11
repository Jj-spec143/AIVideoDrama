"""Temporal parent/child workflow used to validate durable orchestration."""

from datetime import timedelta

from temporalio import workflow
from temporalio.common import RetryPolicy

from app.workflows.contracts import (
    ActivityCommand,
    ActivityResult,
    EpisodeWork,
    SeasonProgress,
    SeasonWork,
    validate_episode_numbers,
)

ACTIVITY_RETRY_POLICY = RetryPolicy(
    initial_interval=timedelta(seconds=1),
    backoff_coefficient=2.0,
    maximum_interval=timedelta(seconds=10),
    maximum_attempts=3,
)


@workflow.defn
class EpisodeGenerationWorkflow:
    """Generate one deterministic episode work item through an activity."""

    @workflow.run
    async def run(self, work: EpisodeWork) -> ActivityResult:
        command = ActivityCommand(
            workflow_id=work.workflow_id,
            activity_key=f"episode:{work.episode_number}:outline",
            payload={"episode_number": work.episode_number},
        )
        return await workflow.execute_activity(
            "persist_episode_outline",
            command,
            result_type=ActivityResult,
            start_to_close_timeout=timedelta(seconds=30),
            heartbeat_timeout=timedelta(seconds=10),
            retry_policy=ACTIVITY_RETRY_POLICY,
        )


@workflow.defn
class SeasonGenerationWorkflow:
    """Fan out episode child workflows and expose queryable progress."""

    def __init__(self) -> None:
        self._completed: list[int] = []
        self._failed: list[int] = []
        self._total = 0

    def _progress_snapshot(self) -> SeasonProgress:
        return SeasonProgress(
            workflow_id=workflow.info().workflow_id,
            total=self._total,
            completed=sorted(self._completed),
            failed=sorted(self._failed),
        )

    @workflow.query
    def progress(self) -> SeasonProgress:
        return self._progress_snapshot()

    @workflow.run
    async def run(self, work: SeasonWork) -> SeasonProgress:
        validate_episode_numbers(work.episode_numbers)

        self._total = len(work.episode_numbers)
        children = []
        for episode_number in work.episode_numbers:
            child_id = f"{work.workflow_id}-episode-{episode_number}"
            child = await workflow.start_child_workflow(
                EpisodeGenerationWorkflow.run,
                EpisodeWork(episode_number=episode_number, workflow_id=work.workflow_id),
                id=child_id,
            )
            children.append(child)

        for episode_number, child in zip(work.episode_numbers, children, strict=True):
            try:
                await child
                self._completed.append(episode_number)
            except Exception:
                self._failed.append(episode_number)
                raise

        return self._progress_snapshot()
