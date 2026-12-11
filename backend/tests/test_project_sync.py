"""Project offline synchronization API tests using isolated SQLite."""

from collections.abc import AsyncIterator
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.auth import get_current_user
from app.db.base import Base
from app.db.session import get_session
from app.main import app
from app.models import User


async def create_test_database():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    test_sessions = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)

    async def override_session() -> AsyncIterator[AsyncSession]:
        async with test_sessions() as session:
            yield session

    return engine, test_sessions, override_session


async def create_test_user(test_sessions, subject: str = "sync-owner") -> User:
    async with test_sessions() as session:
        user = User(oidc_subject=subject, email=f"{subject}@example.test")
        session.add(user)
        await session.commit()
        await session.refresh(user)
        return user


@pytest.mark.anyio
async def test_sync_operation_is_idempotent_and_change_feed_is_resumable() -> None:
    engine, test_sessions, override_session = await create_test_database()
    owner = await create_test_user(test_sessions)

    async def override_current_user() -> User:
        return owner

    app.dependency_overrides[get_session] = override_session
    app.dependency_overrides[get_current_user] = override_current_user
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            created = await client.post(
                "/api/v1/projects",
                json={"title": "Offline Story", "genre": "Drama"},
            )
            assert created.status_code == 201
            project = created.json()
            assert project["version"] == 1

            operation = {
                "operation_id": str(uuid4()),
                "project_id": project["id"],
                "base_version": 1,
                "title": "Offline Story — Revised",
            }
            applied = await client.post(
                "/api/v1/sync/projects/operations",
                json=operation,
            )
            assert applied.status_code == 200
            assert applied.json()["status"] == "applied"
            assert applied.json()["applied_version"] == 2

            replayed = await client.post(
                "/api/v1/sync/projects/operations",
                json=operation,
            )
            assert replayed.status_code == 200
            assert replayed.json()["status"] == "replayed"
            assert replayed.json()["applied_version"] == 2

            reused_id = await client.post(
                "/api/v1/sync/projects/operations",
                json={**operation, "title": "Different payload"},
            )
            assert reused_id.status_code == 409
            assert reused_id.json()["detail"]["code"] == "operation_id_reused"

            first_page = await client.get(
                "/api/v1/sync/projects/changes",
                params={"after_cursor": 0, "limit": 1},
            )
            assert first_page.status_code == 200
            assert len(first_page.json()["changes"]) == 1
            assert first_page.json()["changes"][0]["version"] == 1
            first_cursor = first_page.json()["next_cursor"]

            second_page = await client.get(
                "/api/v1/sync/projects/changes",
                params={"after_cursor": first_cursor, "limit": 1},
            )
            assert second_page.status_code == 200
            assert len(second_page.json()["changes"]) == 1
            assert second_page.json()["changes"][0]["version"] == 2
            second_cursor = second_page.json()["next_cursor"]

            third_page = await client.get(
                "/api/v1/sync/projects/changes",
                params={"after_cursor": second_cursor},
            )
            assert third_page.status_code == 200
            assert third_page.json()["changes"] == []
            assert third_page.json()["next_cursor"] == second_cursor

            fetched = await client.get(f"/api/v1/projects/{project['id']}")
            assert fetched.json()["title"] == "Offline Story — Revised"
            assert fetched.json()["version"] == 2
    finally:
        app.dependency_overrides.clear()
        await engine.dispose()


