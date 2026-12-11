"""Durable Temporal workflow for one FFmpeg episode assembly."""

from datetime import timedelta

from temporalio import workflow
from temporalio.common import RetryPolicy

from app.workflows.contracts import (
    EpisodeMediaAssemblyCommand,
    EpisodeMediaAssemblyResult,
)


@workflow.defn
class EpisodeMediaAssemblyWorkflow:
    """Run FFmpeg assembly as a retryable activity on the media worker."""

    @workflow.run
    async def run(
        self,
        command: EpisodeMediaAssemblyCommand,
    ) -> EpisodeMediaAssemblyResult:
        return await workflow.execute_activity(
            "assemble_episode_media",
            command,
            result_type=EpisodeMediaAssemblyResult,
            start_to_close_timeout=timedelta(minutes=30),
            retry_policy=RetryPolicy(
                initial_interval=timedelta(seconds=5),
                backoff_coefficient=2,
                maximum_interval=timedelta(minutes=1),
                maximum_attempts=3,
            ),
        )
