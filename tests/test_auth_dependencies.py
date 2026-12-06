from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from fastapi import HTTPException

from cloudops.api.dependencies.auth import get_current_user, require_roles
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


def test_get_current_user_rejects_invalid_token() -> None:
    db = MagicMock()

    with pytest.raises(HTTPException) as exc_info:
        get_current_user(token="invalid.token", db=db)

    assert exc_info.value.status_code == 401
    db.scalar.assert_not_called()


def test_get_current_user_rejects_missing_or_inactive_user() -> None:
    db = MagicMock()
    db.scalar.return_value = None

    token = create_access_token(str(uuid4()))

    with pytest.raises(HTTPException) as exc_info:
        get_current_user(token=token, db=db)

    assert exc_info.value.status_code == 401


def test_require_roles_allows_authorized_user() -> None:
    user = MagicMock(spec=User)
    user.id = uuid4()

    db = MagicMock()
    db.scalars.return_value.all.return_value = ["ADMIN"]

    role_checker = require_roles("ADMIN")

    result = role_checker(current_user=user, db=db)

    assert result is user


def test_require_roles_rejects_unauthorized_user() -> None:
    user = MagicMock(spec=User)
    user.id = uuid4()

    db = MagicMock()
    db.scalars.return_value.all.return_value = ["VIEWER"]

    role_checker = require_roles("ADMIN")

    with pytest.raises(HTTPException) as exc_info:
        role_checker(current_user=user, db=db)

    assert exc_info.value.status_code == 403