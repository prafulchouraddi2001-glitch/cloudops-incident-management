
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from cloudops.services.alert_processor import (
    AlertNotFoundError,
    AlertPermanentProcessingError,
    AlertProcessingSkippedError,
)
from cloudops.workers.alerts import process_alert_task


@pytest.fixture
def mock_session():
    return MagicMock()


def test_worker_processes_alert_and_commits(
    mock_session,
    monkeypatch,
):
    alert_id = uuid4()
    incident_id = uuid4()

    alert = SimpleNamespace(
        id=alert_id,
        incident_id=incident_id,
        processing_status="PROCESSED",
    )

    factory = MagicMock(return_value=mock_session)

    monkeypatch.setattr(
        "cloudops.workers.alerts.get_session_factory",
        lambda: factory,
    )

    def fake_process_alert(*, db, alert_id):
        assert db is mock_session
        assert alert_id == expected_alert_id
        return alert

    expected_alert_id = alert_id

    monkeypatch.setattr(
        "cloudops.workers.alerts.process_alert",
        fake_process_alert,
    )

    response = process_alert_task.run(str(alert_id))

    assert response["execution"] == "COMPLETED"
    assert response["alert_id"] == str(alert_id)
    assert response["incident_id"] == str(incident_id)
    assert response["processing_status"] == "PROCESSED"

    mock_session.commit.assert_called_once()
    mock_session.rollback.assert_not_called()
    mock_session.close.assert_called_once()


@pytest.mark.parametrize(
    "exception",
    [
        AlertNotFoundError("Alert not found."),
        AlertProcessingSkippedError("Alert already recovered."),
    ],
)
def test_worker_skips_ineligible_alert(
    mock_session,
    monkeypatch,
    exception,
):
    alert_id = uuid4()

    factory = MagicMock(return_value=mock_session)

    monkeypatch.setattr(
        "cloudops.workers.alerts.get_session_factory",
        lambda: factory,
    )

    def raise_processing_error(*, db, alert_id):
        raise exception

    monkeypatch.setattr(
        "cloudops.workers.alerts.process_alert",
        raise_processing_error,
    )

    response = process_alert_task.run(str(alert_id))

    assert response["execution"] == "SKIPPED"
    assert response["alert_id"] == str(alert_id)
    assert response["reason"] == str(exception)

    mock_session.rollback.assert_called_once()
    mock_session.commit.assert_not_called()
    mock_session.close.assert_called_once()


def test_worker_schedules_retry_for_unexpected_error(
    mock_session,
    monkeypatch,
):
    alert_id = uuid4()

    factory = MagicMock(return_value=mock_session)

    monkeypatch.setattr(
        "cloudops.workers.alerts.get_session_factory",
        lambda: factory,
    )

    def raise_unexpected_error(*, db, alert_id):
        raise RuntimeError("password=supersecret123")

    monkeypatch.setattr(
        "cloudops.workers.alerts.process_alert",
        raise_unexpected_error,
    )

    mock_alert = SimpleNamespace(
        id=alert_id,
        resolved_at=None,
        processing_status="PENDING",
        retry_count=0,
        next_retry_at=None,
        last_error=None,
        processed_at=None,
    )
    mock_session.scalar.return_value = mock_alert

    from cloudops.workers.alerts import process_alert_task

    result = process_alert_task(str(alert_id))

    assert result["execution"] == "RETRY_SCHEDULED"
    assert result["alert_id"] == str(alert_id)
    assert result["retry_count"] == 1
    assert result["processing_status"] == "PENDING"
    assert result["next_retry_at"] is not None
    assert result["reason"] == (
        "Unexpected alert processing error (RuntimeError)."
    )
    assert mock_alert.last_error == (
        "Unexpected alert processing error (RuntimeError)."
    )
    assert "supersecret123" not in result["reason"]
    assert "supersecret123" not in mock_alert.last_error

    mock_session.rollback.assert_called_once()
    mock_session.commit.assert_called_once()
    mock_session.close.assert_called_once()


