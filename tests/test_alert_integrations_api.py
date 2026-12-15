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


def make_integration():
    now = datetime.now(UTC)

    return SimpleNamespace(
        id=uuid4(),
        service_id=uuid4(),
        name="Production",
        source="PROMETHEUS",
        is_active=True,
        created_by=uuid4(),
        last_used_at=None,
        revoked_at=None,
        created_at=now,
        updated_at=now,
    )


def test_create_alert_integration_success(
    client_factory,
    mock_db,
    admin_user,
    monkeypatch,
):
    integration = make_integration()
    credential = "one-time-integration-credential"
    captured = {}

    def mock_create_integration(**kwargs):
        captured.update(kwargs)
        return integration, credential

    monkeypatch.setattr(
        "cloudops.api.routes.alert_integrations.create_integration",
        mock_create_integration,
    )

    client = client_factory(["ADMIN"])

    response = client.post(
        "/api/v1/alert-integrations",
        json={
            "service_id": str(integration.service_id),
            "name": "Production",
            "source": "PROMETHEUS",
        },
    )

    assert response.status_code == 201
    assert response.json()["integration"]["id"] == str(integration.id)
    assert response.json()["credential"] == credential
    assert captured["service_id"] == integration.service_id
    assert captured["actor_id"] == admin_user.id
    mock_db.commit.assert_called_once()
    mock_db.refresh.assert_called_once_with(integration)

def test_list_alert_integrations_success(
    client_factory,
    monkeypatch,
):
    integration = make_integration()
    captured = {}

    def mock_list_integrations(**kwargs):
        captured.update(kwargs)
        return [integration]

    monkeypatch.setattr(
        "cloudops.api.routes.alert_integrations.list_integrations",
        mock_list_integrations,
    )

    client = client_factory(["ADMIN"])

    response = client.get(
        f"/api/v1/alert-integrations?service_id={integration.service_id}"
    )

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["id"] == str(integration.id)
    assert captured["service_id"] == integration.service_id

def test_list_alert_integrations_uses_default_pagination(
    client_factory,
    monkeypatch,
):
    integration = make_integration()
    captured = {}

    def mock_list_integrations(**kwargs):
        captured.update(kwargs)
        return [integration]

    monkeypatch.setattr(
        "cloudops.api.routes.alert_integrations.list_integrations",
        mock_list_integrations,
    )

    client = client_factory(["ADMIN"])

    response = client.get(
        f"/api/v1/alert-integrations?service_id={integration.service_id}"
    )

    assert response.status_code == 200
    assert captured["limit"] == 100
    assert captured["offset"] == 0


def test_list_alert_integrations_accepts_custom_pagination(
    client_factory,
    monkeypatch,
):
    integration = make_integration()
    captured = {}

    def mock_list_integrations(**kwargs):
        captured.update(kwargs)
        return [integration]

    monkeypatch.setattr(
        "cloudops.api.routes.alert_integrations.list_integrations",
        mock_list_integrations,
    )

    client = client_factory(["ADMIN"])

    response = client.get(
        f"/api/v1/alert-integrations"
        f"?service_id={integration.service_id}&limit=25&offset=50"
    )

    assert response.status_code == 200
    assert captured["limit"] == 25
    assert captured["offset"] == 50


@pytest.mark.parametrize(
    "pagination",
    [
        "limit=0",
        "limit=501",
        "offset=-1",
    ],
)
def test_list_alert_integrations_rejects_invalid_pagination(
    pagination,
    client_factory,
):
    client = client_factory(["ADMIN"])

    response = client.get(
        f"/api/v1/alert-integrations"
        f"?service_id={uuid4()}&{pagination}"
    )

    assert response.status_code == 422

