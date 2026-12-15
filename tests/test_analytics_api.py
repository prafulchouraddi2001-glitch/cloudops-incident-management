
from datetime import UTC, datetime
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from cloudops.api.dependencies.auth import get_current_user
from cloudops.core.database import get_db
from cloudops.main import app
from cloudops.models.user import User
from cloudops.services.incident import IncidentPermissionError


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


def test_incident_summary_success(client_factory, monkeypatch):
    summary = {
        "total_incidents": 6,
        "by_severity": {
            "LOW": 1,
            "MEDIUM": 0,
            "HIGH": 3,
            "CRITICAL": 2,
        },
        "by_status": {
            "OPEN": 3,
            "ACKNOWLEDGED": 0,
            "INVESTIGATING": 2,
            "RESOLVED": 1,
            "CLOSED": 0,
        },
    }

    monkeypatch.setattr(
        "cloudops.api.routes.analytics.get_incident_summary_report",
        lambda **kwargs: summary,
    )

    client = client_factory(["ADMIN"])

    response = client.get("/api/v1/analytics/incidents/summary")

    assert response.status_code == 200
    assert response.json() == summary


def test_incident_summary_with_filters(
    client_factory,
    admin_user,
    monkeypatch,
):
    captured = {}

    def mock_summary(**kwargs):
        captured.update(kwargs)
        return {
            "total_incidents": 2,
            "by_severity": {
                "LOW": 0,
                "MEDIUM": 0,
                "HIGH": 2,
                "CRITICAL": 0,
            },
            "by_status": {
                "OPEN": 2,
                "ACKNOWLEDGED": 0,
                "INVESTIGATING": 0,
                "RESOLVED": 0,
                "CLOSED": 0,
            },
        }

    monkeypatch.setattr(
        "cloudops.api.routes.analytics.get_incident_summary_report",
        mock_summary,
    )

    service_id = uuid4()

    client = client_factory(["ADMIN"])

    response = client.get(
        "/api/v1/analytics/incidents/summary",
        params={
            "service_id": str(service_id),
            "severity": "HIGH",
            "status": "OPEN",
            "start_date": "2026-01-01T00:00:00Z",
            "end_date": "2026-12-31T23:59:59Z",
        },
    )

    assert response.status_code == 200
    assert captured["actor_id"] == admin_user.id
    assert captured["service_id"] == service_id
    assert captured["severity"] == "HIGH"
    assert captured["incident_status"] == "OPEN"
    assert captured["start_date"] == datetime(2026, 1, 1, tzinfo=UTC)
    assert captured["end_date"] == datetime(
        2026, 12, 31, 23, 59, 59, tzinfo=UTC
    )


def test_incident_summary_permission_denied(
    client_factory,
    monkeypatch,
):
    def mock_summary(**kwargs):
        raise IncidentPermissionError

    monkeypatch.setattr(
        "cloudops.api.routes.analytics.get_incident_summary_report",
        mock_summary,
    )

    client = client_factory(["VIEWER"])

    response = client.get("/api/v1/analytics/incidents/summary")

    assert response.status_code == 403
    assert response.json()["detail"] == (
        "You are not authorized to view incident analytics."
    )


def test_incident_summary_invalid_date_range(client_factory):
    client = client_factory(["ADMIN"])

    response = client.get(
        "/api/v1/analytics/incidents/summary",
        params={
            "start_date": "2026-12-31T00:00:00Z",
            "end_date": "2026-01-01T00:00:00Z",
        },
    )

    assert response.status_code == 422
    assert response.json()["detail"] == (
        "start_date cannot be later than end_date."
    )

def test_incident_resolution_metrics_success(
    client_factory,
    monkeypatch,
):
    expected = {
        "total_resolved_incidents": 4,
        "average_resolution_time_seconds": 3600.0,
        "median_resolution_time_seconds": 2700.0,
    }

    monkeypatch.setattr(
        "cloudops.api.routes.analytics.get_incident_resolution_metrics_report",
        lambda **kwargs: expected,
    )

    client = client_factory(["ADMIN"])

    response = client.get(
        "/api/v1/analytics/incidents/resolution-metrics"
    )

    assert response.status_code == 200
    assert response.json() == expected

def test_resolution_metrics_with_filters(
    client_factory,
    admin_user,
    monkeypatch,
):
    captured = {}

    def mock_metrics(**kwargs):
        captured.update(kwargs)
        return {
            "total_resolved_incidents": 2,
            "average_resolution_time_seconds": 1800.0,
            "median_resolution_time_seconds": 1500.0,
        }

    monkeypatch.setattr(
        "cloudops.api.routes.analytics.get_incident_resolution_metrics_report",
        mock_metrics,
    )

    service_id = uuid4()
    client = client_factory(["ADMIN"])

    response = client.get(
        "/api/v1/analytics/incidents/resolution-metrics",
        params={
            "service_id": str(service_id),
            "severity": "HIGH",
            "start_date": "2026-01-01T00:00:00Z",
            "end_date": "2026-12-31T23:59:59Z",
        },
    )

    assert response.status_code == 200
    assert captured["actor_id"] == admin_user.id
    assert captured["service_id"] == service_id
    assert captured["severity"] == "HIGH"
    assert captured["start_date"] == datetime(
        2026, 1, 1, tzinfo=UTC
    )
    assert captured["end_date"] == datetime(
        2026, 12, 31, 23, 59, 59, tzinfo=UTC
    )

def test_resolution_metrics_permission_denied(
    client_factory,
    monkeypatch,
):
    def mock_metrics(**kwargs):
        raise IncidentPermissionError

    monkeypatch.setattr(
        "cloudops.api.routes.analytics.get_incident_resolution_metrics_report",
        mock_metrics,
    )

    client = client_factory(["VIEWER"])

    response = client.get(
        "/api/v1/analytics/incidents/resolution-metrics"
    )

    assert response.status_code == 403
    assert response.json()["detail"] == (
        "You are not authorized to view incident analytics."
    )

def test_resolution_metrics_invalid_date_range(
    client_factory,
):
    client = client_factory(["ADMIN"])

    response = client.get(
        "/api/v1/analytics/incidents/resolution-metrics",
        params={
            "start_date": "2026-12-31T00:00:00Z",
            "end_date": "2026-01-01T00:00:00Z",
        },
    )

    assert response.status_code == 422
    assert response.json()["detail"] == (
        "start_date cannot be later than end_date."
    )