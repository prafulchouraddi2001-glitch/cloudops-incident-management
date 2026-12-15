from datetime import UTC, datetime
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from cloudops.api.dependencies.auth import get_current_user
from cloudops.core.database import get_db
from cloudops.main import app
from cloudops.models.user import User
from cloudops.schemas.users import (
    AdminUserListResponse,
    AdminUserResponse,
)


@pytest.fixture
def mock_db():
    return MagicMock()


@pytest.fixture
def admin_user():
    user = MagicMock(spec=User)
    user.id = uuid4()
    return user


@pytest.fixture
def client_factory(mock_db, admin_user):
    def create_client(roles):
        mock_db.scalars.return_value.all.return_value = roles
        app.dependency_overrides[get_current_user] = lambda: admin_user
        app.dependency_overrides[get_db] = lambda: mock_db
        return TestClient(app)

    yield create_client
    app.dependency_overrides.clear()


def make_admin_user():
    now = datetime.now(UTC)
    return AdminUserResponse(
        id=uuid4(),
        email="praful@example.com",
        full_name="Praful Chouraddi",
        is_active=True,
        roles=["VIEWER"],
        created_at=now,
        updated_at=now,
    )


def make_admin_user_list(user=None):
    item = user or make_admin_user()
    return AdminUserListResponse(
        items=[item],
        total=1,
        limit=50,
        offset=0,
    )


def test_list_users_success(client_factory, mock_db, admin_user, monkeypatch):
    result = make_admin_user_list()
    captured = {}

    def mock_list_admin_users(**kwargs):
        captured.update(kwargs)
        return result

    monkeypatch.setattr(
        "cloudops.api.routes.users.list_admin_users",
        mock_list_admin_users,
    )

    client = client_factory(["ADMIN"])
    response = client.get("/api/v1/users")

    assert response.status_code == 200
    assert response.json()["total"] == 1
    assert response.json()["items"][0]["email"] == "praful@example.com"
    assert captured["db"] is mock_db
    assert captured["actor_id"] == admin_user.id
    assert captured["limit"] == 50
    assert captured["offset"] == 0
    mock_db.commit.assert_called_once()
    mock_db.rollback.assert_not_called()


def test_list_users_with_filters(client_factory, monkeypatch):
    result = make_admin_user_list()
    captured = {}

    def mock_list_admin_users(**kwargs):
        captured.update(kwargs)
        return result

    monkeypatch.setattr(
        "cloudops.api.routes.users.list_admin_users",
        mock_list_admin_users,
    )

    client = client_factory(["ADMIN"])
    response = client.get(
        "/api/v1/users",
        params={
            "limit": 25,
            "offset": 10,
            "is_active": "false",
            "search": "praful",
        },
    )

    assert response.status_code == 200
    assert captured["limit"] == 25
    assert captured["offset"] == 10
    assert captured["is_active"] is False
    assert captured["search"] == "praful"


@pytest.mark.parametrize(
    "params",
    [
        {"limit": 0},
        {"limit": 201},
        {"offset": -1},
    ],
)
def test_list_users_rejects_invalid_pagination(client_factory, params):
    client = client_factory(["ADMIN"])

    response = client.get("/api/v1/users", params=params)

    assert response.status_code == 422


def test_get_user_success(client_factory, mock_db, admin_user, monkeypatch):
    user = make_admin_user()
    captured = {}

    def mock_get_admin_user(**kwargs):
        captured.update(kwargs)
        return user

    monkeypatch.setattr(
        "cloudops.api.routes.users.get_admin_user",
        mock_get_admin_user,
    )

    client = client_factory(["ADMIN"])
    response = client.get(f"/api/v1/users/{user.id}")

    assert response.status_code == 200
    assert response.json()["id"] == str(user.id)
    assert captured["db"] is mock_db
    assert captured["user_id"] == user.id
    assert captured["actor_id"] == admin_user.id
    mock_db.commit.assert_called_once()
    mock_db.rollback.assert_not_called()


