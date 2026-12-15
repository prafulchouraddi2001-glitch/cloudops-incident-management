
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
from cloudops.services.service import (
    ServiceNotFoundError as ServiceLifecycleNotFoundError,
)
from cloudops.services.service import (
    ServiceSlugAlreadyExistsError,
)


@pytest.fixture
def admin_user() -> MagicMock:
    user = MagicMock(spec=User)
    user.id = uuid4()
    return user


@pytest.fixture
def mock_db() -> MagicMock:
    return MagicMock()


@pytest.fixture
def make_client(
    admin_user: MagicMock,
    mock_db: MagicMock,
):
    def create_client(roles: list[str]) -> TestClient:
        mock_db.scalars.return_value.all.return_value = roles

        app.dependency_overrides[get_current_user] = lambda: admin_user
        app.dependency_overrides[get_db] = lambda: mock_db

        return TestClient(app)

    yield create_client

    app.dependency_overrides.clear()


def make_service(owner_id: object) -> SimpleNamespace:
    now = datetime.now(UTC)

    return SimpleNamespace(
        id=uuid4(),
        name="Payment API",
        slug="payment-api",
        description="Payment processing service",
        base_url="https://payments.example.com",
        owner_id=owner_id,
        is_active=True,
        created_at=now,
        updated_at=now,
    )


