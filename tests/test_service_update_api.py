
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError

from cloudops.api.dependencies.auth import get_current_user
from cloudops.core.database import get_db
from cloudops.main import app
from cloudops.models.user import User
from cloudops.services import service as service_module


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


def make_service() -> SimpleNamespace:
    now = datetime.now(UTC)

    return SimpleNamespace(
        id=uuid4(),
        name="Payment API",
        slug="payment-api",
        description="Payment processing service",
        base_url="https://payments.example.com",
        owner_id=uuid4(),
        is_active=True,
        created_at=now,
        updated_at=now,
    )


def test_admin_can_update_service(
    make_client,
    admin_user: MagicMock,
    mock_db: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service = make_service()
    captured: dict[str, object] = {}

    def fake_update_service(**kwargs: object) -> SimpleNamespace:
        captured.update(kwargs)
        service.name = kwargs["service_data"].name
        return service

    monkeypatch.setattr(
        "cloudops.api.routes.services.update_service_configuration",
        fake_update_service,
    )

    with make_client(["ADMIN"]) as client:
        response = client.patch(
            f"/api/v1/services/{service.id}",
            json={"name": "Updated Payment API"},
        )

    assert response.status_code == 200
    assert response.json()["name"] == "Updated Payment API"
    assert captured["service_id"] == service.id
    assert captured["actor_id"] == admin_user.id

    mock_db.commit.assert_called_once()
    mock_db.refresh.assert_called_once_with(service)
    mock_db.rollback.assert_not_called()


def test_operator_can_reach_update_endpoint(
    make_client,
    admin_user: MagicMock,
    mock_db: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service = make_service()
    captured: dict[str, object] = {}

    def fake_update_service(**kwargs: object) -> SimpleNamespace:
        captured.update(kwargs)
        service.description = kwargs["service_data"].description
        return service

    monkeypatch.setattr(
        "cloudops.api.routes.services.update_service_configuration",
        fake_update_service,
    )

    with make_client(["OPERATOR"]) as client:
        response = client.patch(
            f"/api/v1/services/{service.id}",
            json={"description": "Updated by operator"},
        )

    assert response.status_code == 200
    assert response.json()["description"] == "Updated by operator"
    assert captured["actor_id"] == admin_user.id

    mock_db.commit.assert_called_once()


def test_viewer_cannot_update_service(
    make_client,
    mock_db: MagicMock,
) -> None:
    with make_client(["VIEWER"]) as client:
        response = client.patch(
            f"/api/v1/services/{uuid4()}",
            json={"name": "Unauthorized Update"},
        )

    assert response.status_code == 403
    assert response.json()["detail"] == "Insufficient permissions"

    mock_db.commit.assert_called_once()


def test_missing_service_returns_404(
    make_client,
    mock_db: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def raise_missing_service(**kwargs: object) -> None:
        raise service_module.ServiceNotFoundError()

    monkeypatch.setattr(
        "cloudops.api.routes.services.update_service_configuration",
        raise_missing_service,
    )

    with make_client(["ADMIN"]) as client:
        response = client.patch(
            f"/api/v1/services/{uuid4()}",
            json={"name": "Updated API"},
        )

    assert response.status_code == 404
    assert response.json()["detail"] == "Service not found."

    mock_db.rollback.assert_called_once()
    mock_db.commit.assert_not_called()


def test_unassigned_operator_receives_403(
    make_client,
    mock_db: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def raise_forbidden(**kwargs: object) -> None:
        raise service_module.ServiceUpdateForbiddenError()

    monkeypatch.setattr(
        "cloudops.api.routes.services.update_service_configuration",
        raise_forbidden,
    )

    with make_client(["OPERATOR"]) as client:
        response = client.patch(
            f"/api/v1/services/{uuid4()}",
            json={"name": "Unauthorized Update"},
        )

    assert response.status_code == 403
    assert response.json()["detail"] == (
        "You are not authorized to update this service."
    )

    mock_db.rollback.assert_called_once()
    mock_db.commit.assert_not_called()


def test_duplicate_slug_returns_409(
    make_client,
    mock_db: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def raise_duplicate(**kwargs: object) -> None:
        raise service_module.ServiceSlugAlreadyExistsError()

    monkeypatch.setattr(
        "cloudops.api.routes.services.update_service_configuration",
        raise_duplicate,
    )

    with make_client(["ADMIN"]) as client:
        response = client.patch(
            f"/api/v1/services/{uuid4()}",
            json={"slug": "existing-service"},
        )

    assert response.status_code == 409
    assert response.json()["detail"] == (
        "A service with this slug already exists."
    )

    mock_db.rollback.assert_called_once()
    mock_db.commit.assert_not_called()


def test_integrity_error_rolls_back_update(
    make_client,
    mock_db: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def raise_integrity_error(**kwargs: object) -> None:
        raise IntegrityError(
            "UPDATE",
            {},
            Exception("constraint violation"),
        )

    monkeypatch.setattr(
        "cloudops.api.routes.services.update_service_configuration",
        raise_integrity_error,
    )

    with make_client(["ADMIN"]) as client:
        response = client.patch(
            f"/api/v1/services/{uuid4()}",
            json={"name": "Updated API"},
        )

    assert response.status_code == 409

    mock_db.rollback.assert_called_once()
    mock_db.commit.assert_not_called()


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"name": None},
        {"name": ""},
        {"slug": None},
        {"base_url": None},
        {"base_url": "not-a-valid-url"},
    ],
)
def test_invalid_update_payload_returns_422(
    payload: dict[str, object],
    make_client,
    mock_db: MagicMock,
) -> None:
    with make_client(["ADMIN"]) as client:
        response = client.patch(
            f"/api/v1/services/{uuid4()}",
            json=payload,
        )

    assert response.status_code == 422
    mock_db.commit.assert_not_called()
