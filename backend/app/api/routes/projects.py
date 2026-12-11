"""Drama project endpoints."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.auth import get_current_user
from app.db.session import get_session
from app.models.project import Project
from app.models.project_sync_event import ProjectSyncEvent
from app.models.user import User
from app.schemas.project import ProjectCreate, ProjectRead, ProjectUpdate

router = APIRouter(prefix="/projects", tags=["projects"])


@router.post("", response_model=ProjectRead, status_code=status.HTTP_201_CREATED)
async def create_project(
    payload: ProjectCreate,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> Project:
    project = Project(**payload.model_dump(), owner_id=current_user.id)
    session.add(project)
    await session.flush()
    session.add(
        ProjectSyncEvent(
            owner_id=current_user.id,
            project_id=project.id,
            event_type="project.created",
            base_version=0,
            project_version=project.version,
            changes=payload.model_dump(exclude_none=True),
        )
    )
    record_audit_event(
        session,
        actor_user_id=current_user.id,
        project_id=project.id,
        action="project.created",
        resource_type="project",
        resource_id=str(project.id),
    )
    await session.commit()
    await session.refresh(project)
    return project


@router.get("", response_model=list[ProjectRead])
async def list_projects(
    offset: int = 0,
    limit: int = 50,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> list[Project]:
    statement = (
        select(Project)
        .where(Project.owner_id == current_user.id)
        .order_by(Project.created_at.desc())
        .offset(offset)
        .limit(min(limit, 100))
    )
    result = await session.scalars(statement)
    return list(result.all())


@router.get("/{project_id}", response_model=ProjectRead)
async def get_project(
    project_id: UUID,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> Project:
    statement = select(Project).where(
        Project.id == project_id,
        Project.owner_id == current_user.id,
    )
    project = await session.scalar(statement)
    if project is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    return project


@router.patch("/{project_id}", response_model=ProjectRead)
async def update_project(
    project_id: UUID,
    payload: ProjectUpdate,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> Project:
    project = await session.scalar(
        select(Project).where(
            Project.id == project_id,
            Project.owner_id == current_user.id,
        )
    )
    if project is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")

    changes = payload.model_dump(exclude_unset=True, exclude_none=True)
    if changes:
        base_version = project.version
        for field, value in changes.items():
            setattr(project, field, value)
        project.version += 1
        session.add(
            ProjectSyncEvent(
                owner_id=current_user.id,
                project_id=project.id,
                event_type="project.updated",
                base_version=base_version,
                project_version=project.version,
                changes=changes,
            )
        )
        record_audit_event(
            session,
            actor_user_id=current_user.id,
            project_id=project.id,
            action="project.updated",
            resource_type="project",
            resource_id=str(project.id),
            details={"changed_fields": list(changes), "project_version": project.version},
        )
    await session.commit()
    await session.refresh(project)
    return project


@router.post("/{project_id}/archive", response_model=ProjectRead)
async def archive_project(
    project_id: UUID,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> Project:
    project = await session.scalar(
        select(Project).where(
            Project.id == project_id,
            Project.owner_id == current_user.id,
        )
    )
    if project is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")

    if project.status != "archived":
        base_version = project.version
        project.status = "archived"
        project.version += 1
        session.add(
            ProjectSyncEvent(
                owner_id=current_user.id,
                project_id=project.id,
                event_type="project.archived",
                base_version=base_version,
                project_version=project.version,
                changes={"status": "archived"},
            )
        )
    record_audit_event(
        session,
        actor_user_id=current_user.id,
        project_id=project.id,
        action="project.archived",
        resource_type="project",
        resource_id=str(project.id),
        details={"project_version": project.version},
    )
    await session.commit()
    await session.refresh(project)
    return project
