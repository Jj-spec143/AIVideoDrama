"""Live Temporal integration test for provider-injected series bible generation."""

import asyncio
import os
from uuid import UUID, uuid4

import pytest
from sqlalchemy import delete, select
from temporalio.client import Client

from app.core.config import settings
from app.db.session import SessionFactory, engine
from app.models.audit_event import AuditEvent
from app.models.project import Project
from app.models.story_document import StoryDocument
from app.models.user import User
from app.services.mock_text_provider import MockTextGenerationProvider
from app.workflows.contracts import SeriesBibleGenerationCommand
from app.workflows.series_bible_generation import SeriesBibleGenerationWorkflow
from app.workflows.worker import build_worker


pytestmark = pytest.mark.skipif(
    os.getenv("RUN_TEMPORAL_INTEGRATION") != "1",
    reason="requires PostgreSQL and Temporal integration services",
)


@pytest.fixture(autouse=True)
async def isolate_async_database_pool_between_tests():
    await engine.dispose()
    yield
    await engine.dispose()


def series_bible_fixture() -> dict[str, object]:
    return {
        "title": "Glass Harbor",
        "logline": "A family uncovers a decades-old secret.",
        "premise": "A coastal family investigates a disappearance.",
        "genre": "Mystery drama",
        "tone": "Atmospheric and character-driven",
        "target_audience": "Adult",
        "language": "en",
        "themes": ["family", "truth"],
        "content_boundaries": ["non-graphic violence"],
        "world_rules": ["The harbor records every incoming vessel."],
        "locations": [
            {
                "location_id": "old-harbor",
                "name": "Old Harbor",
                "description": "A working harbor surrounded by aging warehouses.",
            }
        ],
        "characters": [
            {
                "character_id": "mara",
                "name": "Mara",
                "role": "protagonist",
                "biography": "A determined local journalist.",
                "personality": ["curious", "persistent"],
                "motivation": "Find the truth about her brother's disappearance.",
            }
        ],
        "relationships": [],
    }


@pytest.mark.asyncio
async def test_series_bible_workflow_generates_and_persists_idempotently() -> None:
    owner_id = UUID(int=0)
    project_id = UUID(int=0)
    async with SessionFactory() as session:
        owner = User(
            oidc_subject=f"series-bible-{uuid4()}",
            email=f"series-bible-{uuid4()}@example.test",
        )
        session.add(owner)
        await session.flush()
        project = Project(
            owner_id=owner.id,
            title="Glass Harbor",
            premise="A coastal family investigates a disappearance.",
            genre="Mystery drama",
        )
        session.add(project)
        await session.commit()
        owner_id = owner.id
        project_id = project.id

    payload = series_bible_fixture()
    provider = MockTextGenerationProvider([payload, payload])
    client = await Client.connect(settings.temporal_address)
    task_queue = f"series-bible-{uuid4()}"
    command = SeriesBibleGenerationCommand(
        project_id=str(project_id),
        owner_user_id=str(owner_id),
        version=1,
        brief={
            "title": "Glass Harbor",
            "premise": "A coastal family investigates a disappearance.",
            "genre": "Mystery drama",
            "tone": "Atmospheric",
            "target_audience": "Adult",
            "language": "en",
            "themes": ["family", "truth"],
            "content_boundaries": ["non-graphic violence"],
        },
    )

    try:
        async with build_worker(
            client,
            text_provider=provider,
            task_queue=task_queue,
        ):
            first_handle = await client.start_workflow(
                SeriesBibleGenerationWorkflow.run,
                command,
                id=f"series-bible-first-{uuid4()}",
                task_queue=task_queue,
            )
            first_result = await asyncio.wait_for(first_handle.result(), timeout=40)

            second_handle = await client.start_workflow(
                SeriesBibleGenerationWorkflow.run,
                command,
                id=f"series-bible-replay-{uuid4()}",
                task_queue=task_queue,
            )
            second_result = await asyncio.wait_for(second_handle.result(), timeout=40)
            progress = await second_handle.query(SeriesBibleGenerationWorkflow.progress)

        assert first_result.document_id == second_result.document_id
        assert first_result.content_hash == second_result.content_hash
        assert first_result.version == 1
        assert progress.status == "completed"
        assert progress.document_id == first_result.document_id

        async with SessionFactory() as session:
            documents = list(
                await session.scalars(
                    select(StoryDocument).where(StoryDocument.project_id == project_id)
                )
            )
            audit_events = list(
                await session.scalars(
                    select(AuditEvent).where(
                        AuditEvent.project_id == project_id,
                        AuditEvent.action == "story_document.version_created",
                    )
                )
            )
            assert len(documents) == 1
            assert len(documents[0].content_hash) == 64
            assert len(audit_events) == 1
    finally:
        async with SessionFactory() as session:
            await session.execute(
                delete(AuditEvent).where(AuditEvent.project_id == project_id)
            )
            await session.execute(
                delete(StoryDocument).where(StoryDocument.project_id == project_id)
            )
            await session.execute(delete(Project).where(Project.id == project_id))
            await session.execute(delete(User).where(User.id == owner_id))
            await session.commit()