@pytest.mark.anyio
async def test_stale_project_version_returns_server_snapshot_without_overwrite() -> None:
    engine, test_sessions, override_session = await create_test_database()
    owner = await create_test_user(test_sessions, "sync-conflict-owner")

    async def override_current_user() -> User:
        return owner

    app.dependency_overrides[get_session] = override_session
    app.dependency_overrides[get_current_user] = override_current_user
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            created = await client.post(
                "/api/v1/projects",
                json={"title": "Conflict Story"},
            )
            project_id = created.json()["id"]

            first = await client.post(
                "/api/v1/sync/projects/operations",
                json={
                    "operation_id": str(uuid4()),
                    "project_id": project_id,
                    "base_version": 1,
                    "title": "Server Edit",
                },
            )
            assert first.status_code == 200

            stale = await client.post(
                "/api/v1/sync/projects/operations",
                json={
                    "operation_id": str(uuid4()),
                    "project_id": project_id,
                    "base_version": 1,
                    "genre": "Romance",
                },
            )
            assert stale.status_code == 409
            detail = stale.json()["detail"]
            assert detail["code"] == "version_conflict"
            assert detail["current_version"] == 2
            assert detail["server_project"]["title"] == "Server Edit"

            current = await client.get(f"/api/v1/projects/{project_id}")
            assert current.json()["title"] == "Server Edit"
            assert current.json()["genre"] is None
            assert current.json()["version"] == 2
    finally:
        app.dependency_overrides.clear()
        await engine.dispose()


@pytest.mark.anyio
async def test_sync_endpoints_enforce_project_ownership() -> None:
    engine, test_sessions, override_session = await create_test_database()
    owner = await create_test_user(test_sessions, "sync-owner-private")
    other_user = await create_test_user(test_sessions, "sync-other-private")
    active_user = owner

    async def override_current_user() -> User:
        return active_user

    app.dependency_overrides[get_session] = override_session
    app.dependency_overrides[get_current_user] = override_current_user
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            created = await client.post(
                "/api/v1/projects",
                json={"title": "Private Offline Story"},
            )
            project_id = created.json()["id"]

            active_user = other_user
            hidden = await client.post(
                "/api/v1/sync/projects/operations",
                json={
                    "operation_id": str(uuid4()),
                    "project_id": project_id,
                    "base_version": 1,
                    "title": "Unauthorized Edit",
                },
            )
            assert hidden.status_code == 404

            changes = await client.get("/api/v1/sync/projects/changes")
            assert changes.status_code == 200
            assert changes.json()["changes"] == []
    finally:
        app.dependency_overrides.clear()
        await engine.dispose()



@pytest.mark.anyio
async def test_online_edits_and_archive_advance_version_and_change_feed() -> None:
    engine, test_sessions, override_session = await create_test_database()
    owner = await create_test_user(test_sessions, "sync-online-owner")

    async def override_current_user() -> User:
        return owner

    app.dependency_overrides[get_session] = override_session
    app.dependency_overrides[get_current_user] = override_current_user
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            created = await client.post(
                "/api/v1/projects",
                json={"title": "Online Story"},
            )
            assert created.status_code == 201
            project_id = created.json()["id"]
            assert created.json()["version"] == 1

            updated = await client.patch(
                f"/api/v1/projects/{project_id}",
                json={"title": "Online Story — Revised"},
            )
            assert updated.status_code == 200
            assert updated.json()["version"] == 2

            archived = await client.post(f"/api/v1/projects/{project_id}/archive")
            assert archived.status_code == 200
            assert archived.json()["version"] == 3
            assert archived.json()["status"] == "archived"

            repeated_archive = await client.post(
                f"/api/v1/projects/{project_id}/archive"
            )
            assert repeated_archive.status_code == 200
            assert repeated_archive.json()["version"] == 3

            stale_operation = await client.post(
                "/api/v1/sync/projects/operations",
                json={
                    "operation_id": str(uuid4()),
                    "project_id": project_id,
                    "base_version": 1,
                    "title": "Stale Offline Edit",
                },
            )
            assert stale_operation.status_code == 409
            detail = stale_operation.json()["detail"]
            assert detail["code"] == "version_conflict"
            assert detail["current_version"] == 3
            assert detail["server_project"]["status"] == "archived"

            changes = await client.get(
                "/api/v1/sync/projects/changes",
                params={"after_cursor": 0, "limit": 10},
            )
            assert changes.status_code == 200
            assert [change["version"] for change in changes.json()["changes"]] == [
                1,
                2,
                3,
            ]
            assert changes.json()["changes"][-1]["snapshot"]["status"] == "archived"
    finally:
        app.dependency_overrides.clear()
        await engine.dispose()
