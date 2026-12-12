"""OIDC authentication dependency tests without external Firebase credentials."""

from typing import Any

import jwt
import pytest
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials

from app.core import auth


class FakeSession:
    """Small async-session double for exercising user provisioning."""

    def __init__(self, existing_user: Any = None) -> None:
        self.existing_user = existing_user
        self.added_user: Any = None
        self.committed = False
        self.refreshed = False

    async def scalar(self, statement: Any) -> Any:
        del statement
        return self.existing_user

    def add(self, user: Any) -> None:
        self.added_user = user

    async def commit(self) -> None:
        self.committed = True

    async def refresh(self, user: Any) -> None:
        assert user is self.added_user or user is self.existing_user
        self.refreshed = True


def bearer(token: str = "test-token") -> HTTPAuthorizationCredentials:
    return HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)


def configure_oidc(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(auth.settings, "oidc_issuer", "https://securetoken.google.com/aidrama-98206")
    monkeypatch.setattr(auth.settings, "oidc_audience", "aidrama-98206")
    monkeypatch.setattr(
        auth.settings,
        "oidc_jwks_url",
        "https://www.googleapis.com/service_accounts/v1/jwk/securetoken@system.gserviceaccount.com",
    )


@pytest.mark.anyio
async def test_missing_bearer_token_fails_with_401() -> None:
    with pytest.raises(HTTPException) as error:
        await auth.get_current_user(credentials=None, session=FakeSession())

    assert error.value.status_code == 401
    assert error.value.headers == {"WWW-Authenticate": "Bearer"}


@pytest.mark.anyio
async def test_unconfigured_oidc_fails_closed_with_503(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(auth.settings, "oidc_issuer", None)
    monkeypatch.setattr(auth.settings, "oidc_audience", None)
    monkeypatch.setattr(auth.settings, "oidc_jwks_url", None)

    with pytest.raises(HTTPException) as error:
        await auth.get_current_user(credentials=bearer(), session=FakeSession())

    assert error.value.status_code == 503


@pytest.mark.anyio
async def test_invalid_or_expired_token_is_rejected(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    configure_oidc(monkeypatch)

    def reject_token(token: str) -> dict[str, Any]:
        del token
        raise jwt.InvalidTokenError("invalid signature")

    monkeypatch.setattr(auth, "_decode_access_token", reject_token)

    with pytest.raises(HTTPException) as error:
        await auth.get_current_user(credentials=bearer(), session=FakeSession())

    assert error.value.status_code == 401
    assert error.value.headers == {"WWW-Authenticate": "Bearer"}


@pytest.mark.anyio
async def test_valid_firebase_uid_provisions_local_user(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    configure_oidc(monkeypatch)
    monkeypatch.setattr(
        auth,
        "_decode_access_token",
        lambda token: {
            "sub": "firebase-user-123",
            "email": "writer@example.test",
            "name": "Drama Writer",
        },
    )
    session = FakeSession()

    user = await auth.get_current_user(credentials=bearer(), session=session)

    assert user is session.added_user
    assert user.oidc_subject == "firebase-user-123"
    assert user.email == "writer@example.test"
    assert user.display_name == "Drama Writer"
    assert session.committed
    assert session.refreshed


@pytest.mark.anyio
async def test_existing_user_is_updated_by_oidc_subject(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    configure_oidc(monkeypatch)
    monkeypatch.setattr(
        auth,
        "_decode_access_token",
        lambda token: {
            "sub": "firebase-user-123",
            "email": "updated@example.test",
            "name": "Updated Writer",
        },
    )

    from app.models.user import User

    existing = User(
        oidc_subject="firebase-user-123",
        email="old@example.test",
        display_name="Old Writer",
    )
    session = FakeSession(existing_user=existing)

    user = await auth.get_current_user(credentials=bearer(), session=session)

    assert user is existing
    assert user.oidc_subject == "firebase-user-123"
    assert user.email == "updated@example.test"
    assert user.display_name == "Updated Writer"
    assert session.added_user is None
    assert session.committed
    assert session.refreshed


@pytest.mark.anyio
async def test_invalid_subject_is_rejected(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    configure_oidc(monkeypatch)
    monkeypatch.setattr(auth, "_decode_access_token", lambda token: {"sub": ""})

    with pytest.raises(HTTPException) as error:
        await auth.get_current_user(credentials=bearer(), session=FakeSession())

    assert error.value.status_code == 401
