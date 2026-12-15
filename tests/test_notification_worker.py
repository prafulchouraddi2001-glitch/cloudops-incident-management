from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

from cloudops.workers import notifications


def test_worker_rejects_invalid_notification_uuid(monkeypatch):
    factory = MagicMock()

    monkeypatch.setattr(
        notifications,
        "get_session_factory",
        lambda: factory,
    )

    result = notifications.process_notification_task.run(
        "invalid-notification-id",
        str(uuid4()),
    )

    assert result["execution"] == "INVALID"
    assert result["reason"] == "Invalid notification or lock UUID."
    factory.assert_not_called()

def test_worker_skips_notification_with_invalid_lease(
    monkeypatch,
):
    notification_id = uuid4()
    lock_token = uuid4()
    execution_token = uuid4()

    monkeypatch.setattr(
        notifications,
        "claim_notification_execution",
        lambda **kwargs: execution_token,
    )

    mock_session = MagicMock()
    mock_session.execute.return_value.one_or_none.return_value = None

    factory = MagicMock(return_value=mock_session)

    monkeypatch.setattr(
        notifications,
        "get_session_factory",
        lambda: factory,
    )

    result = notifications.process_notification_task.run(
        str(notification_id),
        str(lock_token),
    )

    assert result["execution"] == "SKIPPED"
    assert result["notification_id"] == str(notification_id)
    assert result["reason"] == "Notification lease is no longer valid."

    mock_session.rollback.assert_called_once()
    mock_session.commit.assert_not_called()
    mock_session.close.assert_called_once()

def test_worker_sends_email_and_marks_delivery_successful(
    monkeypatch,
):
    notification_id = uuid4()
    lock_token = uuid4()
    execution_token = uuid4()

    monkeypatch.setattr(
        notifications,
        "claim_notification_execution",
        lambda **kwargs: execution_token,
    )
    incident_id = uuid4()
    event_id = uuid4()

    delivery = SimpleNamespace(
        id=notification_id,
        incident_id=incident_id,
        incident_event_id=event_id,
        recipient="operator@example.com",
        channel="EMAIL",
        attempt_count=1,
    )
    event = SimpleNamespace(
        event_type="INCIDENT_CREATED",
        previous_status=None,
        new_status=None,
        created_at=notifications.datetime.now(notifications.UTC),
        description="Incident created.",
    )
    incident = SimpleNamespace(
        id=incident_id,
        title="API unavailable",
        severity="HIGH",
        status="OPEN",
        description="API health check failed.",
    )
    service = SimpleNamespace(name="Payment API")

    mock_session = MagicMock()
    mock_session.execute.return_value.one_or_none.return_value = (
        delivery,
        event,
        incident,
        service,
    )

    monkeypatch.setattr(
        notifications,
        "get_session_factory",
        lambda: MagicMock(return_value=mock_session),
    )
    monkeypatch.setattr(
        notifications,
        "get_settings",
        lambda: SimpleNamespace(
            notification_max_attempts=5,
            notification_retry_delay_seconds=60,
            smtp_host="localhost",
            smtp_port=587,
            smtp_username=None,
            smtp_password=None,
            smtp_sender_email="no-reply@example.com",
            smtp_use_tls=True,
            smtp_timeout_seconds=10,
        ),
    )

    sent_messages = []

    class FakeSMTP:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def ehlo(self):
            pass

        def starttls(self):
            pass

        def send_message(self, message):
            sent_messages.append(message)
            return {}

    monkeypatch.setattr(
        notifications.smtplib,
        "SMTP",
        FakeSMTP,
    )

    monkeypatch.setattr(
        notifications,
        "mark_notification_delivery_delivered",
        lambda **kwargs: (
            kwargs["notification_id"] == notification_id
            and kwargs["lock_token"] == execution_token
        ),
    )

    result = notifications.process_notification_task.run(
        str(notification_id),
        str(lock_token),
    )

    assert result["execution"] == "DELIVERED"
    assert result["notification_id"] == str(notification_id)
    assert result["response_code"] == "SMTP_ACCEPTED"

    assert len(sent_messages) == 1
    assert sent_messages[0]["To"] == "operator@example.com"
    assert "API unavailable" in sent_messages[0]["Subject"]
    assert "Payment API" in sent_messages[0].get_content()

    assert mock_session.commit.call_count == 2
    mock_session.rollback.assert_not_called()
    mock_session.close.assert_called_once()

