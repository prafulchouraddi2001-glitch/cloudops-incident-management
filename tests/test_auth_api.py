from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from cloudops.core.database import get_db
from cloudops.main import app


def test_registration_response_does_not_expose_password_fields(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db = MagicMock()
    user = SimpleNamespace(
        id=uuid4(),
        email="security-test@example.com",
        full_name="Security Test",
        is_active=True,
        password_hash="$argon2id$test-hash-value",
    )

    def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db

    monkeypatch.setattr(
        "cloudops.api.routes.auth.register_user",
        lambda db, user_data: user,
    )

    try:
        with TestClient(app) as client:
            response = client.post(
                "/api/v1/auth/register",
                json={
                    "email": "security-test@example.com",
                    "full_name": "Security Test",
                    "password": "Strong-Test-Password-123!",
                },
            )

        assert response.status_code == 201

        response_data = response.json()

        assert set(response_data) == {
            "id",
            "email",
            "full_name",
            "is_active",
        }
        assert "password" not in response_data
        assert "password_hash" not in response_data
        assert user.password_hash not in response.text

        db.commit.assert_called_once()
        db.refresh.assert_called_once_with(user)

    finally:
        app.dependency_overrides.clear()


def test_failed_login_creates_audit_log(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db = MagicMock()

    def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db

    def mock_login_user(**kwargs):
        from cloudops.services.auth import InvalidCredentialsError

        raise InvalidCredentialsError("Invalid email or password.")

    monkeypatch.setattr(
        "cloudops.api.routes.auth.login_user",
        mock_login_user,
    )

    try:
        with TestClient(app) as client:
            response = client.post(
                "/api/v1/auth/login",
                json={
                    "email": "unknown@example.com",
                    "password": "Wrong-Password-123!",
                },
            )

        assert response.status_code == 401
        assert response.json()["detail"] == "Invalid email or password."

        db.rollback.assert_not_called()
        db.commit.assert_called_once()

    finally:
        app.dependency_overrides.clear()


@pytest.mark.parametrize(
    ("error", "action", "reason"),
    [
        (
            "reuse",
            "REFRESH_TOKEN_REUSE_DETECTED",
            "REVOKED_TOKEN_REUSED",
        ),
        (
            "invalid",
            "REFRESH_TOKEN_REFRESH_FAILED",
            "INVALID_OR_EXPIRED_TOKEN",
        ),
    ],
)
def test_failed_refresh_creates_audit_log(
    monkeypatch: pytest.MonkeyPatch,
    error: str,
    action: str,
    reason: str,
) -> None:
    from cloudops.services.auth import (
        InvalidRefreshTokenError,
        RefreshTokenReuseError,
    )

    db = MagicMock()

    def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db

    def mock_refresh_user_tokens(**kwargs):
        if error == "reuse":
            raise RefreshTokenReuseError("Token reuse detected.")

        raise InvalidRefreshTokenError("Invalid refresh token.")

    monkeypatch.setattr(
        "cloudops.api.routes.auth.refresh_user_tokens",
        mock_refresh_user_tokens,
    )

    try:
        with TestClient(app) as client:
            response = client.post(
                "/api/v1/auth/refresh",
                json={"refresh_token": "test-refresh-token"},
            )

        assert response.status_code == 401

        db.commit.assert_called_once()
        db.rollback.assert_not_called()

    finally:
        app.dependency_overrides.clear()
