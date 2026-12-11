"""Project synchronization endpoints for offline outbox replay and change feeds."""

import hashlib
import json

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.auth import get_current_user
from app.db.session import get_session
from app.models.project import Project
from app.models.project_sync import ProjectSyncChange, ProjectSyncOperation
from app.models.user import User
from app.schemas.project_sync import (
    ProjectSyncChangesRead,
    ProjectSyncOperationRead,
    ProjectSyncOperationWrite,
)

router = APIRouter(prefix="/sync/projects", tags=["project-sync"])


def _snapshot(project: Project) -> dict[str, object]:
    return {
        "id": str(project.id),
        "title": project.title,
        "premise": project.premise,
        "genre": project.genre,
        "status": project.status,
        "version": project.version,
        "updated_at": project.updated_at.isoformat(),
    }


def _operation_hash(payload: ProjectSyncOperationWrite) -> str:
    changed = {
        field: getattr(payload, field)
        for field in ("title", "premise", "genre")
        if field in payload.model_fields_set
    }
    canonical = json.dumps(
        {
            "project_id": str(payload.project_id),
            "base_version": payload.base_version,
            "changes": changed,
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


@router.post(
    "/operations",
    response_model=ProjectSyncOperationRead,
    status_code=status.HTTP_200_OK,
)
async def apply_project_operation(
    payload: ProjectSyncOperationWrite,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> ProjectSyncOperationRead:
    project = await session.scalar(
        select(Project)
        .where(
            Project.id == payload.project_id,
            Project.owner_id == current_user.id,
        )
        .with_for_update()
    )
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")

    payload_hash = _operation_hash(payload)
    existing = await session.scalar(
        select(ProjectSyncOperation).where(
            ProjectSyncOperation.owner_id == current_user.id,
            ProjectSyncOperation.operation_id == payload.operation_id,
        )
    )
    if existing is not None:
        if existing.payload_hash != payload_hash:
            raise HTTPException(
                status_code=409,
                detail={
                    "code": "operation_id_reused",
                    "message": "Operation ID was already used with a different payload",
                },
            )
        return ProjectSyncOperationRead(
            operation_id=payload.operation_id,
            status="replayed",
            applied_version=existing.applied_version,
        )

    if project.version != payload.base_version:
        raise HTTPException(
            status_code=409,
            detail={
                "code": "version_conflict",
                "current_version": project.version,
                "server_project": _snapshot(project),
            },
        )

    changes = {
        field: getattr(payload, field)
        for field in ("title", "premise", "genre")
        if field in payload.model_fields_set
    }
    for field, value in changes.items():
        setattr(project, field, value)
    project.version += 1
    await session.flush()
    await session.refresh(project)

    snapshot = _snapshot(project)
    session.add(
        ProjectSyncOperation(
            owner_id=current_user.id,
            project_id=project.id,
            operation_id=payload.operation_id,
            payload_hash=payload_hash,
            applied_version=project.version,
        )
    )
    session.add(
        ProjectSyncChange(
            owner_id=current_user.id,
            project_id=project.id,
            project_version=project.version,
            snapshot=snapshot,
        )
    )
    record_audit_event(
        session,
        actor_user_id=current_user.id,
        project_id=project.id,
        action="project.synced",
        resource_type="project",
        resource_id=str(project.id),
        details={
            "operation_id": str(payload.operation_id),
            "version": project.version,
            "changed_fields": list(changes),
        },
    )
    await session.commit()

    return ProjectSyncOperationRead(
        operation_id=payload.operation_id,
        status="applied",
        applied_version=project.version,
    )


@router.get("/changes", response_model=ProjectSyncChangesRead)
async def list_project_changes(
    after_cursor: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=200),
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> ProjectSyncChangesRead:
    result = await session.scalars(
        select(ProjectSyncChange)
        .where(
            ProjectSyncChange.owner_id == current_user.id,
            ProjectSyncChange.id > after_cursor,
        )
        .order_by(ProjectSyncChange.id)
        .limit(limit)
    )
    rows = list(result.all())
    changes = [
        {
            "cursor": row.id,
            "project_id": row.project_id,
            "version": row.project_version,
            "snapshot": row.snapshot,
        }
        for row in rows
    ]
    return ProjectSyncChangesRead(
        changes=changes,
        next_cursor=rows[-1].id if rows else after_cursor,
    )
