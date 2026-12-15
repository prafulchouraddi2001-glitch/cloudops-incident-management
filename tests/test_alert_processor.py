
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from cloudops.services import alert_processor as alert_module


@pytest.fixture
def alert_setup():
    alert = SimpleNamespace(
        id=uuid4(),
        service_id=uuid4(),
        integration_id=None,
        health_check_config_id=None,
        source_type="INTERNAL",
        processing_status="PENDING",
        payload={"correlation_key": "payment-api"},
        title="Payment API health check failed",
        severity="HIGH",
        incident_id=None,
        processed_at=None,
    )
    service = SimpleNamespace(id=alert.service_id)
    db = MagicMock()

    return db, alert, service


def test_create_incident_records_audit_event(
    alert_setup,
    monkeypatch: pytest.MonkeyPatch,
):
    db, alert, _ = alert_setup
    incident = SimpleNamespace(id=uuid4())
    captured = {}

    def build_incident(**kwargs):
        captured["incident_fields"] = kwargs
        return incident

    def record_audit(**kwargs):
        captured["audit"] = kwargs

    def record_notifications(**kwargs):
        captured["notifications"] = kwargs

    monkeypatch.setattr(alert_module, "Incident", build_incident)
    monkeypatch.setattr(alert_module, "create_audit_log", record_audit)
    monkeypatch.setattr(
        alert_module,
        "create_incident_event_notifications",
        record_notifications,
    )

    result = alert_module._create_incident(
        db=db,
        alert=alert,
        correlation_key="payment-api",
    )

    assert result is incident

    assert captured["incident_fields"] == {
        "service_id": alert.service_id,
        "correlation_key": "payment-api",
        "title": alert.title,
        "description": alert.payload.get("error_message"),
        "severity": alert.severity,
        "status": "OPEN",
    }

    assert captured["audit"] == {
        "db": db,
        "actor_id": None,
        "action": "INCIDENT_CREATED",
        "resource_type": "INCIDENT",
        "resource_id": incident.id,
        "metadata": {
            "alert_id": str(alert.id),
            "service_id": str(alert.service_id),
            "source_type": alert.source_type,
            "automated": True,
        },
    }

    notification_event = captured["notifications"]["event"]
    assert notification_event.event_type == "INCIDENT_CREATED"
    assert notification_event.incident_id == incident.id

    assert db.flush.call_count == 2
    db.commit.assert_not_called()


def test_process_alert_creates_new_incident(
    alert_setup,
    monkeypatch: pytest.MonkeyPatch,
):
    db, alert, service = alert_setup
    incident = SimpleNamespace(id=uuid4())

    monkeypatch.setattr(
        alert_module,
        "_get_alert_for_processing",
        lambda db, alert_id: alert,
    )
    monkeypatch.setattr(
        alert_module,
        "_lock_alert_service",
        lambda db, service_id: service,
    )
    monkeypatch.setattr(
        alert_module,
        "_get_correlation_key",
        lambda db, alert: "payment-api",
    )
    monkeypatch.setattr(
        alert_module,
        "_find_active_incident",
        lambda db, service_id, correlation_key: None,
    )

    captured = {}

    def create_incident(db, alert, correlation_key):
        captured["correlation_key"] = correlation_key
        return incident

    def record_correlation(db, alert, incident, incident_created):
        captured["incident"] = incident
        captured["incident_created"] = incident_created
        alert.incident_id = incident.id
        alert.processing_status = "PROCESSED"

    monkeypatch.setattr(
        alert_module,
        "_create_incident",
        create_incident,
    )
    monkeypatch.setattr(
        alert_module,
        "_record_alert_correlation",
        record_correlation,
    )

    result = alert_module.process_alert(db, alert.id)

    assert result is alert
    assert captured["correlation_key"] == "payment-api"
    assert captured["incident"] is incident
    assert captured["incident_created"] is True
    assert alert.incident_id == incident.id
    assert alert.processing_status == "PROCESSED"