def test_get_user_not_found(client_factory, mock_db, monkeypatch):
    from cloudops.services.user import UserNotFoundError

    def mock_get_admin_user(**kwargs):
        raise UserNotFoundError("User not found.")

    monkeypatch.setattr(
        "cloudops.api.routes.users.get_admin_user",
        mock_get_admin_user,
    )

    client = client_factory(["ADMIN"])
    response = client.get(f"/api/v1/users/{uuid4()}")

    assert response.status_code == 404
    assert response.json()["detail"] == "User not found."
    mock_db.rollback.assert_called_once()
    mock_db.commit.assert_not_called()


def test_update_user_success(client_factory, mock_db, admin_user, monkeypatch):
    user = make_admin_user()
    captured = {}

    def mock_update_admin_user(**kwargs):
        captured.update(kwargs)
        return user

    monkeypatch.setattr(
        "cloudops.api.routes.users.update_admin_user",
        mock_update_admin_user,
    )

    client = client_factory(["ADMIN"])
    response = client.patch(
        f"/api/v1/users/{user.id}",
        json={"full_name": "Updated Name"},
    )

    assert response.status_code == 200
    assert response.json()["id"] == str(user.id)
    assert captured["db"] is mock_db
    assert captured["user_id"] == user.id
    assert captured["actor_id"] == admin_user.id
    assert captured["user_data"].full_name == "Updated Name"
    mock_db.commit.assert_called_once()
    mock_db.rollback.assert_not_called()


def test_update_user_email_conflict(client_factory, mock_db, monkeypatch):
    from cloudops.services.user import EmailAlreadyInUseError

    def mock_update_admin_user(**kwargs):
        raise EmailAlreadyInUseError("Email already in use.")

    monkeypatch.setattr(
        "cloudops.api.routes.users.update_admin_user",
        mock_update_admin_user,
    )

    client = client_factory(["ADMIN"])
    response = client.patch(
        f"/api/v1/users/{uuid4()}",
        json={"email": "taken@example.com"},
    )

    assert response.status_code == 409
    assert response.json()["detail"] == (
        "An account with this email address already exists."
    )
    mock_db.rollback.assert_called_once()


def test_update_user_not_found(client_factory, mock_db, monkeypatch):
    from cloudops.services.user import UserNotFoundError

    def mock_update_admin_user(**kwargs):
        raise UserNotFoundError("User not found.")

    monkeypatch.setattr(
        "cloudops.api.routes.users.update_admin_user",
        mock_update_admin_user,
    )

    client = client_factory(["ADMIN"])
    response = client.patch(
        f"/api/v1/users/{uuid4()}",
        json={"full_name": "Updated Name"},
    )

    assert response.status_code == 404
    mock_db.rollback.assert_called_once()


def test_update_user_rejects_empty_update(client_factory):
    client = client_factory(["ADMIN"])

    response = client.patch(
        f"/api/v1/users/{uuid4()}",
        json={},
    )

    assert response.status_code == 422


def test_update_user_status_success(
    client_factory,
    mock_db,
    admin_user,
    monkeypatch,
):
    user = make_admin_user()
    captured = {}

    def mock_update_status(**kwargs):
        captured.update(kwargs)
        return user

    monkeypatch.setattr(
        "cloudops.api.routes.users.update_admin_user_status",
        mock_update_status,
    )

    client = client_factory(["ADMIN"])
    response = client.patch(
        f"/api/v1/users/{user.id}/status",
        json={"is_active": False},
    )

    assert response.status_code == 200
    assert captured["db"] is mock_db
    assert captured["user_id"] == user.id
    assert captured["actor_id"] == admin_user.id
    assert captured["status_data"].is_active is False
    mock_db.commit.assert_called_once()
    mock_db.rollback.assert_not_called()


def test_update_user_status_prevents_deactivating_last_admin(
    client_factory,
    mock_db,
    monkeypatch,
):
    from cloudops.services.user import LastActiveAdminError

    def mock_update_status(**kwargs):
        raise LastActiveAdminError("Last active administrator.")

    monkeypatch.setattr(
        "cloudops.api.routes.users.update_admin_user_status",
        mock_update_status,
    )

    client = client_factory(["ADMIN"])
    response = client.patch(
        f"/api/v1/users/{uuid4()}/status",
        json={"is_active": False},
    )

    assert response.status_code == 409
    assert response.json()["detail"] == (
        "The last active administrator cannot be deactivated."
    )
    mock_db.rollback.assert_called_once()


