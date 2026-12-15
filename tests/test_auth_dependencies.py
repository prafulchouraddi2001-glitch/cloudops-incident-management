from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from fastapi import HTTPException

from cloudops.api.dependencies.auth import (
    get_bearer_token,
    get_current_user,
    require_roles,
)
from cloudops.core.security import create_access_token
from cloudops.models.user import User


def test_get_current_user_success() -> None:
    user_id = uuid4()
    user = MagicMock(spec=User)
    user.id = user_id
    user.is_active = True

    db = MagicMock()
    db.scalar.return_value = user

    token = create_access_token(str(user_id))

    result = get_current_user(token=token, db=db)

    assert result is user


def test_get_current_user_rejects_invalid_token(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db = MagicMock()
    create_audit = MagicMock()

    monkeypatch.setattr(
        "cloudops.api.dependencies.auth.create_audit_log",
        create_audit,
    )

    with pytest.raises(HTTPException) as exc_info:
        get_current_user(token="invalid.token", db=db)

    assert exc_info.value.status_code == 401
    db.scalar.assert_not_called()

    create_audit.assert_called_once_with(
        db=db,
        actor_id=None,
        action="AUTHENTICATION_TOKEN_REJECTED",
        resource_type="USER",
        resource_id=None,
        metadata={"reason": "INVALID_OR_EXPIRED_TOKEN"},
    )

    db.commit.assert_called_once()


def test_get_current_user_rejects_missing_or_inactive_user(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user_id = uuid4()
    db = MagicMock()
    db.scalar.return_value = None
    create_audit = MagicMock()

    monkeypatch.setattr(
        "cloudops.api.dependencies.auth.create_audit_log",
        create_audit,
    )

    token = create_access_token(str(user_id))

    with pytest.raises(HTTPException) as exc_info:
        get_current_user(token=token, db=db)

    assert exc_info.value.status_code == 401

    create_audit.assert_called_once_with(
        db=db,
        actor_id=None,
        action="AUTHENTICATION_TOKEN_REJECTED",
        resource_type="USER",
        resource_id=user_id,
        metadata={"reason": "USER_NOT_FOUND_OR_INACTIVE"},
    )

    db.commit.assert_called_once()


def test_require_roles_allows_authorized_user() -> None:
    user = MagicMock(spec=User)
    user.id = uuid4()

    db = MagicMock()
    db.scalars.return_value.all.return_value = ["ADMIN"]

    role_checker = require_roles("ADMIN")

    result = role_checker(current_user=user, db=db)

    assert result is user


def test_require_roles_rejects_unauthorized_user(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user = MagicMock(spec=User)
    user.id = uuid4()

    db = MagicMock()
    db.scalars.return_value.all.return_value = ["VIEWER"]

    create_audit = MagicMock()
    monkeypatch.setattr(
        "cloudops.api.dependencies.auth.create_audit_log",
        create_audit,
    )

    role_checker = require_roles("ADMIN")

    with pytest.raises(HTTPException) as exc_info:
        role_checker(current_user=user, db=db)

    assert exc_info.value.status_code == 403

    create_audit.assert_called_once_with(
        db=db,
        actor_id=user.id,
        action="AUTHORIZATION_FAILED",
        resource_type="USER",
        resource_id=user.id,
        metadata={
            "user_roles": ["VIEWER"],
            "required_roles": ["ADMIN"],
        },
    )

    db.commit.assert_called_once()


def test_get_bearer_token_rejects_missing_credentials(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db = MagicMock()
    create_audit = MagicMock()

    monkeypatch.setattr(
        "cloudops.api.dependencies.auth.create_audit_log",
        create_audit,
    )

    with pytest.raises(HTTPException) as exc_info:
        get_bearer_token(credentials=None, db=db)

    assert exc_info.value.status_code == 401

    create_audit.assert_called_once_with(
        db=db,
        actor_id=None,
        action="AUTHENTICATION_TOKEN_REJECTED",
        resource_type="USER",
        resource_id=None,
        metadata={"reason": "MISSING_OR_INVALID_BEARER_CREDENTIALS"},
    )

    db.commit.assert_called_once()


def test_get_current_user_rejects_non_string_subject(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db = MagicMock()
    create_audit = MagicMock()

    monkeypatch.setattr(
        "cloudops.api.dependencies.auth.decode_access_token",
        lambda _: {"sub": 12345},
    )
    monkeypatch.setattr(
        "cloudops.api.dependencies.auth.create_audit_log",
        create_audit,
    )

    with pytest.raises(HTTPException) as exc_info:
        get_current_user(token="test-token", db=db)

    assert exc_info.value.status_code == 401

    create_audit.assert_called_once_with(
        db=db,
        actor_id=None,
        action="AUTHENTICATION_TOKEN_REJECTED",
        resource_type="USER",
        resource_id=None,
        metadata={"reason": "INVALID_OR_EXPIRED_TOKEN"},
    )

    db.commit.assert_called_once()
    db.scalar.assert_not_called()
