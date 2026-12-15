
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from cloudops.api.dependencies.auth import get_current_user
from cloudops.core.database import get_db
from cloudops.main import app
from cloudops.models.user import User
from cloudops.services import service_operator_assignment as assignment_module


@pytest.fixture
def admin_user() -> MagicMock:
    user = MagicMock(spec=User)
    user.id = uuid4()
    return user


@pytest.fixture
def mock_db() -> MagicMock:
    return MagicMock()


@pytest.fixture
def make_client(admin_user: MagicMock, mock_db: MagicMock):
    def create_client(roles: list[str]) -> TestClient:
        mock_db.scalars.return_value.all.return_value = roles

        app.dependency_overrides[get_current_user] = lambda: admin_user
        app.dependency_overrides[get_db] = lambda: mock_db

        return TestClient(app)

    yield create_client

    app.dependency_overrides.clear()


def make_assignment(
    service_id: object,
    operator_id: object,
    assigned_by: object,
) -> SimpleNamespace:
    return SimpleNamespace(
        service_id=service_id,
        operator_id=operator_id,
        assigned_by=assigned_by,
        created_at=datetime.now(UTC),
    )


def test_admin_can_assign_operator(
    make_client,
    admin_user: MagicMock,
    mock_db: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service_id = uuid4()
    operator_id = uuid4()
    assignment = make_assignment(
        service_id,
        operator_id,
        admin_user.id,
    )

    captured: dict[str, object] = {}

    def fake_assign_operator(**kwargs: object) -> SimpleNamespace:
        captured.update(kwargs)
        return assignment

    monkeypatch.setattr(
        "cloudops.api.routes.services.assign_operator",
        fake_assign_operator,
    )

    with make_client(["ADMIN"]) as client:
        response = client.post(
            f"/api/v1/services/{service_id}/operators/{operator_id}"
        )

    assert response.status_code == 201
    assert response.json()["service_id"] == str(service_id)
    assert response.json()["operator_id"] == str(operator_id)
    assert captured["assigned_by"] == admin_user.id

    mock_db.commit.assert_called_once()
    mock_db.refresh.assert_called_once_with(assignment)


@pytest.mark.parametrize("role", ["OPERATOR", "VIEWER"])
@pytest.mark.parametrize(
    "method",
    ["post", "get", "delete"],
)
def test_non_admin_cannot_manage_operator_assignments(
    role: str,
    method: str,
    make_client,
    mock_db: MagicMock,
) -> None:
    service_id = uuid4()
    operator_id = uuid4()

    with make_client([role]) as client:
        if method == "get":
            response = client.get(
                f"/api/v1/services/{service_id}/operators"
            )
        else:
            response = getattr(client, method)(
                f"/api/v1/services/{service_id}/operators/{operator_id}"
            )

    assert response.status_code == 403
    assert response.json()["detail"] == "Insufficient permissions"

    mock_db.commit.assert_called_once()


def test_admin_can_list_service_operators(
    make_client,
    admin_user: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service_id = uuid4()
    operator_id = uuid4()

    assignment = make_assignment(
        service_id,
        operator_id,
        admin_user.id,
    )

    monkeypatch.setattr(
        "cloudops.api.routes.services.list_service_operators",
        lambda db, service_id: [assignment],
    )

    with make_client(["ADMIN"]) as client:
        response = client.get(
            f"/api/v1/services/{service_id}/operators"
        )

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["operator_id"] == str(operator_id)


def test_admin_can_remove_operator_assignment(
    make_client,
    admin_user: MagicMock,
    mock_db: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service_id = uuid4()
    operator_id = uuid4()
    captured: dict[str, object] = {}

    def fake_remove_operator_assignment(**kwargs: object) -> None:
        captured.update(kwargs)

    monkeypatch.setattr(
        "cloudops.api.routes.services.remove_operator_assignment",
        fake_remove_operator_assignment,
    )

    with make_client(["ADMIN"]) as client:
        response = client.delete(
            f"/api/v1/services/{service_id}/operators/{operator_id}"
        )

    assert response.status_code == 204
    assert response.content == b""
    assert captured["service_id"] == service_id
    assert captured["operator_id"] == operator_id
    assert captured["removed_by"] == admin_user.id

    mock_db.commit.assert_called_once()


def test_duplicate_assignment_returns_conflict(
    make_client,
    mock_db: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def raise_duplicate(**kwargs: object) -> None:
        raise assignment_module.AssignmentAlreadyExistsError()

    monkeypatch.setattr(
        "cloudops.api.routes.services.assign_operator",
        raise_duplicate,
    )

    with make_client(["ADMIN"]) as client:
        response = client.post(
            f"/api/v1/services/{uuid4()}/operators/{uuid4()}"
        )

    assert response.status_code == 409
    assert response.json()["detail"] == (
        "This operator is already assigned to the service."
    )

    mock_db.rollback.assert_called_once()
    mock_db.commit.assert_not_called()


def test_missing_service_returns_404(
    make_client,
    mock_db: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def raise_missing_service(*args: object, **kwargs: object) -> None:
        raise assignment_module.ServiceNotFoundError()

    monkeypatch.setattr(
        "cloudops.api.routes.services.assign_operator",
        raise_missing_service,
    )

    with make_client(["ADMIN"]) as client:
        response = client.post(
            f"/api/v1/services/{uuid4()}/operators/{uuid4()}"
        )

    assert response.status_code == 404
    assert response.json()["detail"] == "Service not found."

    mock_db.rollback.assert_called_once()


def test_user_without_operator_role_returns_422(
    make_client,
    mock_db: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def raise_invalid_role(*args: object, **kwargs: object) -> None:
        raise assignment_module.UserIsNotOperatorError()

    monkeypatch.setattr(
        "cloudops.api.routes.services.assign_operator",
        raise_invalid_role,
    )

    with make_client(["ADMIN"]) as client:
        response = client.post(
            f"/api/v1/services/{uuid4()}/operators/{uuid4()}"
        )

    assert response.status_code == 422
    assert response.json()["detail"] == (
        "The selected user does not have the OPERATOR role."
    )

    mock_db.rollback.assert_called_once()


def test_removing_missing_assignment_returns_404(
    make_client,
    mock_db: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def raise_missing_assignment(
        *args: object,
        **kwargs: object,
    ) -> None:
        raise assignment_module.AssignmentNotFoundError()

    monkeypatch.setattr(
        "cloudops.api.routes.services.remove_operator_assignment",
        raise_missing_assignment,
    )

    with make_client(["ADMIN"]) as client:
        response = client.delete(
            f"/api/v1/services/{uuid4()}/operators/{uuid4()}"
        )

    assert response.status_code == 404
    assert response.json()["detail"] == (
        "The operator is not assigned to this service."
    )

    mock_db.rollback.assert_called_once()
