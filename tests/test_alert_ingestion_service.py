from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from cloudops.schemas.alert_ingestion import AlertIngestionRequest
from cloudops.services import alert_ingestion as ingestion_module


@pytest.fixture
def ingestion_context(monkeypatch):
    db = MagicMock()
    integration = SimpleNamespace(
        id=uuid4(),
        service_id=uuid4(),
        source="PROMETHEUS",
    )
    alert = SimpleNamespace(
        id=uuid4(),
        service_id=integration.service_id,
        integration_id=integration.id,
        external_event_id="event-123",
        severity="HIGH",
        source_type="EXTERNAL",
    )
    request = AlertIngestionRequest(
        source="PROMETHEUS",
        external_event_id="event-123",
        severity="HIGH",
        title="Payment API unavailable",
        payload={
            "error": "Connection timeout",
            "api_key": "sensitive-value",
        },
    )
    captured = {}

    monkeypatch.setattr(
        ingestion_module,
        "authenticate_integration",
        lambda **kwargs: integration,
    )
    monkeypatch.setattr(
        ingestion_module,
        "check_rate_limit",
        lambda integration_id: (True, 0),
    )

    def fake_create_external_alert(**kwargs):
        captured["creation"] = kwargs
        return alert, True

    def fake_create_audit_log(**kwargs):
        captured.setdefault("audits", []).append(kwargs)

    monkeypatch.setattr(
        ingestion_module,
        "create_external_alert",
        fake_create_external_alert,
    )
    monkeypatch.setattr(
        ingestion_module,
        "create_audit_log",
        fake_create_audit_log,
    )

    return db, integration, alert, request, captured


def test_new_external_alert_creates_audit_event(
    ingestion_context,
):
    db, integration, alert, request, captured = ingestion_context

    result, created = ingestion_module.ingest_external_alert(
        db=db,
        credential="valid-integration-credential",
        request=request,
    )

    assert result is alert
    assert created is True

    audits = captured["audits"]
    assert len(audits) == 1

    audit = audits[0]
    assert audit["actor_id"] is None
    assert audit["action"] == "ALERT_INGESTED"
    assert audit["resource_type"] == "ALERT"
    assert audit["resource_id"] == alert.id
    assert audit["metadata"] == {
        "integration_id": str(integration.id),
        "service_id": str(integration.service_id),
        "external_event_id": "event-123",
        "severity": "HIGH",
        "source_type": "EXTERNAL",
    }

    assert "sensitive-value" not in str(audit)
    assert "valid-integration-credential" not in str(audit)
    assert "payload" not in audit["metadata"]


def test_duplicate_external_alert_does_not_create_audit_event(
    ingestion_context,
    monkeypatch,
):
    db, integration, alert, request, captured = ingestion_context

    monkeypatch.setattr(
        ingestion_module,
        "create_external_alert",
        lambda **kwargs: (alert, False),
    )

    result, created = ingestion_module.ingest_external_alert(
        db=db,
        credential="valid-integration-credential",
        request=request,
    )

    assert result is alert
    assert created is False
    assert "audits" not in captured