def test_update_user_status_admin_role_not_configured(
    client_factory,
    mock_db,
    monkeypatch,
):
    from cloudops.services.user import AdminRoleNotConfiguredError

    def mock_update_status(**kwargs):
        raise AdminRoleNotConfiguredError("ADMIN role missing.")

    monkeypatch.setattr(
        "cloudops.api.routes.users.update_admin_user_status",
        mock_update_status,
    )

    client = client_factory(["ADMIN"])
    response = client.patch(
        f"/api/v1/users/{uuid4()}/status",
        json={"is_active": False},
    )

    assert response.status_code == 503
    mock_db.rollback.assert_called_once()


def test_update_user_roles_success(
    client_factory,
    mock_db,
    admin_user,
    monkeypatch,
):
    user = make_admin_user()
    captured = {}

    def mock_update_roles(**kwargs):
        captured.update(kwargs)
        return user

    monkeypatch.setattr(
        "cloudops.api.routes.users.update_admin_user_roles",
        mock_update_roles,
    )

    client = client_factory(["ADMIN"])
    response = client.put(
        f"/api/v1/users/{user.id}/roles",
        json={"roles": ["ADMIN", "OPERATOR"]},
    )

    assert response.status_code == 200
    assert captured["db"] is mock_db
    assert captured["user_id"] == user.id
    assert captured["actor_id"] == admin_user.id
    assert captured["roles_data"].roles == ["ADMIN", "OPERATOR"]
    mock_db.commit.assert_called_once()
    mock_db.rollback.assert_not_called()


def test_update_user_roles_rejects_unknown_role(
    client_factory,
    mock_db,
    monkeypatch,
):
    from cloudops.services.user import InvalidUserRolesError

    def mock_update_roles(**kwargs):
        raise InvalidUserRolesError("Unknown roles: UNKNOWN.")

    monkeypatch.setattr(
        "cloudops.api.routes.users.update_admin_user_roles",
        mock_update_roles,
    )

    client = client_factory(["ADMIN"])
    response = client.put(
        f"/api/v1/users/{uuid4()}/roles",
        json={"roles": ["UNKNOWN"]},
    )

    assert response.status_code == 422
    assert response.json()["detail"] == "Unknown roles: UNKNOWN."
    mock_db.rollback.assert_called_once()


def test_update_user_roles_prevents_removing_last_admin(
    client_factory,
    mock_db,
    monkeypatch,
):
    from cloudops.services.user import LastActiveAdminError

    def mock_update_roles(**kwargs):
        raise LastActiveAdminError("Last active administrator.")

    monkeypatch.setattr(
        "cloudops.api.routes.users.update_admin_user_roles",
        mock_update_roles,
    )

    client = client_factory(["ADMIN"])
    response = client.put(
        f"/api/v1/users/{uuid4()}/roles",
        json={"roles": ["VIEWER"]},
    )

    assert response.status_code == 409
    assert response.json()["detail"] == "Last active administrator."
    mock_db.rollback.assert_called_once()


@pytest.mark.parametrize(
    ("method", "path", "payload"),
    [
        ("GET", "/api/v1/users", None),
        ("GET", f"/api/v1/users/{uuid4()}", None),
        ("PATCH", f"/api/v1/users/{uuid4()}", {"full_name": "New Name"}),
        (
            "PATCH",
            f"/api/v1/users/{uuid4()}/status",
            {"is_active": False},
        ),
        (
            "PUT",
            f"/api/v1/users/{uuid4()}/roles",
            {"roles": ["VIEWER"]},
        ),
    ],
)
@pytest.mark.parametrize("role", ["OPERATOR", "VIEWER"])
def test_non_admin_cannot_access_user_management(
    client_factory,
    method,
    path,
    payload,
    role,
):
    client = client_factory([role])

    response = client.request(method, path, json=payload)

    assert response.status_code == 403
