from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from sqlalchemy.dialects import postgresql

from cloudops.repositories.outbox import (
    claim_pending_outbox_events,
    create_alert_dispatch_event,
    mark_outbox_event_failed,
    mark_outbox_event_published,
)


def test_create_alert_dispatch_event_uses_unique_event_key():
    db = MagicMock()
    alert_id = uuid4()

    create_alert_dispatch_event(
        db=db,
        alert_id=alert_id,
        attempt_number=1,
    )

    statement = db.scalars.call_args.args[0]
    compiled = statement.compile(dialect=postgresql.dialect())
    sql = str(compiled)

    assert "ON CONFLICT ON CONSTRAINT uq_outbox_events_event_key" in sql
    assert f"alert:{alert_id}:dispatch:1" in compiled.params.values()


def test_create_alert_dispatch_event_defaults_available_at_to_current_time():
    db = MagicMock()
    alert_id = uuid4()

    before = datetime.now(UTC)

    create_alert_dispatch_event(
        db=db,
        alert_id=alert_id,
        attempt_number=0,
    )

    after = datetime.now(UTC)

    statement = db.scalars.call_args.args[0]
    compiled = statement.compile(dialect=postgresql.dialect())

    scheduled_at = compiled.params["available_at"]

    assert scheduled_at is not None
    assert before <= scheduled_at <= after


def test_create_alert_dispatch_event_preserves_explicit_available_at():
    db = MagicMock()
    alert_id = uuid4()
    scheduled_at = datetime.now(UTC) + timedelta(minutes=5)

    create_alert_dispatch_event(
        db=db,
        alert_id=alert_id,
        attempt_number=1,
        available_at=scheduled_at,
    )

    statement = db.scalars.call_args.args[0]
    compiled = statement.compile(dialect=postgresql.dialect())

    assert compiled.params["available_at"] == scheduled_at


def test_claim_pending_outbox_events_rejects_invalid_batch_size():
    with pytest.raises(ValueError, match="batch_size must be greater than zero"):
        claim_pending_outbox_events(
            db=MagicMock(),
            batch_size=0,
        )


def test_claim_pending_outbox_events_rejects_invalid_lease():
    with pytest.raises(ValueError, match="lease_seconds must be greater than zero"):
        claim_pending_outbox_events(
            db=MagicMock(),
            lease_seconds=0,
        )


def test_claim_pending_outbox_events_sets_processing_lease():
    event = SimpleNamespace(
        id=uuid4(),
        status="PENDING",
        locked_until=None,
        attempt_count=0,
    )

    db = MagicMock()
    db.scalars.return_value.all.return_value = [event]

    result = claim_pending_outbox_events(db=db)

    assert result == [event]
    assert event.status == "PROCESSING"
    assert event.locked_until is not None
    assert event.attempt_count == 1
    db.flush.assert_called_once()


def test_claim_pending_outbox_events_uses_skip_locked():
    db = MagicMock()
    db.scalars.return_value.all.return_value = []

    claim_pending_outbox_events(db=db)

    statement = db.scalars.call_args.args[0]
    compiled = statement.compile(dialect=postgresql.dialect())
    sql = str(compiled)

    assert "FOR UPDATE SKIP LOCKED" in sql


def test_mark_outbox_event_published_updates_event():
    event = SimpleNamespace(
        id=uuid4(),
        status="PROCESSING",
        published_at=None,
        locked_until=datetime.now(UTC) + timedelta(seconds=60),
        last_error="Previous failure",
    )

    db = MagicMock()
    db.scalar.return_value = event

    result = mark_outbox_event_published(
        db=db,
        event_id=event.id,
        lease_until=event.locked_until,
    )

    assert result is True
    assert event.status == "PUBLISHED"
    assert event.published_at is not None
    assert event.locked_until is None
    assert event.last_error is None
    db.flush.assert_called_once()


def test_mark_outbox_event_failed_schedules_retry():
    event = SimpleNamespace(
        id=uuid4(),
        status="PROCESSING",
        attempt_count=1,
        available_at=datetime.now(UTC),
        locked_until=datetime.now(UTC) + timedelta(seconds=60),
        last_error=None,
    )

    db = MagicMock()
    db.scalar.return_value = event

    result = mark_outbox_event_failed(
        db=db,
        event_id=event.id,
        lease_until=event.locked_until,
        error_message="Broker unavailable",
    )

    assert result is True
    assert event.status == "PENDING"
    assert event.locked_until is None
    assert event.last_error == "Broker unavailable"
    assert event.available_at > datetime.now(UTC)
    db.flush.assert_called_once()


def test_mark_outbox_event_failed_after_maximum_attempts():
    event = SimpleNamespace(
        id=uuid4(),
        status="PROCESSING",
        attempt_count=5,
        available_at=datetime.now(UTC),
        locked_until=datetime.now(UTC) + timedelta(seconds=60),
        last_error=None,
    )

    db = MagicMock()
    db.scalar.return_value = event

    result = mark_outbox_event_failed(
        db=db,
        event_id=event.id,
        lease_until=event.locked_until,
        error_message="Repeated broker failure",
    )

    assert result is True
    assert event.status == "FAILED"
    assert event.locked_until is None
    assert event.last_error == "Repeated broker failure"
    db.flush.assert_called_once()
