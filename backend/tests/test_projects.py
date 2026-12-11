"""Project API tests using an isolated SQLite database."""

from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.db.base import Base
from app.db.session import get_session
from app.main import app
from app.models import Project  # noqa: F401


@pytest.mark.anyio
async def test_project_create_list_and_get() -> None:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    test_sessions = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)

    async def override_session() -> AsyncIterator[AsyncSession]:
        async with test_sessions() as session:
            yield session

    app.dependency_overrides[get_session] = override_session
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            created = await client.post(
                "/api/v1/projects",
                json={
                    "title": "The Last Signal",
                    "premise": "A mystery drama",
                    "genre": "Mystery",
                },
            )
            assert created.status_code == 201
            project = created.json()
            assert project["title"] == "The Last Signal"
            assert project["status"] == "draft"

            listed = await client.get("/api/v1/projects")
            assert listed.status_code == 200
            assert len(listed.json()) == 1

            fetched = await client.get(f"/api/v1/projects/{project['id']}")
            assert fetched.status_code == 200
            assert fetched.json()["id"] == project["id"]

            missing = await client.get(
                "/api/v1/projects/00000000-0000-0000-0000-000000000001"
            )
            assert missing.status_code == 404
    finally:
        app.dependency_overrides.clear()
        await engine.dispose()
