"""Owner-scoped project sync endpoints."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.auth import get_current_user
from app.db.session import get_session
from app.models.project import Project
from app.models.project_sync_event import ProjectSyncEvent
from app.models.user import User
from app.schemas.sync import (
    ProjectChange,
    ProjectChangesPage,
    SyncOperationResult,
    SyncProjectOperation,
)

router = APIRouter(prefix="/sync", tags=["sync"])


async def _find_replayed_operation(
    session: AsyncSession,
    *,
    owner_id: UUID,
    project_id: UUID,
    operation_id: UUID,
    base_version: int,
    changes: dict[str, object],
) -> ProjectSyncEvent | None:
    event = await session.scalar(
        select(ProjectSyncEvent).where(
            ProjectSyncEvent.owner_id == owner_id,
            ProjectSyncEvent.operation_id == operation_id,
        )
    )
    if event is None:
        return None
    if (
        event.project_id != project_id
        or event.base_version != base_version
        or event.changes != changes
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "idempotency_key_reused", "message": "Operation ID was already used"},
        )
    return event


@router.post(
    "/projects/{project_id}/operations",
    response_model=SyncOperationResult,
    status_code=status.HTTP_200_OK,
)
async def apply_project_operation(
    project_id: UUID,
    payload: SyncProjectOperation,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> SyncOperationResult:
    """Apply an offline edit once, provided its base project version is current."""
    changes = payload.changes.model_dump(exclude_unset=True, exclude_none=True)
    if not changes:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="At least one non-null project field must be changed",
        )

    existing = await _find_replayed_operation(
        session,
        owner_id=current_user.id,
        project_id=project_id,
        operation_id=payload.operation_id,
        base_version=payload.base_version,
        changes=changes,
    )
    if existing is not None:
        return SyncOperationResult(
            operation_id=payload.operation_id,
            project_id=project_id,
            project_version=existing.project_version,
            cursor=existing.id,
            replayed=True,
        )

    project = await session.scalar(
        select(Project)
        .where(Project.id == project_id, Project.owner_id == current_user.id)
        .with_for_update()
    )
    if project is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")

    # Recheck after acquiring the project row lock to serialize retries for this project.
    existing = await _find_replayed_operation(
        session,
        owner_id=current_user.id,
        project_id=project_id,
        operation_id=payload.operation_id,
        base_version=payload.base_version,
        changes=changes,
    )
    if existing is not None:
        return SyncOperationResult(
            operation_id=payload.operation_id,
            project_id=project_id,
            project_version=existing.project_version,
            cursor=existing.id,
            replayed=True,
        )

    if project.version != payload.base_version:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "project_version_conflict",
                "expected_version": payload.base_version,
                "current_version": project.version,
            },
        )

    for field, value in changes.items():
        setattr(project, field, value)
    project.version += 1
    event = ProjectSyncEvent(
        owner_id=current_user.id,
        project_id=project.id,
        operation_id=payload.operation_id,
        event_type="project.updated",
        base_version=payload.base_version,
        project_version=project.version,
        changes=changes,
    )
    session.add(event)
    record_audit_event(
        session,
        actor_user_id=current_user.id,
        project_id=project.id,
        action="project.synced",
        resource_type="project",
        resource_id=str(project.id),
        details={"operation_id": str(payload.operation_id), "project_version": project.version},
    )
    await session.flush()
    cursor = event.id
    await session.commit()
    return SyncOperationResult(
        operation_id=payload.operation_id,
        project_id=project.id,
        project_version=project.version,
        cursor=cursor,
    )


@router.get("/projects/changes", response_model=ProjectChangesPage)
async def get_project_changes(
    after_cursor: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> ProjectChangesPage:
    """Read the authenticated user's project change feed after a durable cursor."""
    statement = (
        select(ProjectSyncEvent)
        .where(
            ProjectSyncEvent.owner_id == current_user.id,
            ProjectSyncEvent.id > after_cursor,
        )
        .order_by(ProjectSyncEvent.id)
        .limit(limit)
    )
    result = await session.scalars(statement)
    events = list(result.all())
    if len(events) == limit:
        next_cursor = events[-1].id
    else:
        latest_cursor = await session.scalar(
            select(func.max(ProjectSyncEvent.id)).where(
                ProjectSyncEvent.owner_id == current_user.id
            )
        )
        next_cursor = max(after_cursor, latest_cursor or 0)

    return ProjectChangesPage(
        changes=[
            ProjectChange(
                cursor=event.id,
                project_id=event.project_id,
                event_type=event.event_type,
                base_version=event.base_version,
                project_version=event.project_version,
                changes=event.changes,
                created_at=event.created_at,
            )
            for event in events
        ],
        next_cursor=next_cursor,
    )