def test_retrieve_alert_integration_success(
    client_factory,
    monkeypatch,
):
    integration = make_integration()

    monkeypatch.setattr(
        "cloudops.api.routes.alert_integrations.retrieve_integration",
        lambda db, integration_id: integration,
    )

    client = client_factory(["ADMIN"])

    response = client.get(
        f"/api/v1/alert-integrations/{integration.id}"
    )

    assert response.status_code == 200
    assert response.json()["id"] == str(integration.id)
    assert response.json()["service_id"] == str(integration.service_id)
    assert response.json()["name"] == integration.name

def test_retrieve_alert_integration_not_found(
    client_factory,
    monkeypatch,
):
    from cloudops.services.alert_integration import (
        AlertIntegrationNotFoundError,
    )

    def mock_retrieve_integration(db, integration_id):
        raise AlertIntegrationNotFoundError

    monkeypatch.setattr(
        "cloudops.api.routes.alert_integrations.retrieve_integration",
        mock_retrieve_integration,
    )

    client = client_factory(["ADMIN"])

    response = client.get(f"/api/v1/alert-integrations/{uuid4()}")

    assert response.status_code == 404

def test_create_alert_integration_service_not_found(
    client_factory,
    monkeypatch,
):
    from cloudops.services.alert_integration import ServiceNotFoundError

    def mock_create_integration(**kwargs):
        raise ServiceNotFoundError

    monkeypatch.setattr(
        "cloudops.api.routes.alert_integrations.create_integration",
        mock_create_integration,
    )

    client = client_factory(["ADMIN"])

    response = client.post(
        "/api/v1/alert-integrations",
        json={
            "service_id": str(uuid4()),
            "name": "Production",
            "source": "PROMETHEUS",
        },
    )

    assert response.status_code == 404

def test_create_alert_integration_inactive_service(
    client_factory,
    monkeypatch,
):
    from cloudops.services.alert_integration import ServiceInactiveError

    def mock_create_integration(**kwargs):
        raise ServiceInactiveError

    monkeypatch.setattr(
        "cloudops.api.routes.alert_integrations.create_integration",
        mock_create_integration,
    )

    client = client_factory(["ADMIN"])

    response = client.post(
        "/api/v1/alert-integrations",
        json={
            "service_id": str(uuid4()),
            "name": "Production",
            "source": "PROMETHEUS",
        },
    )

    assert response.status_code == 409

def test_list_alert_integrations_service_not_found(
    client_factory,
    monkeypatch,
):
    from cloudops.services.alert_integration import ServiceNotFoundError

    def mock_list_integrations(
        db,
        service_id,
        limit=100,
        offset=0,
    ):
        raise ServiceNotFoundError

    monkeypatch.setattr(
        "cloudops.api.routes.alert_integrations.list_integrations",
        mock_list_integrations,
    )

    client = client_factory(["ADMIN"])

    response = client.get(
        f"/api/v1/alert-integrations?service_id={uuid4()}"
    )

    assert response.status_code == 404

def test_rotate_alert_integration_credential_success(
    client_factory,
    monkeypatch,
):
    integration = make_integration()
    credential = "rotated-one-time-credential"

    monkeypatch.setattr(
        "cloudops.api.routes.alert_integrations.rotate_integration_credential",
        lambda db, integration_id, actor_id: (integration, credential),
    )

    client = client_factory(["ADMIN"])

    response = client.post(
        f"/api/v1/alert-integrations/{integration.id}/rotate-credential"
    )

    assert response.status_code == 200
    assert response.json()["integration"]["id"] == str(integration.id)
    assert response.json()["credential"] == credential

def test_rotate_alert_integration_credential_revoked(
    client_factory,
    monkeypatch,
):
    from cloudops.services.alert_integration import (
        AlertIntegrationRevokedError,
    )

    def mock_rotate(db, integration_id, actor_id):
        raise AlertIntegrationRevokedError

    monkeypatch.setattr(
        "cloudops.api.routes.alert_integrations.rotate_integration_credential",
        mock_rotate,
    )

    client = client_factory(["ADMIN"])

    response = client.post(
        f"/api/v1/alert-integrations/{uuid4()}/rotate-credential"
    )

    assert response.status_code == 409

