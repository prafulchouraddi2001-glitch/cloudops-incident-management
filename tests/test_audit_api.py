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


def make_audit_log():
    return SimpleNamespace(
        id=uuid4(),
        actor_id=uuid4(),
        action="SERVICE_CREATED",
        resource_type="SERVICE",
        resource_id=uuid4(),
        metadata_={"name": "Payment API"},
        request_id="test-request",
        created_at=datetime.now(UTC),
    )


def test_list_audit_logs_success(client_factory, monkeypatch):
    audit_log = make_audit_log()

    monkeypatch.setattr(
        "cloudops.api.routes.audit.list_audit_logs",
        lambda **kwargs: [audit_log],
    )

    client = client_factory(["ADMIN"])
    response = client.get("/api/v1/audit-logs")

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["id"] == str(audit_log.id)
    assert response.json()[0]["action"] == "SERVICE_CREATED"


def test_list_audit_logs_with_filters(client_factory, monkeypatch):
    audit_log = make_audit_log()
    captured = {}

    def mock_list_audit_logs(**kwargs):
        captured.update(kwargs)
        return [audit_log]

    monkeypatch.setattr(
        "cloudops.api.routes.audit.list_audit_logs",
        mock_list_audit_logs,
    )

    client = client_factory(["ADMIN"])
    created_after = "2026-12-01T00:00:00Z"
    created_before = "2026-12-09T23:59:59Z"

    response = client.get(
        "/api/v1/audit-logs",
        params={
            "actor_id": str(audit_log.actor_id),
            "action": "SERVICE_CREATED",
            "resource_type": "SERVICE",
            "created_after": created_after,
            "created_before": created_before,
            "limit": 25,
            "offset": 10,
        },
    )

    assert response.status_code == 200
    assert captured["actor_filter"] == audit_log.actor_id
    assert captured["action"] == "SERVICE_CREATED"
    assert captured["resource_type"] == "SERVICE"
    assert captured["limit"] == 25
    assert captured["offset"] == 10
    assert captured["created_after"].isoformat() == "2026-12-01T00:00:00+00:00"
    assert captured["created_before"].isoformat() == "2026-12-09T23:59:59+00:00"


def test_get_audit_log_success(client_factory, monkeypatch):
    audit_log = make_audit_log()

    monkeypatch.setattr(
        "cloudops.api.routes.audit.retrieve_audit_log",
        lambda **kwargs: audit_log,
    )

    client = client_factory(["ADMIN"])
    response = client.get(f"/api/v1/audit-logs/{audit_log.id}")

    assert response.status_code == 200
    assert response.json()["id"] == str(audit_log.id)


def test_get_audit_log_not_found(client_factory, monkeypatch):
    from cloudops.services.audit import AuditLogNotFoundError

    def mock_retrieve_audit_log(**kwargs):
        raise AuditLogNotFoundError("Audit log not found.")

    monkeypatch.setattr(
        "cloudops.api.routes.audit.retrieve_audit_log",
        mock_retrieve_audit_log,
    )

    client = client_factory(["ADMIN"])
    response = client.get(f"/api/v1/audit-logs/{uuid4()}")

    assert response.status_code == 404
    assert response.json()["detail"] == "Audit log not found."


@pytest.mark.parametrize("role", ["OPERATOR", "VIEWER"])
def test_non_admin_cannot_access_audit_logs(client_factory, role):
    client = client_factory([role])

    response = client.get("/api/v1/audit-logs")

    assert response.status_code == 403
