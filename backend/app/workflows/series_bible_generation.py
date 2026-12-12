"""Durable Temporal workflow for generating and persisting a series bible."""

from datetime import timedelta

from temporalio import workflow
from temporalio.common import RetryPolicy

from app.workflows.contracts import (
    PersistedStoryDocument,
    PersistSeriesBibleCommand,
    SeriesBibleGenerationCommand,
    SeriesBibleGenerationResult,
    StoryGenerationProgress,
)

GENERATION_RETRY_POLICY = RetryPolicy(
    initial_interval=timedelta(seconds=5),
    backoff_coefficient=2,
    maximum_interval=timedelta(minutes=1),
    maximum_attempts=3,
)


@workflow.defn
class SeriesBibleGenerationWorkflow:
    """Generate a validated series bible and append its immutable document version."""

    def __init__(self) -> None:
        self._status = "queued"
        self._document_id: str | None = None

    @workflow.query
    def progress(self) -> StoryGenerationProgress:
        return StoryGenerationProgress(
            workflow_id=workflow.info().workflow_id,
            status=self._status,
            document_id=self._document_id,
        )

    @workflow.run
    async def run(
        self,
        command: SeriesBibleGenerationCommand,
    ) -> SeriesBibleGenerationResult:
        if command.version < 1:
            raise ValueError("Story document version must be positive")

        self._status = "generating"
        try:
            payload = await workflow.execute_activity(
                "generate_series_bible",
                command,
                result_type=dict,
                start_to_close_timeout=timedelta(minutes=10),
                retry_policy=GENERATION_RETRY_POLICY,
            )
            self._status = "persisting"
            persisted: PersistedStoryDocument = await workflow.execute_activity(
                "persist_series_bible",
                PersistSeriesBibleCommand(
                    project_id=command.project_id,
                    owner_user_id=command.owner_user_id,
                    version=command.version,
                    payload=payload,
                ),
                result_type=PersistedStoryDocument,
                start_to_close_timeout=timedelta(seconds=30),
                retry_policy=GENERATION_RETRY_POLICY,
            )
            self._document_id = persisted.document_id
            self._status = "completed"
            return SeriesBibleGenerationResult(
                workflow_id=workflow.info().workflow_id,
                document_id=persisted.document_id,
                version=persisted.version,
                content_hash=persisted.content_hash,
            )
        except Exception:
            self._status = "failed"
            raise
