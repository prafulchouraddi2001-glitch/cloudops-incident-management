from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from cloudops.services import notification as notification_service


@pytest.fixture
def notification_setup(monkeypatch: pytest.MonkeyPatch):
    db = MagicMock()
    incident = SimpleNamespace(
        id=uuid4(),
        service_id=uuid4(),
    )
    event = SimpleNamespace(
        id=uuid4(),
        event_type="INCIDENT_CREATED",
    )

    recipients = [
        "owner@example.com",
        "operator@example.com",
    ]

    monkeypatch.setattr(
        notification_service,
        "get_notification_recipients",
        MagicMock(return_value=recipients),
    )

    create_delivery = MagicMock(return_value=object())
    monkeypatch.setattr(
        notification_service,
        "create_notification_delivery",
        create_delivery,
    )

    return db, incident, event, recipients, create_delivery


def test_creates_email_notifications_for_all_recipients(
    notification_setup,
    monkeypatch: pytest.MonkeyPatch,
):
    db, incident, event, recipients, create_delivery = notification_setup

    get_recipients = MagicMock(return_value=recipients)
    monkeypatch.setattr(
        notification_service,
        "get_notification_recipients",
        get_recipients,
    )

    result = notification_service.create_incident_event_notifications(
        db=db,
        incident=incident,
        event=event,
    )

    assert result == 2
    db.flush.assert_called()
    db.begin_nested.assert_called_once()
    get_recipients.assert_called_once_with(
        db=db,
        service_id=incident.service_id,
    )
    assert create_delivery.call_count == 2

    for call, recipient in zip(
        create_delivery.call_args_list,
        recipients,
        strict=True,
    ):
        assert call.kwargs == {
            "db": db,
            "incident_id": incident.id,
            "incident_event_id": event.id,
            "channel": "EMAIL",
            "recipient": recipient,
        }


def test_does_not_create_notifications_for_unsupported_event(
    notification_setup,
):
    db, incident, event, _, create_delivery = notification_setup
    event.event_type = "ALERT_CORRELATED"

    result = notification_service.create_incident_event_notifications(
        db=db,
        incident=incident,
        event=event,
    )

    assert result == 0
    db.flush.assert_not_called()
    db.begin_nested.assert_not_called()
    create_delivery.assert_not_called()


def test_duplicate_deliveries_are_not_counted_as_created(
    notification_setup,
):
    db, incident, event, recipients, create_delivery = notification_setup
    create_delivery.return_value = None

    result = notification_service.create_incident_event_notifications(
        db=db,
        incident=incident,
        event=event,
    )

    assert result == 0
    assert create_delivery.call_count == len(recipients)


def test_notification_failure_does_not_escape_service(
    notification_setup,
    monkeypatch: pytest.MonkeyPatch,
):
    db, incident, event, _, _ = notification_setup

    monkeypatch.setattr(
        notification_service,
        "get_notification_recipients",
        MagicMock(side_effect=RuntimeError("Database unavailable")),
    )

    result = notification_service.create_incident_event_notifications(
        db=db,
        incident=incident,
        event=event,
    )

    assert result == 0
    db.begin_nested.assert_called_once()
