"""Helpers for writing append-only audit events in the caller's transaction."""

from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.audit_event import AuditEvent


def record_audit_event(
    session: AsyncSession,
    *,
    actor_user_id: UUID,
    project_id: UUID | None,
    action: str,
    resource_type: str,
    resource_id: str,
    details: dict[str, Any] | None = None,
) -> None:
    """Add an audit event without committing the caller's transaction."""
    session.add(
        AuditEvent(
            actor_user_id=actor_user_id,
            project_id=project_id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            details=details,
        )
    )