def test_worker_marks_alert_failed_after_maximum_attempts(
    mock_session,
    monkeypatch,
):
    from types import SimpleNamespace
    from uuid import uuid4

    alert_id = uuid4()

    failure_events = []

    monkeypatch.setattr(
        "cloudops.workers.alerts.log_task_outcome_failure",
        lambda **kwargs: failure_events.append(kwargs),
    )

    factory = MagicMock(return_value=mock_session)

    monkeypatch.setattr(
        "cloudops.workers.alerts.get_session_factory",
        lambda: factory,
    )

    def raise_unexpected_error(*, db, alert_id):
        raise RuntimeError("Repeated temporary failure")

    monkeypatch.setattr(
        "cloudops.workers.alerts.process_alert",
        raise_unexpected_error,
    )

    mock_alert = SimpleNamespace(
        id=alert_id,
        resolved_at=None,
        processing_status="PENDING",
        retry_count=4,
        next_retry_at=None,
        last_error=None,
        processed_at=None,
    )
    mock_session.scalar.return_value = mock_alert

    from cloudops.workers.alerts import process_alert_task

    result = process_alert_task(str(alert_id))

    assert result["execution"] == "FAILED"
    assert result["retry_count"] == 5
    assert result["processing_status"] == "FAILED"
    assert result["next_retry_at"] is None
    assert mock_alert.processed_at is not None

    mock_session.rollback.assert_called_once()
    mock_session.commit.assert_called_once()
    mock_session.close.assert_called_once()

    assert failure_events == [
        {
            "task_name": "cloudops.alerts.process",
            "entity_id": str(alert_id),
            "attempt_count": 5,
        }
    ]

def test_worker_marks_permanent_error_failed_immediately(
    mock_session,
    monkeypatch,
):
    from types import SimpleNamespace
    from uuid import uuid4

    from cloudops.workers.alerts import (
        AlertPermanentProcessingError,
        process_alert_task,
    )

    alert_id = uuid4()
    factory = MagicMock(return_value=mock_session)

    monkeypatch.setattr(
        "cloudops.workers.alerts.get_session_factory",
        lambda: factory,
    )

    def raise_permanent_error(*, db, alert_id):
        raise AlertPermanentProcessingError(
            "Invalid alert configuration"
        )

    monkeypatch.setattr(
        "cloudops.workers.alerts.process_alert",
        raise_permanent_error,
    )

    mock_alert = SimpleNamespace(
        id=alert_id,
        resolved_at=None,
        processing_status="PENDING",
        retry_count=0,
        next_retry_at=None,
        last_error=None,
        processed_at=None,
    )
    mock_session.scalar.return_value = mock_alert

    result = process_alert_task(str(alert_id))

    assert result["execution"] == "FAILED"
    assert result["retry_count"] == 0
    assert result["processing_status"] == "FAILED"
    assert result["next_retry_at"] is None
    assert "Invalid alert configuration" in result["reason"]
    assert mock_alert.processed_at is not None

    mock_session.rollback.assert_called_once()
    mock_session.commit.assert_called_once()
    mock_session.close.assert_called_once()


def test_worker_marks_non_object_payload_as_permanent_failure(
    mock_session,
    monkeypatch,
):
    from types import SimpleNamespace
    from uuid import uuid4

    from cloudops.workers.alerts import process_alert_task

    alert_id = uuid4()
    factory = MagicMock(return_value=mock_session)

    monkeypatch.setattr(
        "cloudops.workers.alerts.get_session_factory",
        lambda: factory,
    )

    def raise_permanent_error(*, db, alert_id):
        raise AlertPermanentProcessingError(
            "Alert payload must be a JSON object."
        )

    monkeypatch.setattr(
        "cloudops.workers.alerts.process_alert",
        raise_permanent_error,
    )

    mock_alert = SimpleNamespace(
        id=alert_id,
        resolved_at=None,
        processing_status="PENDING",
        retry_count=0,
        next_retry_at=None,
        last_error=None,
        processed_at=None,
    )
    mock_session.scalar.return_value = mock_alert

    result = process_alert_task(str(alert_id))

    assert result["execution"] == "FAILED"
    assert result["retry_count"] == 0
    assert result["processing_status"] == "FAILED"
    assert result["next_retry_at"] is None
    assert mock_alert.processed_at is not None

    mock_session.rollback.assert_called_once()
    mock_session.commit.assert_called_once()
    mock_session.close.assert_called_once()
