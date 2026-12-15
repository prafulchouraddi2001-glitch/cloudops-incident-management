from unittest.mock import MagicMock, patch
from uuid import uuid4

import pytest
from sqlalchemy.dialects import postgresql

from cloudops.repositories import alert as repository


def test_create_external_alert_creates_alert_and_outbox_event():
    db = MagicMock()
    alert = MagicMock()
    alert.id = uuid4()
    db.scalars.return_value.one_or_none.return_value = alert

    integration_id = uuid4()
    service_id = uuid4()

    with patch.object(
        repository,
        "create_alert_dispatch_event",
    ) as dispatch:
        result, created = repository.create_external_alert(
            db=db,
            integration_id=integration_id,
            service_id=service_id,
            external_event_id="event-123",
            severity="HIGH",
            title="CPU usage high",
            payload={"cpu_usage": 95},
        )

    assert result is alert
    assert created is True
    dispatch.assert_called_once_with(
        db=db,
        alert_id=alert.id,
        attempt_number=0,
    )
    db.refresh.assert_called_once_with(alert)

    statement = db.scalars.call_args.args[0]
    compiled = str(statement.compile(dialect=postgresql.dialect()))

    assert "ON CONFLICT" in compiled
    assert "DO NOTHING" in compiled
    assert "integration_id" in compiled
    assert "external_event_id" in compiled


def test_create_external_alert_returns_existing_duplicate():
    db = MagicMock()
    existing_alert = MagicMock()
    db.scalars.return_value.one_or_none.return_value = None
    db.scalar.return_value = existing_alert

    with patch.object(
        repository,
        "create_alert_dispatch_event",
    ) as dispatch:
        result, created = repository.create_external_alert(
            db=db,
            integration_id=uuid4(),
            service_id=uuid4(),
            external_event_id="event-123",
            severity="HIGH",
            title="CPU usage high",
            payload={"cpu_usage": 95},
        )

    assert result is existing_alert
    assert created is False
    dispatch.assert_not_called()
    db.refresh.assert_not_called()


def test_create_external_alert_raises_when_duplicate_cannot_be_found():
    db = MagicMock()
    db.scalars.return_value.one_or_none.return_value = None
    db.scalar.return_value = None

    with pytest.raises(
        RuntimeError,
        match="Duplicate external alert could not be retrieved",
    ):
        repository.create_external_alert(
            db=db,
            integration_id=uuid4(),
            service_id=uuid4(),
            external_event_id="event-123",
            severity="HIGH",
            title="CPU usage high",
            payload={"cpu_usage": 95},
        )


def test_create_external_alert_raises_when_insert_returns_nothing_without_event_id():
    db = MagicMock()
    db.scalars.return_value.one_or_none.return_value = None

    with pytest.raises(
        RuntimeError,
        match="External alert insertion returned no record",
    ):
        repository.create_external_alert(
            db=db,
            integration_id=uuid4(),
            service_id=uuid4(),
            external_event_id=None,
            severity="HIGH",
            title="CPU usage high",
            payload={"cpu_usage": 95},
        )