def test_process_alert_reuses_existing_active_incident(
    alert_setup,
    monkeypatch: pytest.MonkeyPatch,
):
    db, alert, service = alert_setup
    incident = SimpleNamespace(id=uuid4())
    captured = {}

    monkeypatch.setattr(
        alert_module,
        "_get_alert_for_processing",
        lambda db, alert_id: alert,
    )
    monkeypatch.setattr(
        alert_module,
        "_lock_alert_service",
        lambda db, service_id: service,
    )
    monkeypatch.setattr(
        alert_module,
        "_get_correlation_key",
        lambda db, alert: "payment-api",
    )
    monkeypatch.setattr(
        alert_module,
        "_find_active_incident",
        lambda db, service_id, correlation_key: incident,
    )
    monkeypatch.setattr(
        alert_module,
        "_create_incident",
        lambda **kwargs: pytest.fail(
            "A new incident should not be created"
        ),
    )

    def record_correlation(db, alert, incident, incident_created):
        captured["incident"] = incident
        captured["incident_created"] = incident_created
        alert.incident_id = incident.id
        alert.processing_status = "PROCESSED"

    monkeypatch.setattr(
        alert_module,
        "_record_alert_correlation",
        record_correlation,
    )

    result = alert_module.process_alert(db, alert.id)

    assert result is alert
    assert captured["incident"] is incident
    assert captured["incident_created"] is False
    assert alert.incident_id == incident.id
    assert alert.processing_status == "PROCESSED"


def test_process_alert_skips_alert_that_is_not_pending(
    alert_setup,
    monkeypatch: pytest.MonkeyPatch,
):
    db, alert, service = alert_setup

    def reject_alert(db, alert_id):
        raise alert_module.AlertProcessingSkippedError(
            "Alert is not pending"
        )

    monkeypatch.setattr(
        alert_module,
        "_get_alert_for_processing",
        reject_alert,
    )

    with pytest.raises(
        alert_module.AlertProcessingSkippedError,
        match="not pending",
    ):
        alert_module.process_alert(db, alert.id)


def test_process_alert_rejects_inactive_external_integration(
    alert_setup,
    monkeypatch: pytest.MonkeyPatch,
):
    db, alert, service = alert_setup
    alert.source_type = "EXTERNAL"
    alert.integration_id = uuid4()

    monkeypatch.setattr(
        alert_module,
        "_get_alert_for_processing",
        lambda db, alert_id: alert,
    )
    monkeypatch.setattr(
        alert_module,
        "_lock_alert_service",
        lambda db, service_id: service,
    )
    monkeypatch.setattr(
        alert_module,
        "_get_correlation_key",
        lambda db, alert: "payment-api",
    )
    db.get.return_value = SimpleNamespace(is_active=False)

    with pytest.raises(
        alert_module.AlertPermanentProcessingError,
        match="integration",
    ):
        alert_module.process_alert(db, alert.id)

    db.get.assert_called_once()


def test_get_correlation_key_from_alert_payload(alert_setup):
    db, alert, service = alert_setup

    result = alert_module._get_correlation_key(db, alert)

    assert result == "payment-api"


def test_get_correlation_key_rejects_blank_value(alert_setup):
    db, alert, service = alert_setup
    alert.payload = {"correlation_key": "   "}

    with pytest.raises(
        alert_module.AlertPermanentProcessingError,
        match="empty",
    ):
        alert_module._get_correlation_key(db, alert)


def test_get_correlation_key_rejects_value_over_150_characters(
    alert_setup,
):
    db, alert, service = alert_setup
    alert.payload = {"correlation_key": "a" * 151}

    with pytest.raises(
        alert_module.AlertPermanentProcessingError,
        match="150",
    ):
        alert_module._get_correlation_key(db, alert)


def test_get_alert_for_processing_skips_recovered_alert():
    from datetime import UTC, datetime

    db = MagicMock()
    alert_id = uuid4()

    db.scalar.return_value = SimpleNamespace(
        id=alert_id,
        resolved_at=datetime.now(UTC),
        processing_status="PENDING",
    )

    with pytest.raises(
        alert_module.AlertProcessingSkippedError,
        match="already recovered",
    ):
        alert_module._get_alert_for_processing(db, alert_id)


def test_get_alert_for_processing_skips_retry_before_due_time():
    from datetime import UTC, datetime, timedelta

    db = MagicMock()
    alert_id = uuid4()

    db.scalar.return_value = SimpleNamespace(
        id=alert_id,
        resolved_at=None,
        processing_status="PENDING",
        next_retry_at=datetime.now(UTC) + timedelta(seconds=30),
    )

    with pytest.raises(
        alert_module.AlertProcessingSkippedError,
        match="not due for retry",
    ):
        alert_module._get_alert_for_processing(db, alert_id)


def test_get_correlation_key_rejects_non_object_payload(alert_setup):
    db, alert, service = alert_setup
    alert.payload = "invalid-payload"

    with pytest.raises(
        alert_module.AlertPermanentProcessingError,
        match="JSON object",
    ):
        alert_module._get_correlation_key(db, alert)
