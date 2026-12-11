"""Database-backed, idempotent Temporal activities."""

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from temporalio import activity

from app.db.session import SessionFactory
from app.models.workflow_activity_result import WorkflowActivityResult
from app.workflows.contracts import ActivityCommand, ActivityResult


@activity.defn(name="persist_episode_outline")
async def persist_episode_outline(command: ActivityCommand) -> ActivityResult:
    """Persist a deterministic fixture result once per workflow/activity key.

    This activity intentionally uses fixture data: the spike validates workflow
    durability and idempotent side effects before connecting a paid AI provider.
    """
    result_payload: dict[str, object] = {
        "episode_number": command.payload["episode_number"],
        "status": "outline_persisted",
    }
    async with SessionFactory() as session:
        statement = (
            insert(WorkflowActivityResult)
            .values(
                workflow_id=command.workflow_id,
                activity_key=command.activity_key,
                result=result_payload,
            )
            .on_conflict_do_nothing(
                constraint="uq_workflow_activity_results_workflow_key"
            )
        )
        await session.execute(statement)
        await session.commit()
        saved = await session.scalar(
            select(WorkflowActivityResult).where(
                WorkflowActivityResult.workflow_id == command.workflow_id,
                WorkflowActivityResult.activity_key == command.activity_key,
            )
        )
        if saved is None:
            raise RuntimeError("Activity result was not persisted")
        return ActivityResult(
            workflow_id=saved.workflow_id,
            activity_key=saved.activity_key,
            result=saved.result,
        )
