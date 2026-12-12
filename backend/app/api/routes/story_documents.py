"""Owner-scoped, append-only story document endpoints."""

import hashlib
import json
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.auth import get_current_user
from app.db.session import get_session
from app.models.episode import Episode
from app.models.project import Project
from app.models.season import Season
from app.models.story_document import StoryDocument
from app.models.user import User
from app.schemas.generation import SeasonArcPlan
from app.schemas.story import EpisodeScript, SeasonOutlineBatch, SeriesBible
from app.schemas.story_document import StoryDocumentCreate, StoryDocumentRead

router = APIRouter(prefix="/projects/{project_id}/story-documents", tags=["story documents"])

DOCUMENT_SCHEMAS = {
    "series_bible": SeriesBible,
    "season_arc_plan": SeasonArcPlan,
    "season_outline": SeasonOutlineBatch,
    "episode_script": EpisodeScript,
}


async def _owned_project(
    project_id: UUID,
    user_id: UUID,
    session: AsyncSession,
) -> Project:
    project = await session.scalar(
        select(Project).where(
            Project.id == project_id,
            Project.owner_id == user_id,
        )
    )
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    return project


@router.post("", response_model=StoryDocumentRead, status_code=status.HTTP_201_CREATED)
async def create_story_document(
    project_id: UUID,
    payload: StoryDocumentCreate,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> StoryDocument:
    """Validate and append a new immutable story document version."""
    await _owned_project(project_id, current_user.id, session)

    if payload.schema_version != 1:
        raise HTTPException(status_code=422, detail="Unsupported story schema version")

    season: Season | None = None
    episode: Episode | None = None
    if payload.document_type == "series_bible":
        if payload.season_id is not None or payload.episode_id is not None:
            raise HTTPException(status_code=422, detail="Series bibles are project-scoped")
        scope_key = "project"
    elif payload.document_type in {"season_arc_plan", "season_outline"}:
        if payload.season_id is None or payload.episode_id is not None:
            raise HTTPException(status_code=422, detail="Season documents require only season_id")
        season = await session.scalar(
            select(Season).where(
                Season.id == payload.season_id,
                Season.project_id == project_id,
            )
        )
        if season is None:
            raise HTTPException(status_code=404, detail="Season not found")
        scope_key = f"season:{season.id}"
    else:
        if payload.episode_id is None or payload.season_id is not None:
            raise HTTPException(status_code=422, detail="Episode scripts require only episode_id")
        episode = await session.scalar(
            select(Episode)
            .join(Season, Episode.season_id == Season.id)
            .where(
                Episode.id == payload.episode_id,
                Season.project_id == project_id,
            )
        )
        if episode is None:
            raise HTTPException(status_code=404, detail="Episode not found")
        scope_key = f"episode:{episode.id}"

    try:
        validated = DOCUMENT_SCHEMAS[payload.document_type].model_validate(payload.payload)
    except ValidationError as exc:
        raise HTTPException(
            status_code=422,
            detail={"message": "Story document failed schema validation", "errors": exc.errors()},
        ) from exc

    document_payload = validated.model_dump(mode="json")
    if (
        season is not None
        and payload.document_type in {"season_arc_plan", "season_outline"}
        and document_payload["season_number"] != season.season_number
    ):
        raise HTTPException(status_code=422, detail="Document season_number does not match season")
    if episode is not None and document_payload["episode_number"] != episode.episode_number:
        raise HTTPException(status_code=422, detail="Script episode_number does not match episode")

    canonical_payload = json.dumps(
        document_payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )
    document = StoryDocument(
        project_id=project_id,
        season_id=season.id if season is not None else None,
        episode_id=episode.id if episode is not None else None,
        created_by_user_id=current_user.id,
        scope_key=scope_key,
        document_type=payload.document_type,
        version=payload.version,
        schema_version=payload.schema_version,
        content_hash=hashlib.sha256(canonical_payload.encode("utf-8")).hexdigest(),
        payload=document_payload,
    )
    session.add(document)
    try:
        await session.flush()
        record_audit_event(
            session,
            actor_user_id=current_user.id,
            project_id=project_id,
            action="story_document.version_created",
            resource_type="story_document",
            resource_id=str(document.id),
            details={
                "document_type": document.document_type,
                "version": document.version,
                "scope_key": scope_key,
                "content_hash": document.content_hash,
            },
        )
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="That story document version already exists",
        ) from None

    await session.refresh(document)
    return document


@router.get("", response_model=list[StoryDocumentRead])
async def list_story_documents(
    project_id: UUID,
    document_type: str | None = None,
    season_id: UUID | None = None,
    episode_id: UUID | None = None,
    offset: int = 0,
    limit: int = 50,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> list[StoryDocument]:
    """List immutable versions within a project owned by the caller."""
    await _owned_project(project_id, current_user.id, session)
    statement = select(StoryDocument).where(StoryDocument.project_id == project_id)
    if document_type is not None:
        if document_type not in DOCUMENT_SCHEMAS:
            raise HTTPException(status_code=422, detail="Unknown story document type")
        statement = statement.where(StoryDocument.document_type == document_type)
    if season_id is not None:
        statement = statement.where(StoryDocument.season_id == season_id)
    if episode_id is not None:
        statement = statement.where(StoryDocument.episode_id == episode_id)
    result = await session.scalars(
        statement.order_by(StoryDocument.created_at.desc(), StoryDocument.version.desc())
        .offset(max(offset, 0))
        .limit(min(max(limit, 1), 100))
    )
    return list(result.all())
