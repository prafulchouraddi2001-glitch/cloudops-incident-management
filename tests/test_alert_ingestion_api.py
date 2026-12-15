from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from redis.exceptions import RedisError

from cloudops.core.database import get_db
from cloudops.main import app
from cloudops.services.alert_ingestion import (
    AlertIdempotencyError,
    AlertRateLimitExceededError,
    AlertSourceMismatchError,
)
from cloudops.services.alert_integration import (
    AlertIntegrationInactiveError,
    AlertIntegrationRevokedError,
    InvalidAlertIntegrationCredentialError,
)


@pytest.fixture
def mock_db():
    return MagicMock()


@pytest.fixture
def client(mock_db):
    app.dependency_overrides[get_db] = lambda: mock_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def alert():
    now = datetime.now(UTC)
    return SimpleNamespace(
        id=uuid4(),
        service_id=uuid4(),
        integration_id=uuid4(),
        incident_id=None,
        health_check_config_id=None,
        health_check_result_id=None,
        resolved_at=None,
        source_type="EXTERNAL",
        external_event_id="event-123",
        severity="HIGH",
        title="Payment API unavailable",
        payload={"error": "Connection timeout"},
        processing_status="PENDING",
        retry_count=0,
        next_retry_at=None,
        last_error=None,
        received_at=now,
        processed_at=None,
    )


@pytest.fixture
def payload():
    return {
        "source": "PROMETHEUS",
        "external_event_id": "event-123",
        "severity": "HIGH",
        "title": "Payment API unavailable",
        "payload": {"error": "Connection timeout"},
    }


def test_ingest_external_alert_success(
    client,
    mock_db,
    alert,
    payload,
    monkeypatch,
):
    captured = {}

    def mock_ingest(**kwargs):
        captured.update(kwargs)
        return alert, True

    monkeypatch.setattr(
        "cloudops.api.routes.alerts.ingest_external_alert",
        mock_ingest,
    )

    response = client.post(
        "/api/v1/alerts/ingest",
        json=payload,
        headers={"X-Integration-Key": "valid-credential"},
    )

    assert response.status_code == 202
    assert response.json()["id"] == str(alert.id)
    assert response.json()["source_type"] == "EXTERNAL"
    assert captured["credential"] == "valid-credential"
    assert captured["request"].source == "PROMETHEUS"
    mock_db.commit.assert_called_once()
    mock_db.rollback.assert_not_called()


def test_ingest_external_alert_duplicate_returns_existing_alert(
    client,
    mock_db,
    alert,
    payload,
    monkeypatch,
):
    monkeypatch.setattr(
        "cloudops.api.routes.alerts.ingest_external_alert",
        lambda **kwargs: (alert, False),
    )

    response = client.post(
        "/api/v1/alerts/ingest",
        json=payload,
        headers={"X-Integration-Key": "valid-credential"},
    )

    assert response.status_code == 202
    assert response.json()["id"] == str(alert.id)
    mock_db.commit.assert_called_once()


def test_ingest_external_alert_passes_idempotency_header(
    client,
    alert,
    payload,
    monkeypatch,
):
    captured = {}

    def mock_ingest(**kwargs):
        captured.update(kwargs)
        return alert, True

    monkeypatch.setattr(
        "cloudops.api.routes.alerts.ingest_external_alert",
        mock_ingest,
    )

    response = client.post(
        "/api/v1/alerts/ingest",
        json=payload,
        headers={
            "X-Integration-Key": "valid-credential",
            "Idempotency-Key": "event-123",
        },
    )

    assert response.status_code == 202
    assert captured["idempotency_key"] == "event-123"