def test_worker_logs_permanent_notification_failure(
    monkeypatch,
):
    notification_id = uuid4()
    lock_token = uuid4()
    execution_token = uuid4()

    monkeypatch.setattr(
        notifications,
        "claim_notification_execution",
        lambda **kwargs: execution_token,
    )

    delivery = SimpleNamespace(
        id=notification_id,
        attempt_count=1,
    )
    event = SimpleNamespace()
    incident = SimpleNamespace()
    service = SimpleNamespace()

    mock_session = MagicMock()
    mock_session.execute.return_value.one_or_none.return_value = (
        delivery,
        event,
        incident,
        service,
    )

    monkeypatch.setattr(
        notifications,
        "get_session_factory",
        lambda: MagicMock(return_value=mock_session),
    )
    monkeypatch.setattr(
        notifications,
        "get_settings",
        lambda: SimpleNamespace(
            notification_max_attempts=5,
            notification_retry_delay_seconds=60,
            smtp_host="localhost",
            smtp_port=587,
            smtp_username=None,
            smtp_password=None,
            smtp_sender_email="no-reply@example.com",
            smtp_use_tls=True,
            smtp_timeout_seconds=10,
        ),
    )

    def raise_smtp_error(**kwargs):
        raise notifications.smtplib.SMTPRecipientsRefused(
            {"operator@example.com": (550, b"Mailbox unavailable")}
        )

    monkeypatch.setattr(
        notifications,
        "_send_notification_email",
        raise_smtp_error,
    )
    monkeypatch.setattr(
        notifications,
        "mark_notification_delivery_failed",
        lambda **kwargs: True,
    )

    failure_events = []

    monkeypatch.setattr(
        notifications,
        "log_task_outcome_failure",
        lambda **kwargs: failure_events.append(kwargs),
    )

    result = notifications.process_notification_task.run(
        str(notification_id),
        str(lock_token),
    )

    assert result["execution"] == "FAILED"
    assert result["notification_id"] == str(notification_id)

    assert failure_events == [
        {
            "task_name": "cloudops.notifications.process",
            "entity_id": str(notification_id),
            "attempt_count": 1,
        }
    ]

    assert mock_session.commit.call_count == 2
    mock_session.close.assert_called_once()

def test_worker_skips_duplicate_execution_without_sending_email(
    monkeypatch,
):
    notification_id = uuid4()
    lock_token = uuid4()

    mock_session = MagicMock()

    monkeypatch.setattr(
        notifications,
        "get_session_factory",
        lambda: MagicMock(return_value=mock_session),
    )

    monkeypatch.setattr(
        notifications,
        "claim_notification_execution",
        lambda **kwargs: None,
    )

    context_lookup = MagicMock()
    monkeypatch.setattr(
        notifications,
        "_get_notification_context",
        context_lookup,
    )

    email_sender = MagicMock()
    monkeypatch.setattr(
        notifications,
        "_send_notification_email",
        email_sender,
    )

    result = notifications.process_notification_task.run(
        str(notification_id),
        str(lock_token),
    )

    assert result["execution"] == "SKIPPED"
    assert result["notification_id"] == str(notification_id)
    assert (
        result["reason"]
        == "Notification execution is already claimed or lease is no longer valid."
    )

    context_lookup.assert_not_called()
    email_sender.assert_not_called()

    mock_session.rollback.assert_called_once()
    mock_session.commit.assert_not_called()
    mock_session.close.assert_called_once()