"""API tests for idempotent, owner-scoped series-bible workflow starts."""

from collections.abc import AsyncIterator
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from temporalio.exceptions import WorkflowAlreadyStartedError

from app.core.auth import get_current_user
from app.core.temporal import get_temporal_client
from app.db.base import Base
from app.db.session import get_session
from app.main import app
from app.models.project import Project
from app.models.user import User
from app.workflows.contracts import StoryGenerationProgress


class FakeWorkflowHandle:
    def __init__(self, workflow_id: str) -> None:
        self.workflow_id = workflow_id

    async def query(self, query):
        return StoryGenerationProgress(
            workflow_id=self.workflow_id,
            status="completed",
            document_id="document-123",
        )


class FakeTemporalClient:
    def __init__(self) -> None:
        self.started: dict[str, object] = {}

    async def start_workflow(
        self,
        workflow,
        command,
        *,
        id: str,
        task_queue: str,
        id_reuse_policy,
    ) -> None:
        if id in self.started:
            raise WorkflowAlreadyStartedError(
                id,
                "SeriesBibleGenerationWorkflow",
            )
        self.started[id] = command

    def get_workflow_handle(self, workflow_id: str) -> FakeWorkflowHandle:
        return FakeWorkflowHandle(workflow_id)


async def create_test_database():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    sessions = async_sessionmaker(
        engine,
        expire_on_commit=False,
        class_=AsyncSession,
    )
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)

    async def override_session() -> AsyncIterator[AsyncSession]:
        async with sessions() as session:
            yield session

    return engine, sessions, override_session


async def create_user_and_project(sessions) -> tuple[User, Project]:
    async with sessions() as session:
        user = User(
            oidc_subject=f"generation-api-{uuid4()}",
            email=f"generation-api-{uuid4()}@example.test",
        )
        session.add(user)
        await session.flush()
        project = Project(
            owner_id=user.id,
            title="Glass Harbor",
            premise="A coastal family investigates a disappearance.",
            genre="Mystery drama",
        )
        session.add(project)
        await session.commit()
        await session.refresh(user)
        await session.refresh(project)
        return user, project


def generation_request(request_id: str) -> dict[str, object]:
    return {
        "request_id": request_id,
        "version": 1,
        "brief": {
            "title": "Glass Harbor",
            "premise": "A coastal family investigates a disappearance.",
            "genre": "Mystery drama",
            "tone": "Atmospheric",
            "target_audience": "Adult",
            "language": "en",
            "themes": ["family", "truth"],
            "content_boundaries": ["non-graphic violence"],
        },
    }


@pytest.mark.anyio
async def test_series_bible_start_is_owner_scoped_and_idempotent() -> None:
    engine, sessions, override_session = await create_test_database()
    owner, project = await create_user_and_project(sessions)
    temporal_client = FakeTemporalClient()

    async def override_current_user() -> User:
        return owner

    async def override_temporal_client() -> FakeTemporalClient:
        return temporal_client

    app.dependency_overrides[get_session] = override_session
    app.dependency_overrides[get_current_user] = override_current_user
    app.dependency_overrides[get_temporal_client] = override_temporal_client
    request_id = str(uuid4())
    path = f"/api/v1/projects/{project.id}/generation/series-bible"
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            first = await client.post(path, json=generation_request(request_id))
            second = await client.post(path, json=generation_request(request_id))
            progress = await client.get(
                f"/api/v1/projects/{project.id}/generation/series-bible/{request_id}"
            )

        expected_workflow_id = f"series-bible-{project.id}-{request_id}"
        assert first.status_code == 202
        assert first.json() == {
            "workflow_id": expected_workflow_id,
            "version": 1,
            "status": "started",
        }
        assert second.status_code == 202
        assert second.json()["status"] == "already_started"
        assert len(temporal_client.started) == 1

        assert progress.status_code == 200
        assert progress.json()["status"] == "completed"
        assert progress.json()["document_id"] == "document-123"
    finally:
        app.dependency_overrides.clear()
        await engine.dispose()


@pytest.mark.anyio
async def test_series_bible_start_hides_projects_owned_by_other_users() -> None:
    engine, sessions, override_session = await create_test_database()
    _, project = await create_user_and_project(sessions)
    temporal_client = FakeTemporalClient()
    other_user = User(
        oidc_subject=f"other-generation-user-{uuid4()}",
        email=f"other-generation-user-{uuid4()}@example.test",
    )
    async with sessions() as session:
        session.add(other_user)
        await session.commit()
        await session.refresh(other_user)

    async def override_current_user() -> User:
        return other_user

    async def override_temporal_client() -> FakeTemporalClient:
        return temporal_client

    app.dependency_overrides[get_session] = override_session
    app.dependency_overrides[get_current_user] = override_current_user
    app.dependency_overrides[get_temporal_client] = override_temporal_client
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            response = await client.post(
                f"/api/v1/projects/{project.id}/generation/series-bible",
                json=generation_request(str(uuid4())),
            )

        assert response.status_code == 404
        assert temporal_client.started == {}
    finally:
        app.dependency_overrides.clear()
        await engine.dispose()
