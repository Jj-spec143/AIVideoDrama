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
from app.models.story_document import StoryDocument
from app.schemas.generation import DramaBrief
from app.schemas.story import SeriesBible
from app.services.story_generation import StoryGenerationService
from app.services.text_generation import TextGenerationProvider
from app.workflows.contracts import (
    PersistedStoryDocument,
    PersistSeriesBibleCommand,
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

            if getattr(inserted, "rowcount", 0) == 1:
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
