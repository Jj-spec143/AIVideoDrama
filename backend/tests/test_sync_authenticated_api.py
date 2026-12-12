"""Authenticated offline-sync API integration tests using a real local JWKS endpoint."""

import json
import threading
import time
from collections.abc import AsyncIterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from uuid import uuid4

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.auth import get_current_user
from app.core.config import settings
from app.db.base import Base
from app.db.session import get_session
from app.main import app
from app.models import Project, ProjectSyncEvent, User  # noqa: F401


@pytest.fixture
def local_jwks_server():
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(private_key.public_key()))
    public_jwk.update({"kid": "offline-sync-test-key", "alg": "RS256", "use": "sig"})
    body = json.dumps({"keys": [public_jwk]}).encode()

    class JWKSHandler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, _format: str, *_args: object) -> None:
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), JWKSHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/.well-known/jwks.json", private_key
    finally:
        server.shutdown()
        thread.join(timeout=2)
        server.server_close()


async def create_test_database():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    test_sessions = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)

    async def override_session() -> AsyncIterator[AsyncSession]:
        async with test_sessions() as session:
            yield session

    return engine, override_session


def issue_token(
    private_key: rsa.RSAPrivateKey,
    subject: str,
    *,
    issuer: str = "https://issuer.example.test/",
    audience: str = "aidrama-test",
    expires_at: int | None = None,
) -> str:
    now = int(time.time())
    return jwt.encode(
        {
            "sub": subject,
            "iss": issuer,
            "aud": audience,
            "iat": now - 1,
            "exp": expires_at if expires_at is not None else now + 300,
            "email": f"{subject}@example.test",
            "name": subject,
        },
        private_key,
        algorithm="RS256",
        headers={"kid": "offline-sync-test-key"},
    )


@pytest.mark.anyio
async def test_sync_routes_require_valid_rs256_jwks_bearer_tokens(
    local_jwks_server,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    jwks_url, private_key = local_jwks_server
    monkeypatch.setattr(settings, "oidc_jwks_url", jwks_url)
    monkeypatch.setattr(settings, "oidc_issuer", "https://issuer.example.test/")
    monkeypatch.setattr(settings, "oidc_audience", "aidrama-test")
    engine, override_session = await create_test_database()
    app.dependency_overrides[get_session] = override_session
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            endpoint = "/api/v1/sync/projects/changes"
            missing = await client.get(endpoint)
            assert missing.status_code == 401

            malformed = await client.get(endpoint, headers={"Authorization": "Bearer not-a-jwt"})
            assert malformed.status_code == 401

            wrong_issuer = issue_token(
                private_key, "wrong-issuer", issuer="https://attacker.example.test/"
            )
            rejected_issuer = await client.get(
                endpoint, headers={"Authorization": f"Bearer {wrong_issuer}"}
            )
            assert rejected_issuer.status_code == 401

            wrong_audience = issue_token(private_key, "wrong-audience", audience="another-api")
            rejected_audience = await client.get(
                endpoint, headers={"Authorization": f"Bearer {wrong_audience}"}
            )
            assert rejected_audience.status_code == 401

            expired = issue_token(private_key, "expired", expires_at=int(time.time()) - 60)
            rejected_expired = await client.get(
                endpoint, headers={"Authorization": f"Bearer {expired}"}
            )
            assert rejected_expired.status_code == 401

            valid = issue_token(private_key, "valid-owner")
            accepted = await client.get(endpoint, headers={"Authorization": f"Bearer {valid}"})
            assert accepted.status_code == 200
            assert accepted.json() == {"changes": [], "next_cursor": 0}
    finally:
        app.dependency_overrides.clear()
        await engine.dispose()


@pytest.mark.anyio
async def test_authenticated_sync_is_owner_scoped_idempotent_and_recovers_conflicts(
    local_jwks_server,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    jwks_url, private_key = local_jwks_server
    monkeypatch.setattr(settings, "oidc_jwks_url", jwks_url)
    monkeypatch.setattr(settings, "oidc_issuer", "https://issuer.example.test/")
    monkeypatch.setattr(settings, "oidc_audience", "aidrama-test")
    engine, override_session = await create_test_database()
    app.dependency_overrides[get_session] = override_session
    owner_a = issue_token(private_key, "owner-a")
    owner_b = issue_token(private_key, "owner-b")
    headers_a = {"Authorization": f"Bearer {owner_a}"}
    headers_b = {"Authorization": f"Bearer {owner_b}"}
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            created = await client.post(
                "/api/v1/projects",
                json={"title": "Offline-authenticated story"},
                headers=headers_a,
            )
            assert created.status_code == 201
            project_id = created.json()["id"]
            assert created.json()["version"] == 1

            operation = {
                "operation_id": str(uuid4()),
                "base_version": 1,
                "changes": {"title": "Edited while offline"},
            }
            first = await client.post(
                f"/api/v1/sync/projects/{project_id}/operations",
                json=operation,
                headers=headers_a,
            )
            assert first.status_code == 200
            assert first.json()["project_version"] == 2
            assert first.json()["replayed"] is False

            replay = await client.post(
                f"/api/v1/sync/projects/{project_id}/operations",
                json=operation,
                headers=headers_a,
            )
            assert replay.status_code == 200
            assert replay.json()["replayed"] is True
            assert replay.json()["cursor"] == first.json()["cursor"]
            assert replay.json()["project_version"] == 2

            hidden_project = await client.get(f"/api/v1/projects/{project_id}", headers=headers_b)
            assert hidden_project.status_code == 404
            forbidden_mutation = await client.patch(
                f"/api/v1/projects/{project_id}",
                json={"title": "Owner B must not edit this"},
                headers=headers_b,
            )
            assert forbidden_mutation.status_code == 404
            hidden_feed = await client.get(
                "/api/v1/sync/projects/changes",
                headers=headers_b,
            )
            assert hidden_feed.status_code == 200
            assert hidden_feed.json()["changes"] == []
            assert hidden_feed.json()["next_cursor"] == 0

            stale = await client.post(
                f"/api/v1/sync/projects/{project_id}/operations",
                json={
                    "operation_id": str(uuid4()),
                    "base_version": 1,
                    "changes": {"title": "Stale local edit"},
                },
                headers=headers_a,
            )
            assert stale.status_code == 409
            assert stale.json()["detail"]["code"] == "project_version_conflict"
            assert stale.json()["detail"]["current_version"] == 2

            recovered = await client.post(
                f"/api/v1/sync/projects/{project_id}/operations",
                json={
                    "operation_id": str(uuid4()),
                    "base_version": 2,
                    "changes": {"title": "Conflict resolved with refreshed version"},
                },
                headers=headers_a,
            )
            assert recovered.status_code == 200
            assert recovered.json()["project_version"] == 3
            assert recovered.json()["replayed"] is False

            owner_feed = await client.get(
                "/api/v1/sync/projects/changes",
                headers=headers_a,
            )
            assert owner_feed.status_code == 200
            changes = owner_feed.json()["changes"]
            assert len(changes) == 3
            assert [change["event_type"] for change in changes] == [
                "project.created",
                "project.updated",
                "project.updated",
            ]
            assert changes[-1]["changes"]["title"] == "Conflict resolved with refreshed version"
    finally:
        app.dependency_overrides.clear()
        await engine.dispose()