def test_deactivate_alert_integration_success(
    client_factory,
    monkeypatch,
):
    integration = make_integration()

    monkeypatch.setattr(
        "cloudops.api.routes.alert_integrations.deactivate_integration",
        lambda db, integration_id, actor_id: integration,
    )

    client = client_factory(["ADMIN"])

    response = client.post(
        f"/api/v1/alert-integrations/{integration.id}/deactivate"
    )

    assert response.status_code == 200
    assert response.json()["id"] == str(integration.id)

def test_deactivate_alert_integration_revoked(
    client_factory,
    monkeypatch,
):
    from cloudops.services.alert_integration import (
        AlertIntegrationRevokedError,
    )

    def mock_deactivate(db, integration_id, actor_id):
        raise AlertIntegrationRevokedError

    monkeypatch.setattr(
        "cloudops.api.routes.alert_integrations.deactivate_integration",
        mock_deactivate,
    )

    client = client_factory(["ADMIN"])

    response = client.post(
        f"/api/v1/alert-integrations/{uuid4()}/deactivate"
    )

    assert response.status_code == 409

def test_reactivate_alert_integration_success(
    client_factory,
    monkeypatch,
):
    integration = make_integration()
    integration.is_active = True

    monkeypatch.setattr(
        "cloudops.api.routes.alert_integrations.reactivate_integration",
        lambda db, integration_id, actor_id: integration,
    )

    client = client_factory(["ADMIN"])

    response = client.post(
        f"/api/v1/alert-integrations/{integration.id}/reactivate"
    )

    assert response.status_code == 200
    assert response.json()["id"] == str(integration.id)
    assert response.json()["is_active"] is True

def test_reactivate_alert_integration_revoked(
    client_factory,
    monkeypatch,
):
    from cloudops.services.alert_integration import (
        AlertIntegrationRevokedError,
    )

    def mock_reactivate(db, integration_id, actor_id):
        raise AlertIntegrationRevokedError

    monkeypatch.setattr(
        "cloudops.api.routes.alert_integrations.reactivate_integration",
        mock_reactivate,
    )

    client = client_factory(["ADMIN"])

    response = client.post(
        f"/api/v1/alert-integrations/{uuid4()}/reactivate"
    )

    assert response.status_code == 409

def test_revoke_alert_integration_success(
    client_factory,
    monkeypatch,
):
    integration = make_integration()
    integration.is_active = False
    integration.revoked_at = datetime.now(UTC)

    monkeypatch.setattr(
        "cloudops.api.routes.alert_integrations.revoke_integration",
        lambda db, integration_id, actor_id: integration,
    )

    client = client_factory(["ADMIN"])

    response = client.post(
        f"/api/v1/alert-integrations/{integration.id}/revoke"
    )

    assert response.status_code == 200
    assert response.json()["id"] == str(integration.id)
    assert response.json()["is_active"] is False
    assert response.json()["revoked_at"] is not None

def test_revoke_alert_integration_already_revoked(
    client_factory,
    monkeypatch,
):
    integration = make_integration()
    integration.is_active = False
    integration.revoked_at = datetime.now(UTC)

    monkeypatch.setattr(
        "cloudops.api.routes.alert_integrations.revoke_integration",
        lambda db, integration_id, actor_id: integration,
    )

    client = client_factory(["ADMIN"])

    response = client.post(
        f"/api/v1/alert-integrations/{integration.id}/revoke"
    )

    assert response.status_code == 200
    assert response.json()["is_active"] is False
    assert response.json()["revoked_at"] is not None

def test_viewer_cannot_create_alert_integration(client_factory):
    client = client_factory(["VIEWER"])

    response = client.post(
        "/api/v1/alert-integrations",
        json={
            "service_id": str(uuid4()),
            "name": "Production",
            "source": "PROMETHEUS",
        },
    )

    assert response.status_code == 403

