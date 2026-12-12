"""Durable Temporal workflow for generating and persisting a season arc plan."""

from datetime import timedelta

from temporalio import workflow
from temporalio.common import RetryPolicy

from app.workflows.contracts import (
    PersistSeasonArcPlanCommand,
    PersistedStoryDocument,
    SeasonArcGenerationCommand,
    SeasonArcGenerationProgress,
    SeasonArcGenerationResult,
)

SEASON_ARC_RETRY_POLICY = RetryPolicy(
    initial_interval=timedelta(seconds=5),
    backoff_coefficient=2,
    maximum_interval=timedelta(minutes=1),
    maximum_attempts=3,
)


@workflow.defn
class SeasonArcGenerationWorkflow:
    """Generate a complete 120-episode arc and append its immutable document version."""

    def __init__(self) -> None:
        self._status = "queued"
        self._document_id: str | None = None
        self._command_fingerprint = ""

    @workflow.query
    def progress(self) -> SeasonArcGenerationProgress:
        return SeasonArcGenerationProgress(
            workflow_id=workflow.info().workflow_id,
            status=self._status,
            request_fingerprint=self._command_fingerprint,
            document_id=self._document_id,
        )

    @workflow.run
    async def run(
        self,
        command: SeasonArcGenerationCommand,
    ) -> SeasonArcGenerationResult:
        if command.version < 1 or command.series_bible_version < 1:
            raise ValueError("Document versions must be positive")
        if not 1 <= command.season_number <= 100:
            raise ValueError("Season number must be between 1 and 100")
        self._command_fingerprint = command.request_fingerprint
        try:
            self._status = "generating"
            payload = await workflow.execute_activity(
                "generate_season_arc_plan",
                command,
                result_type=dict,
                start_to_close_timeout=timedelta(minutes=10),
                retry_policy=SEASON_ARC_RETRY_POLICY,
            )
            self._status = "persisting"
            persisted: PersistedStoryDocument = await workflow.execute_activity(
                "persist_season_arc_plan",
                PersistSeasonArcPlanCommand(
                    project_id=command.project_id,
                    owner_user_id=command.owner_user_id,
                    season_number=command.season_number,
                    version=command.version,
                    series_bible_version=command.series_bible_version,
                    payload=payload,
                ),
                result_type=PersistedStoryDocument,
                start_to_close_timeout=timedelta(seconds=30),
                retry_policy=SEASON_ARC_RETRY_POLICY,
            )
            self._document_id = persisted.document_id
            self._status = "completed"
            return SeasonArcGenerationResult(
                workflow_id=workflow.info().workflow_id,
                document_id=persisted.document_id,
                version=persisted.version,
                content_hash=persisted.content_hash,
            )
        except Exception:
            self._status = "failed"
            raise