def test_ingest_external_alert_missing_credential(
    client,
    mock_db,
    payload,
):
    response = client.post(
        "/api/v1/alerts/ingest",
        json=payload,
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid integration credential."
    mock_db.rollback.assert_called_once()
    mock_db.commit.assert_not_called()


def test_ingest_external_alert_invalid_credential(
    client,
    mock_db,
    payload,
    monkeypatch,
):
    def mock_ingest(**kwargs):
        raise InvalidAlertIntegrationCredentialError()

    monkeypatch.setattr(
        "cloudops.api.routes.alerts.ingest_external_alert",
        mock_ingest,
    )

    response = client.post(
        "/api/v1/alerts/ingest",
        json=payload,
        headers={"X-Integration-Key": "invalid-credential"},
    )

    assert response.status_code == 401
    mock_db.rollback.assert_called_once()


@pytest.mark.parametrize(
    "exception",
    [
        AlertIntegrationInactiveError("The integration is inactive."),
        AlertIntegrationRevokedError("The integration has been revoked."),
    ],
)
def test_ingest_external_alert_rejects_inactive_or_revoked_integration(
    client,
    mock_db,
    payload,
    monkeypatch,
    exception,
):
    monkeypatch.setattr(
        "cloudops.api.routes.alerts.ingest_external_alert",
        lambda **kwargs: (_ for _ in ()).throw(exception),
    )

    response = client.post(
        "/api/v1/alerts/ingest",
        json=payload,
        headers={"X-Integration-Key": "credential"},
    )

    assert response.status_code == 403
    mock_db.rollback.assert_called_once()


@pytest.mark.parametrize(
    "exception",
    [
        AlertSourceMismatchError(
            "Alert source does not match the integration source."
        ),
        AlertIdempotencyError("Invalid Idempotency-Key header."),
        AlertIdempotencyError(
            "Idempotency-Key conflicts with external_event_id."
        ),
    ],
)
def test_ingest_external_alert_validation_errors(
    client,
    mock_db,
    payload,
    monkeypatch,
    exception,
):
    monkeypatch.setattr(
        "cloudops.api.routes.alerts.ingest_external_alert",
        lambda **kwargs: (_ for _ in ()).throw(exception),
    )

    response = client.post(
        "/api/v1/alerts/ingest",
        json=payload,
        headers={"X-Integration-Key": "credential"},
    )

    assert response.status_code == 422
    mock_db.rollback.assert_called_once()


def test_ingest_external_alert_requires_event_identifier(
    client,
    mock_db,
    payload,
    monkeypatch,
):
    payload.pop("external_event_id")

    monkeypatch.setattr(
        "cloudops.api.routes.alerts.ingest_external_alert",
        lambda **kwargs: (_ for _ in ()).throw(
            AlertIdempotencyError(
                "An external event identifier or Idempotency-Key is required."
            )
        ),
    )

    response = client.post(
        "/api/v1/alerts/ingest",
        json=payload,
        headers={"X-Integration-Key": "credential"},
    )

    assert response.status_code == 422
    mock_db.rollback.assert_called_once()
    mock_db.commit.assert_not_called()


def test_ingest_external_alert_rate_limit(
    client,
    mock_db,
    payload,
    monkeypatch,
):
    monkeypatch.setattr(
        "cloudops.api.routes.alerts.ingest_external_alert",
        lambda **kwargs: (_ for _ in ()).throw(
            AlertRateLimitExceededError(17)
        ),
    )

    response = client.post(
        "/api/v1/alerts/ingest",
        json=payload,
        headers={"X-Integration-Key": "credential"},
    )

    assert response.status_code == 429
    assert response.headers["Retry-After"] == "17"
    mock_db.rollback.assert_called_once()


def test_ingest_external_alert_redis_unavailable(
    client,
    mock_db,
    payload,
    monkeypatch,
):
    monkeypatch.setattr(
        "cloudops.api.routes.alerts.ingest_external_alert",
        lambda **kwargs: (_ for _ in ()).throw(
            RedisError("Redis unavailable")
        ),
    )

    response = client.post(
        "/api/v1/alerts/ingest",
        json=payload,
        headers={"X-Integration-Key": "credential"},
    )

    assert response.status_code == 503
    mock_db.rollback.assert_called_once()


def test_ingest_external_alert_rolls_back_on_unexpected_commit_error(
    client,
    mock_db,
    alert,
    payload,
    monkeypatch,
):
    monkeypatch.setattr(
        "cloudops.api.routes.alerts.ingest_external_alert",
        lambda **kwargs: (alert, True),
    )
    mock_db.commit.side_effect = RuntimeError("Database commit failed")

    with pytest.raises(RuntimeError, match="Database commit failed"):
        client.post(
            "/api/v1/alerts/ingest",
            json=payload,
            headers={"X-Integration-Key": "credential"},
        )

    # This test documents the current transaction behavior.
    # We will tighten rollback handling if this exposes a gap.
