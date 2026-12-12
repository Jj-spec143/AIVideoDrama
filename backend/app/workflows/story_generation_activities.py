"""Provider-injected activities for series-bible generation and persistence."""

import hashlib
import json
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from temporalio import activity

from app.core.audit import record_audit_event
from app.db.session import SessionFactory
from app.models.project import Project
from app.models.season import Season
from app.models.story_document import StoryDocument
from app.schemas.generation import DramaBrief, SeasonArcPlan
from app.schemas.story import SeriesBible
from app.services.story_generation import StoryGenerationService
from app.services.text_generation import TextGenerationProvider
from app.workflows.contracts import (
    PersistedStoryDocument,
    PersistSeasonArcPlanCommand,
    PersistSeriesBibleCommand,
    SeasonArcGenerationCommand,
    SeriesBibleGenerationCommand,
)


class StoryGenerationActivities:
    """Bind the provider-neutral generation service to durable Temporal activities."""

    def __init__(self, provider: TextGenerationProvider) -> None:
        self._service = StoryGenerationService(provider)

    @activity.defn(name="generate_series_bible")
    async def generate_series_bible(
        self,
        command: SeriesBibleGenerationCommand,
    ) -> dict[str, object]:
        """Generate a schema-validated bible without performing database side effects."""
        brief = DramaBrief.model_validate(command.brief)
        bible = await self._service.generate_series_bible(brief)
        return bible.model_dump(mode="json")

    @activity.defn(name="persist_series_bible")
    async def persist_series_bible(
        self,
        command: PersistSeriesBibleCommand,
    ) -> PersistedStoryDocument:
        """Persist a bible version idempotently under the owning project."""
        project_id = UUID(command.project_id)
        owner_user_id = UUID(command.owner_user_id)
        if command.version < 1:
            raise ValueError("Story document version must be positive")

        bible = SeriesBible.model_validate(command.payload)
        payload = bible.model_dump(mode="json")
        canonical_payload = json.dumps(
            payload,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        )
        content_hash = hashlib.sha256(canonical_payload.encode("utf-8")).hexdigest()

        async with SessionFactory() as session:
            project = await session.scalar(
                select(Project).where(
                    Project.id == project_id,
                    Project.owner_id == owner_user_id,
                )
            )
            if project is None:
                raise ValueError("Project not found or not owned by the workflow caller")

            statement = (
                insert(StoryDocument)
                .values(
                    project_id=project_id,
                    created_by_user_id=owner_user_id,
                    scope_key="project",
                    document_type="series_bible",
                    version=command.version,
                    schema_version=1,
                    content_hash=content_hash,
                    payload=payload,
                )
                .on_conflict_do_nothing(
                    constraint="uq_story_documents_scope_type_version"
                )
            )
            inserted = await session.execute(statement)
            saved = await session.scalar(
                select(StoryDocument).where(
                    StoryDocument.project_id == project_id,
                    StoryDocument.scope_key == "project",
                    StoryDocument.document_type == "series_bible",
                    StoryDocument.version == command.version,
                )
            )
            if saved is None:
                raise RuntimeError("Series bible version was not persisted")
            if saved.content_hash != content_hash:
                raise ValueError(
                    "The requested series bible version already contains different content"
                )

            if inserted.rowcount == 1:
                record_audit_event(
                    session,
                    actor_user_id=owner_user_id,
                    project_id=project_id,
                    action="story_document.version_created",
                    resource_type="story_document",
                    resource_id=str(saved.id),
                    details={
                        "document_type": "series_bible",
                        "version": saved.version,
                        "scope_key": saved.scope_key,
                        "content_hash": saved.content_hash,
                        "source": "temporal_workflow",
                    },
                )
            await session.commit()

            return PersistedStoryDocument(
                document_id=str(saved.id),
                version=saved.version,
                content_hash=saved.content_hash,
            )


    @activity.defn(name="generate_season_arc_plan")
    async def generate_season_arc_plan(
        self,
        command: SeasonArcGenerationCommand,
    ) -> dict[str, object]:
        """Load the selected owner-scoped bible and generate a fully validated season arc."""
        project_id = UUID(command.project_id)
        owner_user_id = UUID(command.owner_user_id)
        async with SessionFactory() as session:
            project = await session.scalar(
                select(Project).where(
                    Project.id == project_id,
                    Project.owner_id == owner_user_id,
                )
            )
            if project is None:
                raise ValueError("Project not found or not owned by the workflow caller")
            season = await session.scalar(
                select(Season).where(
                    Season.project_id == project_id,
                    Season.season_number == command.season_number,
                )
            )
            if season is None:
                raise ValueError("The requested project season does not exist")
            bible_document = await session.scalar(
                select(StoryDocument).where(
                    StoryDocument.project_id == project_id,
                    StoryDocument.scope_key == "project",
                    StoryDocument.document_type == "series_bible",
                    StoryDocument.version == command.series_bible_version,
                )
            )
            if bible_document is None:
                raise ValueError("The selected series bible version does not exist")

        bible = SeriesBible.model_validate(bible_document.payload)
        brief = DramaBrief(
            title=bible.title,
            premise=bible.premise,
            genre=bible.genre,
            tone=bible.tone,
            target_audience=bible.target_audience,
            language=bible.language,
            themes=bible.themes,
            content_boundaries=bible.content_boundaries,
        )
        plan = await self._service.generate_season_arc_plan(
            brief,
            bible,
            season_number=command.season_number,
        )
        validated = SeasonArcPlan.model_validate(plan.model_dump(mode="json"))
        return validated.model_dump(mode="json")

    @activity.defn(name="persist_season_arc_plan")
    async def persist_season_arc_plan(
        self,
        command: PersistSeasonArcPlanCommand,
    ) -> PersistedStoryDocument:
        """Persist one season-scoped plan immutably with canonical hash conflict checks."""
        project_id = UUID(command.project_id)
        owner_user_id = UUID(command.owner_user_id)
        if command.version < 1 or command.series_bible_version < 1:
            raise ValueError("Story document versions must be positive")

        plan = SeasonArcPlan.model_validate(command.payload)
        if plan.season_number != command.season_number:
            raise ValueError("Generated season number does not match the persistence scope")
        payload = plan.model_dump(mode="json")
        canonical_payload = json.dumps(
            payload,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        )
        content_hash = hashlib.sha256(canonical_payload.encode("utf-8")).hexdigest()

        async with SessionFactory() as session:
            project = await session.scalar(
                select(Project).where(
                    Project.id == project_id,
                    Project.owner_id == owner_user_id,
                )
            )
            if project is None:
                raise ValueError("Project not found or not owned by the workflow caller")
            season = await session.scalar(
                select(Season).where(
                    Season.project_id == project_id,
                    Season.season_number == command.season_number,
                )
            )
            if season is None:
                raise ValueError("The requested project season does not exist")
            bible_document = await session.scalar(
                select(StoryDocument).where(
                    StoryDocument.project_id == project_id,
                    StoryDocument.scope_key == "project",
                    StoryDocument.document_type == "series_bible",
                    StoryDocument.version == command.series_bible_version,
                )
            )
            if bible_document is None:
                raise ValueError("The selected series bible version does not exist")

            statement = (
                insert(StoryDocument)
                .values(
                    project_id=project_id,
                    season_id=season.id,
                    created_by_user_id=owner_user_id,
                    scope_key=f"season:{season.id}",
                    document_type="season_arc_plan",
                    version=command.version,
                    schema_version=1,
                    content_hash=content_hash,
                    payload=payload,
                )
                .on_conflict_do_nothing(
                    constraint="uq_story_documents_scope_type_version"
                )
            )
            inserted = await session.execute(statement)
            saved = await session.scalar(
                select(StoryDocument).where(
                    StoryDocument.project_id == project_id,
                    StoryDocument.scope_key == f"season:{season.id}",
                    StoryDocument.document_type == "season_arc_plan",
                    StoryDocument.version == command.version,
                )
            )
            if saved is None:
                raise RuntimeError("Season arc plan version was not persisted")
            if saved.content_hash != content_hash:
                raise ValueError(
                    "The requested season arc plan version already contains different content"
                )
            if inserted.rowcount == 1:
                record_audit_event(
                    session,
                    actor_user_id=owner_user_id,
                    project_id=project_id,
                    action="story_document.version_created",
                    resource_type="story_document",
                    resource_id=str(saved.id),
                    details={
                        "document_type": "season_arc_plan",
                        "season_number": command.season_number,
                        "series_bible_version": command.series_bible_version,
                        "version": saved.version,
                        "scope_key": saved.scope_key,
                        "content_hash": saved.content_hash,
                        "source": "temporal_workflow",
                    },
                )
            await session.commit()
            return PersistedStoryDocument(
                document_id=str(saved.id),
                version=saved.version,
                content_hash=saved.content_hash,
            )
