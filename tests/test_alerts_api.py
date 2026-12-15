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


def make_alert():
    now = datetime.now(UTC)

    return SimpleNamespace(
        id=uuid4(),
        service_id=uuid4(),
        integration_id=None,
        incident_id=uuid4(),
        health_check_config_id=None,
        health_check_result_id=None,
        resolved_at=None,
        source_type="INTERNAL",
        external_event_id=None,
        severity="HIGH",
        title="Payment API health check failed",
        payload={"error_message": "Connection timeout"},
        processing_status="PROCESSED",
        retry_count=0,
        next_retry_at=None,
        last_error=None,
        received_at=now,
        processed_at=now,
    )


def test_list_alerts_success(client_factory, monkeypatch):
    alert = make_alert()

    monkeypatch.setattr(
        "cloudops.api.routes.alerts.list_alerts",
        lambda **kwargs: [alert],
    )

    client = client_factory(["ADMIN"])

    response = client.get("/api/v1/alerts")

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["id"] == str(alert.id)
    assert response.json()[0]["severity"] == "HIGH"


def test_list_alerts_with_filters(client_factory, monkeypatch):
    alert = make_alert()
    captured = {}

    def mock_list_alerts(**kwargs):
        captured.update(kwargs)
        return [alert]

    monkeypatch.setattr(
        "cloudops.api.routes.alerts.list_alerts",
        mock_list_alerts,
    )

    client = client_factory(["ADMIN"])

    start_date = datetime(2026, 1, 1, tzinfo=UTC)
    end_date = datetime(2026, 1, 31, tzinfo=UTC)

    response = client.get(
        "/api/v1/alerts",
        params={
            "service_id": str(alert.service_id),
            "incident_id": str(alert.incident_id),
            "severity": "HIGH",
            "processing_status": "PROCESSED",
            "source_type": "INTERNAL",
            "start_date": start_date.isoformat(),
            "end_date": end_date.isoformat(),
            "limit": 25,
            "offset": 10,
        },
    )

    assert response.status_code == 200
    assert captured["service_id"] == alert.service_id
    assert captured["incident_id"] == alert.incident_id
    assert captured["severity"] == "HIGH"
    assert captured["processing_status"] == "PROCESSED"
    assert captured["source_type"] == "INTERNAL"
    assert captured["limit"] == 25
    assert captured["offset"] == 10
    assert captured["start_date"] == start_date
    assert captured["end_date"] == end_date


def test_get_alert_success(client_factory, monkeypatch):
    alert = make_alert()

    monkeypatch.setattr(
        "cloudops.api.routes.alerts.retrieve_alert",
        lambda **kwargs: alert,
    )

    client = client_factory(["ADMIN"])

    response = client.get(f"/api/v1/alerts/{alert.id}")

    assert response.status_code == 200
    assert response.json()["id"] == str(alert.id)


def test_get_alert_not_found(client_factory, monkeypatch):
    from cloudops.services.alert import AlertNotFoundError

    def mock_retrieve_alert(**kwargs):
        raise AlertNotFoundError("Alert not found.")

    monkeypatch.setattr(
        "cloudops.api.routes.alerts.retrieve_alert",
        mock_retrieve_alert,
    )

    client = client_factory(["ADMIN"])

    response = client.get(f"/api/v1/alerts/{uuid4()}")

    assert response.status_code == 404
    assert response.json()["detail"] == "Alert not found."


def test_viewer_cannot_create_alert(client_factory):
    client = client_factory(["VIEWER"])

    response = client.post("/api/v1/alerts", json={})

    assert response.status_code == 405

def test_list_alerts_rejects_invalid_date_range(client_factory):
    client = client_factory(["ADMIN"])

    response = client.get(
        "/api/v1/alerts",
        params={
            "start_date": "2026-12-10T00:00:00Z",
            "end_date": "2026-12-01T00:00:00Z",
        },
    )

    assert response.status_code == 422
    assert response.json()["detail"] == (
        "start_date must not be later than end_date."
    )