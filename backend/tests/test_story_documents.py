"""Story document API tests for validation, ownership, and immutable versions."""

from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.auth import get_current_user
from app.db.base import Base
from app.db.session import get_session
from app.main import app
from app.models import User  # noqa: F401


async def test_database():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    sessions = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)

    async def override_session() -> AsyncIterator[AsyncSession]:
        async with sessions() as session:
            yield session

    async with sessions() as session:
        owner = User(oidc_subject="story-owner", email="story-owner@example.test")
        session.add(owner)
        await session.commit()
        await session.refresh(owner)
    return engine, owner, override_session


@pytest.mark.anyio
async def test_series_bible_is_validated_and_saved_as_immutable_version() -> None:
    engine, owner, override_session = await test_database()

    async def override_current_user() -> User:
        return owner

    app.dependency_overrides[get_session] = override_session
    app.dependency_overrides[get_current_user] = override_current_user
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            project_response = await client.post(
                "/api/v1/projects",
                json={"title": "Glass Harbor"},
            )
            assert project_response.status_code == 201
            project_id = project_response.json()["id"]

            body = {
                "document_type": "series_bible",
                "version": 1,
                "schema_version": 1,
                "payload": {
                    "title": "Glass Harbor",
                    "logline": "A family uncovers a decades-old secret.",
                    "premise": "A coastal family investigates a disappearance.",
                    "genre": "Mystery drama",
                    "tone": "Atmospheric",
                    "target_audience": "Adult",
                    "characters": [
                        {
                            "character_id": "mara",
                            "name": "Mara",
                            "role": "protagonist",
                            "biography": "A determined journalist.",
                            "motivation": "Find the truth.",
                        }
                    ],
                },
            }
            created = await client.post(
                f"/api/v1/projects/{project_id}/story-documents",
                json=body,
            )
            assert created.status_code == 201
            document = created.json()
            assert document["version"] == 1
            assert document["document_type"] == "series_bible"
            assert len(document["content_hash"]) == 64
            assert document["payload"]["characters"][0]["character_id"] == "mara"

            duplicate = await client.post(
                f"/api/v1/projects/{project_id}/story-documents",
                json=body,
            )
            assert duplicate.status_code == 409

            listed = await client.get(
                f"/api/v1/projects/{project_id}/story-documents",
                params={"document_type": "series_bible"},
            )
            assert listed.status_code == 200
            assert [item["version"] for item in listed.json()] == [1]

            unsupported_update = await client.patch(
                f"/api/v1/projects/{project_id}/story-documents/{document['id']}",
                json={"payload": {"title": "Changed"}},
            )
            assert unsupported_update.status_code == 405
    finally:
        app.dependency_overrides.clear()
        await engine.dispose()


@pytest.mark.anyio
async def test_story_document_rejects_invalid_schema_and_hides_other_projects() -> None:
    engine, owner, override_session = await test_database()
    other_user = User(oidc_subject="story-other", email="story-other@example.test")

    async def override_current_user() -> User:
        return owner

    app.dependency_overrides[get_session] = override_session
    app.dependency_overrides[get_current_user] = override_current_user
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            async with engine.begin() as connection:
                await connection.run_sync(Base.metadata.create_all)
            project_response = await client.post(
                "/api/v1/projects",
                json={"title": "Private Story"},
            )
            project_id = project_response.json()["id"]

            invalid = await client.post(
                f"/api/v1/projects/{project_id}/story-documents",
                json={
                    "document_type": "series_bible",
                    "version": 1,
                    "schema_version": 1,
                    "payload": {"title": "Missing required fields"},
                },
            )
            assert invalid.status_code == 422

            async with override_session() as session:
                session.add(other_user)
                await session.commit()
                await session.refresh(other_user)

            active_user = other_user

            async def switch_user() -> User:
                return active_user

            app.dependency_overrides[get_current_user] = switch_user
            hidden = await client.get(
                f"/api/v1/projects/{project_id}/story-documents"
            )
            assert hidden.status_code == 404
    finally:
        app.dependency_overrides.clear()
        await engine.dispose()