def test_viewer_cannot_list_alert_integrations(client_factory):
    client = client_factory(["VIEWER"])

    response = client.get(
        f"/api/v1/alert-integrations?service_id={uuid4()}"
    )

    assert response.status_code == 403

def test_viewer_cannot_retrieve_alert_integration(client_factory):
    client = client_factory(["VIEWER"])

    response = client.get(
        f"/api/v1/alert-integrations/{uuid4()}"
    )

    assert response.status_code == 403

def test_viewer_cannot_rotate_alert_integration_credential(
    client_factory,
):
    client = client_factory(["VIEWER"])

    response = client.post(
        f"/api/v1/alert-integrations/{uuid4()}/rotate-credential"
    )

    assert response.status_code == 403

def test_viewer_cannot_deactivate_alert_integration(client_factory):
    client = client_factory(["VIEWER"])

    response = client.post(
        f"/api/v1/alert-integrations/{uuid4()}/deactivate"
    )

    assert response.status_code == 403

def test_viewer_cannot_reactivate_alert_integration(client_factory):
    client = client_factory(["VIEWER"])

    response = client.post(
        f"/api/v1/alert-integrations/{uuid4()}/reactivate"
    )

    assert response.status_code == 403

def test_viewer_cannot_revoke_alert_integration(client_factory):
    client = client_factory(["VIEWER"])

    response = client.post(
        f"/api/v1/alert-integrations/{uuid4()}/revoke"
    )

    assert response.status_code == 403

def test_rotate_alert_integration_credential_not_found(
    client_factory,
    monkeypatch,
):
    from cloudops.services.alert_integration import (
        AlertIntegrationNotFoundError,
    )

    def mock_rotate(**kwargs):
        raise AlertIntegrationNotFoundError

    monkeypatch.setattr(
        "cloudops.api.routes.alert_integrations.rotate_integration_credential",
        mock_rotate,
    )

    client = client_factory(["ADMIN"])

    response = client.post(
        f"/api/v1/alert-integrations/{uuid4()}/rotate-credential"
    )

    assert response.status_code == 404

def test_deactivate_alert_integration_not_found(
    client_factory,
    monkeypatch,
):
    from cloudops.services.alert_integration import (
        AlertIntegrationNotFoundError,
    )

    def mock_deactivate(**kwargs):
        raise AlertIntegrationNotFoundError

    monkeypatch.setattr(
        "cloudops.api.routes.alert_integrations.deactivate_integration",
        mock_deactivate,
    )

    client = client_factory(["ADMIN"])

    response = client.post(
        f"/api/v1/alert-integrations/{uuid4()}/deactivate"
    )

    assert response.status_code == 404

def test_reactivate_alert_integration_not_found(
    client_factory,
    monkeypatch,
):
    from cloudops.services.alert_integration import (
        AlertIntegrationNotFoundError,
    )

    def mock_reactivate(**kwargs):
        raise AlertIntegrationNotFoundError

    monkeypatch.setattr(
        "cloudops.api.routes.alert_integrations.reactivate_integration",
        mock_reactivate,
    )

    client = client_factory(["ADMIN"])

    response = client.post(
        f"/api/v1/alert-integrations/{uuid4()}/reactivate"
    )

    assert response.status_code == 404

def test_revoke_alert_integration_not_found(
    client_factory,
    monkeypatch,
):
    from cloudops.services.alert_integration import (
        AlertIntegrationNotFoundError,
    )

    def mock_revoke(**kwargs):
        raise AlertIntegrationNotFoundError

    monkeypatch.setattr(
        "cloudops.api.routes.alert_integrations.revoke_integration",
        mock_revoke,
    )

    client = client_factory(["ADMIN"])

    response = client.post(
        f"/api/v1/alert-integrations/{uuid4()}/revoke"
    )

    assert response.status_code == 404