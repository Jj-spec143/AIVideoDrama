"""Owner-scoped API commands for durable story-generation workflows."""

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from temporalio.client import Client, RPCError
from temporalio.common import WorkflowIDReusePolicy
from temporalio.exceptions import WorkflowAlreadyStartedError

from app.core.auth import get_current_user
from app.core.config import settings
from app.core.temporal import get_temporal_client
from app.db.session import get_session
from app.models.project import Project
from app.models.user import User
from app.schemas.generation import (
    SeriesBibleGenerationAccepted,
    SeriesBibleGenerationProgressResponse,
    SeriesBibleGenerationRequest,
)
from app.workflows.contracts import SeriesBibleGenerationCommand
from app.workflows.series_bible_generation import SeriesBibleGenerationWorkflow

router = APIRouter(
    prefix="/projects/{project_id}/generation",
    tags=["generation"],
)


@router.post(
    "/series-bible",
    response_model=SeriesBibleGenerationAccepted,
    status_code=status.HTTP_202_ACCEPTED,
)
async def start_series_bible_generation(
    project_id: UUID,
    payload: SeriesBibleGenerationRequest,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
    temporal_client: Client = Depends(get_temporal_client),
) -> SeriesBibleGenerationAccepted:
    project = await session.scalar(
        select(Project).where(
            Project.id == project_id,
            Project.owner_id == current_user.id,
        )
    )
    if project is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found",
        )

    workflow_id = f"series-bible-{project.id}-{payload.request_id}"
    command = SeriesBibleGenerationCommand(
        project_id=str(project.id),
        owner_user_id=str(current_user.id),
        version=payload.version,
        brief=payload.brief.model_dump(mode="json"),
    )
    try:
        await temporal_client.start_workflow(
            SeriesBibleGenerationWorkflow.run,
            command,
            id=workflow_id,
            task_queue=settings.temporal_task_queue,
            id_reuse_policy=WorkflowIDReusePolicy.REJECT_DUPLICATE,
        )
        result_status: Literal["started", "already_started"] = "started"
    except WorkflowAlreadyStartedError:
        result_status = "already_started"
    except RPCError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Temporal workflow service is unavailable",
        ) from exc

    return SeriesBibleGenerationAccepted(
        workflow_id=workflow_id,
        version=payload.version,
        status=result_status,
    )



@router.get(
    "/series-bible/{request_id}",
    response_model=SeriesBibleGenerationProgressResponse,
)
async def get_series_bible_generation_progress(
    project_id: UUID,
    request_id: UUID,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
    temporal_client: Client = Depends(get_temporal_client),
) -> SeriesBibleGenerationProgressResponse:
    project = await session.scalar(
        select(Project).where(
            Project.id == project_id,
            Project.owner_id == current_user.id,
        )
    )
    if project is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found",
        )

    workflow_id = f"series-bible-{project.id}-{request_id}"
    handle = temporal_client.get_workflow_handle(workflow_id)
    try:
        progress = await handle.query(SeriesBibleGenerationWorkflow.progress)
    except RPCError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Temporal workflow status is unavailable",
        ) from exc

    return SeriesBibleGenerationProgressResponse(
        workflow_id=progress.workflow_id,
        status=progress.status,
        document_id=progress.document_id,
    )
