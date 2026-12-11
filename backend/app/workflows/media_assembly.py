"""Temporal workflow for one deterministic episode media assembly."""

from datetime import timedelta

from temporalio import workflow
from temporalio.common import RetryPolicy

from app.workflows.contracts import MediaAssemblyCommand, MediaAssemblyResult


@workflow.defn
class EpisodeMediaAssemblyWorkflow:
    """Run FFmpeg assembly as a retryable worker activity."""

    @workflow.run
    async def run(self, command: MediaAssemblyCommand) -> MediaAssemblyResult:
        return await workflow.execute_activity(
            "assemble_episode_media",
            command,
            result_type=MediaAssemblyResult,
            start_to_close_timeout=timedelta(minutes=30),
            retry_policy=RetryPolicy(
                initial_interval=timedelta(seconds=5),
                backoff_coefficient=2,
                maximum_interval=timedelta(minutes=1),
                maximum_attempts=3,
            ),
        )