def test_admin_can_register_service(
    make_client,
    admin_user: MagicMock,
    mock_db: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service = make_service(admin_user.id)
    captured: dict[str, object] = {}

    def fake_register_service(
        db: object,
        service_data: object,
        owner_id: object,
    ) -> SimpleNamespace:
        captured["owner_id"] = owner_id
        return service

    monkeypatch.setattr(
        "cloudops.api.routes.services.register_service",
        fake_register_service,
    )

    with make_client(["ADMIN"]) as client:
        response = client.post(
            "/api/v1/services",
            json={
                "name": "Payment API",
                "slug": "payment-api",
                "description": "Payment processing service",
                "base_url": "https://payments.example.com",
            },
        )

    assert response.status_code == 201
    assert response.json()["id"] == str(service.id)
    assert response.json()["owner_id"] == str(admin_user.id)
    assert captured["owner_id"] == admin_user.id

    mock_db.commit.assert_called_once()
    mock_db.refresh.assert_called_once_with(service)


@pytest.mark.parametrize("role", ["OPERATOR", "VIEWER"])
def test_non_admin_cannot_register_service(
    role: str,
    make_client,
    mock_db: MagicMock,
) -> None:
    with make_client([role]) as client:
        response = client.post(
            "/api/v1/services",
            json={
                "name": "Payment API",
                "slug": "payment-api",
                "base_url": "https://payments.example.com",
            },
        )

    assert response.status_code == 403
    assert response.json()["detail"] == "Insufficient permissions"

    mock_db.commit.assert_called_once()


def test_duplicate_service_slug_returns_conflict(
    make_client,
    mock_db: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def raise_duplicate(*args: object, **kwargs: object) -> None:
        raise ServiceSlugAlreadyExistsError()

    monkeypatch.setattr(
        "cloudops.api.routes.services.register_service",
        raise_duplicate,
    )

    with make_client(["ADMIN"]) as client:
        response = client.post(
            "/api/v1/services",
            json={
                "name": "Payment API",
                "slug": "payment-api",
                "base_url": "https://payments.example.com",
            },
        )

    assert response.status_code == 409
    assert response.json()["detail"] == (
        "A service with this slug already exists."
    )

    mock_db.rollback.assert_called_once()
    mock_db.commit.assert_not_called()


def test_service_creation_handles_integrity_error(
    make_client,
    mock_db: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def raise_integrity_error(*args: object, **kwargs: object) -> None:
        raise IntegrityError("INSERT", {}, Exception("constraint violation"))

    monkeypatch.setattr(
        "cloudops.api.routes.services.register_service",
        raise_integrity_error,
    )

    with make_client(["ADMIN"]) as client:
        response = client.post(
            "/api/v1/services",
            json={
                "name": "Payment API",
                "slug": "payment-api",
                "base_url": "https://payments.example.com",
            },
        )

    assert response.status_code == 409
    mock_db.rollback.assert_called_once()


@pytest.mark.parametrize("role", ["ADMIN", "OPERATOR", "VIEWER"])
def test_authorized_roles_can_list_services(
    role: str,
    make_client,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service = make_service(uuid4())

    monkeypatch.setattr(
        "cloudops.api.routes.services.list_services",
        lambda db, limit=100, offset=0: [service],
    )

    with make_client([role]) as client:
        response = client.get("/api/v1/services")

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["slug"] == "payment-api"

def test_list_services_uses_default_pagination(
    make_client,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, object] = {}

    def mock_list_services(db, limit=100, offset=0):
        captured["limit"] = limit
        captured["offset"] = offset
        return []

    monkeypatch.setattr(
        "cloudops.api.routes.services.list_services",
        mock_list_services,
    )

    with make_client(["ADMIN"]) as client:
        response = client.get("/api/v1/services")

    assert response.status_code == 200
    assert response.json() == []
    assert captured["limit"] == 100
    assert captured["offset"] == 0


def test_list_services_accepts_custom_pagination(
    make_client,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, object] = {}

    def mock_list_services(db, limit=100, offset=0):
        captured["limit"] = limit
        captured["offset"] = offset
        return []

    monkeypatch.setattr(
        "cloudops.api.routes.services.list_services",
        mock_list_services,
    )

    with make_client(["ADMIN"]) as client:
        response = client.get(
            "/api/v1/services?limit=25&offset=50"
        )

    assert response.status_code == 200
    assert captured["limit"] == 25
    assert captured["offset"] == 50


@pytest.mark.parametrize(
    "query",
    [
        "?limit=0",
        "?limit=501",
        "?offset=-1",
    ],
)
def test_list_services_rejects_invalid_pagination(
    query: str,
    make_client,
) -> None:
    with make_client(["ADMIN"]) as client:
        response = client.get(f"/api/v1/services{query}")

    assert response.status_code == 422

def test_service_not_found_returns_404(
    make_client,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "cloudops.api.routes.services.retrieve_service",
        lambda db, service_id: None,
    )

    with make_client(["ADMIN"]) as client:
        response = client.get(f"/api/v1/services/{uuid4()}")

    assert response.status_code == 404
    assert response.json()["detail"] == "Service not found."


def test_service_can_be_retrieved(
    make_client,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service = make_service(uuid4())

    monkeypatch.setattr(
        "cloudops.api.routes.services.retrieve_service",
        lambda db, service_id: service,
    )

    with make_client(["VIEWER"]) as client:
        response = client.get(f"/api/v1/services/{service.id}")

    assert response.status_code == 200
    assert response.json()["id"] == str(service.id)


def test_invalid_service_id_returns_422(make_client) -> None:
    with make_client(["ADMIN"]) as client:
        response = client.get("/api/v1/services/not-a-uuid")

    assert response.status_code == 422

def test_admin_can_deactivate_service(
    make_client,
    admin_user: MagicMock,
    mock_db: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service_id = uuid4()
    captured: dict[str, object] = {}

    def fake_deactivate_service(
        db: object,
        service_id: object,
        actor_id: object,
    ) -> None:
        captured["service_id"] = service_id
        captured["actor_id"] = actor_id

    monkeypatch.setattr(
        "cloudops.api.routes.services.deactivate_service",
        fake_deactivate_service,
    )

    with make_client(["ADMIN"]) as client:
        response = client.delete(
            f"/api/v1/services/{service_id}"
        )

    assert response.status_code == 204
    assert response.content == b""
    assert captured["service_id"] == service_id
    assert captured["actor_id"] == admin_user.id

    mock_db.commit.assert_called_once()


@pytest.mark.parametrize("role", ["OPERATOR", "VIEWER"])
def test_non_admin_cannot_deactivate_service(
    role: str,
    make_client,
    mock_db: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    deactivate_called = False

    def fake_deactivate_service(*args: object, **kwargs: object) -> None:
        nonlocal deactivate_called
        deactivate_called = True

    monkeypatch.setattr(
        "cloudops.api.routes.services.deactivate_service",
        fake_deactivate_service,
    )

    with make_client([role]) as client:
        response = client.delete(
            f"/api/v1/services/{uuid4()}"
        )

    assert response.status_code == 403
    assert deactivate_called is False
    mock_db.commit.assert_called_once()


def test_deactivating_nonexistent_service_returns_404(
    make_client,
    mock_db: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def raise_not_found(*args: object, **kwargs: object) -> None:
        raise ServiceLifecycleNotFoundError("Service not found.")

    monkeypatch.setattr(
        "cloudops.api.routes.services.deactivate_service",
        raise_not_found,
    )

    with make_client(["ADMIN"]) as client:
        response = client.delete(
            f"/api/v1/services/{uuid4()}"
        )

    assert response.status_code == 404
    assert response.json()["detail"] == "Service not found."

    mock_db.rollback.assert_called_once()
    mock_db.commit.assert_not_called()

def test_admin_can_reactivate_service(
    make_client,
    admin_user: MagicMock,
    mock_db: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service = make_service(admin_user.id)
    service.is_active = False
    captured: dict[str, object] = {}

    def fake_reactivate_service(
        db: object,
        service_id: object,
        actor_id: object,
    ) -> SimpleNamespace:
        captured["service_id"] = service_id
        captured["actor_id"] = actor_id
        service.is_active = True
        return service

    monkeypatch.setattr(
        "cloudops.api.routes.services.reactivate_service",
        fake_reactivate_service,
    )

    with make_client(["ADMIN"]) as client:
        response = client.post(
            f"/api/v1/services/{service.id}/reactivate"
        )

    assert response.status_code == 200
    assert response.json()["id"] == str(service.id)
    assert response.json()["is_active"] is True
    assert captured["service_id"] == service.id
    assert captured["actor_id"] == admin_user.id

    mock_db.commit.assert_called_once()
    mock_db.refresh.assert_called_once_with(service)


@pytest.mark.parametrize("role", ["OPERATOR", "VIEWER"])
def test_non_admin_cannot_reactivate_service(
    role: str,
    make_client,
    mock_db: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    reactivate_called = False

    def fake_reactivate_service(*args: object, **kwargs: object) -> None:
        nonlocal reactivate_called
        reactivate_called = True

    monkeypatch.setattr(
        "cloudops.api.routes.services.reactivate_service",
        fake_reactivate_service,
    )

    with make_client([role]) as client:
        response = client.post(
            f"/api/v1/services/{uuid4()}/reactivate"
        )

    assert response.status_code == 403
    assert reactivate_called is False
    mock_db.commit.assert_called_once()


def test_reactivating_nonexistent_service_returns_404(
    make_client,
    mock_db: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def raise_not_found(*args: object, **kwargs: object) -> None:
        raise ServiceLifecycleNotFoundError("Service not found.")

    monkeypatch.setattr(
        "cloudops.api.routes.services.reactivate_service",
        raise_not_found,
    )

    with make_client(["ADMIN"]) as client:
        response = client.post(
            f"/api/v1/services/{uuid4()}/reactivate"
        )

    assert response.status_code == 404
    assert response.json()["detail"] == "Service not found."

    mock_db.rollback.assert_called_once()
    mock_db.commit.assert_not_called()


def test_reactivation_returns_active_service(
    make_client,
    admin_user: MagicMock,
    mock_db: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service = make_service(admin_user.id)
    service.is_active = False

    def fake_reactivate_service(
        db: object,
        service_id: object,
        actor_id: object,
    ) -> SimpleNamespace:
        service.is_active = True
        return service

    monkeypatch.setattr(
        "cloudops.api.routes.services.reactivate_service",
        fake_reactivate_service,
    )

    with make_client(["ADMIN"]) as client:
        response = client.post(
            f"/api/v1/services/{service.id}/reactivate"
        )

    assert response.status_code == 200
    assert response.json()["is_active"] is True