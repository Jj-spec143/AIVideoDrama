"""Owner-scoped API commands for durable story-generation workflows."""

import hashlib
import json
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
from app.models.season import Season
from app.models.story_document import StoryDocument
from app.models.user import User
from app.schemas.generation import (
    SeasonArcGenerationAccepted,
    SeasonArcGenerationProgressResponse,
    SeasonArcGenerationRequest,
    SeriesBibleGenerationAccepted,
    SeriesBibleGenerationProgressResponse,
    SeriesBibleGenerationRequest,
)
from app.workflows.contracts import SeasonArcGenerationCommand, SeriesBibleGenerationCommand
from app.workflows.season_arc_generation import SeasonArcGenerationWorkflow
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
        result_status = "started"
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



@router.post(
    "/season-arc",
    response_model=SeasonArcGenerationAccepted,
    status_code=status.HTTP_202_ACCEPTED,
)
async def start_season_arc_generation(
    project_id: UUID,
    payload: SeasonArcGenerationRequest,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
    temporal_client: Client = Depends(get_temporal_client),
) -> SeasonArcGenerationAccepted:
    """Start an owner-scoped season arc job against a selected immutable bible version."""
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

    season = await session.scalar(
        select(Season).where(
            Season.project_id == project.id,
            Season.season_number == payload.season_number,
        )
    )
    if season is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Season not found",
        )

    bible = await session.scalar(
        select(StoryDocument).where(
            StoryDocument.project_id == project.id,
            StoryDocument.scope_key == "project",
            StoryDocument.document_type == "series_bible",
            StoryDocument.version == payload.series_bible_version,
        )
    )
    if bible is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Series bible version not found",
        )

    fingerprint_payload = {
        "project_id": str(project.id),
        "owner_user_id": str(current_user.id),
        "season_number": payload.season_number,
        "version": payload.version,
        "series_bible_version": payload.series_bible_version,
    }
    request_fingerprint = hashlib.sha256(
        json.dumps(
            fingerprint_payload,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    ).hexdigest()
    workflow_id = f"season-arc-{project.id}-{payload.request_id}"
    command = SeasonArcGenerationCommand(
        project_id=str(project.id),
        owner_user_id=str(current_user.id),
        season_number=payload.season_number,
        version=payload.version,
        series_bible_version=payload.series_bible_version,
        request_fingerprint=request_fingerprint,
    )
    try:
        await temporal_client.start_workflow(
            SeasonArcGenerationWorkflow.run,
            command,
            id=workflow_id,
            task_queue=settings.temporal_task_queue,
            id_reuse_policy=WorkflowIDReusePolicy.REJECT_DUPLICATE,
        )
        result_status = "started"
    except WorkflowAlreadyStartedError:
        try:
            existing = await temporal_client.get_workflow_handle(workflow_id).query(
                SeasonArcGenerationWorkflow.progress
            )
        except RPCError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Existing workflow could not be inspected safely",
            ) from exc
        if existing.request_fingerprint != request_fingerprint:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Request UUID was already used with a different payload",
            )
        result_status = "already_started"
    except RPCError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Temporal workflow service is unavailable",
        ) from exc

    return SeasonArcGenerationAccepted(
        workflow_id=workflow_id,
        version=payload.version,
        status=result_status,
    )


@router.get(
    "/season-arc/{request_id}",
    response_model=SeasonArcGenerationProgressResponse,
)
async def get_season_arc_generation_progress(
    project_id: UUID,
    request_id: UUID,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
    temporal_client: Client = Depends(get_temporal_client),
) -> SeasonArcGenerationProgressResponse:
    """Query workflow status only after verifying project ownership."""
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

    workflow_id = f"season-arc-{project.id}-{request_id}"
    handle = temporal_client.get_workflow_handle(workflow_id)
    try:
        progress = await handle.query(SeasonArcGenerationWorkflow.progress)
    except RPCError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Temporal workflow status is unavailable",
        ) from exc

    return SeasonArcGenerationProgressResponse(
        workflow_id=progress.workflow_id,
        status=progress.status,
        request_fingerprint=progress.request_fingerprint,
        document_id=progress.document_id,
    )
