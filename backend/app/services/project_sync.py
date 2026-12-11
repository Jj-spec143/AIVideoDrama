"""Shared project snapshots and change-feed persistence."""

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.project import Project
from app.models.project_sync import ProjectSyncChange


def project_snapshot(project: Project) -> dict[str, object]:
    """Return the canonical client-visible project snapshot."""
    return {
        "id": str(project.id),
        "title": project.title,
        "premise": project.premise,
        "genre": project.genre,
        "status": project.status,
        "version": project.version,
        "updated_at": project.updated_at.isoformat(),
    }


def record_project_change(
    session: AsyncSession,
    project: Project,
) -> dict[str, object]:
    """Append one versioned snapshot to the owner's resumable change feed."""
    if project.owner_id is None:
        raise ValueError("Only owned projects can be added to the sync change feed")
    snapshot = project_snapshot(project)
    session.add(
        ProjectSyncChange(
            owner_id=project.owner_id,
            project_id=project.id,
            project_version=project.version,
            snapshot=snapshot,
        )
    )
    return snapshot
