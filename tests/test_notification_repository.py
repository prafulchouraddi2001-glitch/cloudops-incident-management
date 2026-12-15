from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

from sqlalchemy.dialects import postgresql

from cloudops.repositories import notification as repository


def test_create_notification_delivery_uses_unique_constraint():
    db = MagicMock()

    incident_id = uuid4()
    incident_event_id = uuid4()

    repository.create_notification_delivery(
        db=db,
        incident_id=incident_id,
        incident_event_id=incident_event_id,
        channel="EMAIL",
        recipient="operator@example.com",
    )

    statement = db.scalars.call_args.args[0]
    compiled = statement.compile(dialect=postgresql.dialect())

    assert (
        "ON CONFLICT ON CONSTRAINT "
        "uq_notification_deliveries_event_channel_recipient"
        in str(compiled)
    )
    assert compiled.params["delivery_status"] == "PENDING"
    assert compiled.params["attempt_count"] == 0


def test_create_notification_delivery_returns_created_delivery():
    db = MagicMock()
    delivery = object()
    db.scalars.return_value.one_or_none.return_value = delivery

    result = repository.create_notification_delivery(
        db=db,
        incident_id=uuid4(),
        incident_event_id=uuid4(),
        channel="EMAIL",
        recipient="operator@example.com",
    )

    assert result is delivery


def test_create_notification_delivery_returns_none_for_duplicate():
    db = MagicMock()
    db.scalars.return_value.one_or_none.return_value = None

    result = repository.create_notification_delivery(
        db=db,
        incident_id=uuid4(),
        incident_event_id=uuid4(),
        channel="EMAIL",
        recipient="operator@example.com",
    )

    assert result is None


def test_get_notification_delivery():
    db = MagicMock()
    delivery = object()
    notification_id = uuid4()
    db.scalar.return_value = delivery

    result = repository.get_notification_delivery(
        db,
        notification_id,
    )

    assert result is delivery
    db.scalar.assert_called_once()


def test_get_notification_deliveries_returns_list():
    db = MagicMock()
    deliveries = [object(), object()]
    db.scalars.return_value.all.return_value = deliveries

    result = repository.get_notification_deliveries(db)

    assert result == deliveries
    db.scalars.assert_called_once()


def test_get_notification_deliveries_applies_filters_and_pagination():
    db = MagicMock()
    db.scalars.return_value.all.return_value = []

    incident_id = uuid4()

    repository.get_notification_deliveries(
        db=db,
        incident_id=incident_id,
        recipient="operator@example.com",
        limit=25,
        offset=10,
    )

    statement = db.scalars.call_args.args[0]
    compiled = str(statement.compile(dialect=postgresql.dialect()))

    assert "notification_deliveries.incident_id =" in compiled
    assert "notification_deliveries.recipient =" in compiled
    assert "LIMIT" in compiled
    assert "OFFSET" in compiled
    assert "ORDER BY" in compiled


def test_get_notification_attempts_returns_ordered_history():
    db = MagicMock()
    attempts = [object(), object()]
    notification_id = uuid4()

    db.scalars.return_value.all.return_value = attempts

    result = repository.get_notification_attempts(
        db,
        notification_id,
    )

    assert result == attempts

    statement = db.scalars.call_args.args[0]
    compiled = str(statement.compile(dialect=postgresql.dialect()))

    assert "notification_attempts.notification_delivery_id =" in compiled
    assert "ORDER BY" in compiled


def test_get_notification_recipients_returns_normalized_recipients():
    db = MagicMock()
    db.scalars.return_value.all.return_value = [
        "owner@example.com",
        "operator@example.com",
    ]

    service_id = uuid4()

    result = repository.get_notification_recipients(
        db=db,
        service_id=service_id,
    )

    assert result == [
        "owner@example.com",
        "operator@example.com",
    ]
    db.scalars.assert_called_once()


def test_get_notification_recipients_queries_owner_and_operators():
    db = MagicMock()
    db.scalars.return_value.all.return_value = []

    repository.get_notification_recipients(
        db=db,
        service_id=uuid4(),
    )

    statement = db.scalars.call_args.args[0]
    compiled = str(statement.compile(dialect=postgresql.dialect()))

    assert "UNION" in compiled
    assert "services" in compiled
    assert "service_operator_assignments" in compiled
    assert "lower(trim(users.email))" in compiled
    assert "users.is_active IS true" in compiled
    assert "ORDER BY" in compiled

def test_claim_pending_notification_creates_first_attempt():
    db = MagicMock()

    delivery = SimpleNamespace(
        id=uuid4(),
        delivery_status="PENDING",
        attempt_count=0,
        locked_until=None,
        lock_token=None,
        last_attempt_at=None,
        next_attempt_at=None,
        last_error=None,
        created_at=None,
    )

    db.scalars.return_value.all.return_value = [delivery]

    result = repository.claim_pending_notification_deliveries(
        db=db,
        batch_size=10,
        lease_seconds=60,
        max_attempts=5,
    )

    assert result == [delivery]
    assert delivery.delivery_status == "PROCESSING"
    assert delivery.attempt_count == 1
    assert delivery.locked_until is not None
    assert delivery.lock_token is not None
    assert delivery.last_attempt_at is not None
    assert delivery.next_attempt_at is None

    attempt = db.add.call_args.args[0]

    assert attempt.notification_delivery_id == delivery.id
    assert attempt.attempt_number == 1
    assert attempt.status == "PROCESSING"

    db.flush.assert_called_once()

def test_claim_expired_notification_lease_records_previous_attempt():
    db = MagicMock()

    previous_attempt = SimpleNamespace(
        status="PROCESSING",
        response_code=None,
        error_message=None,
    )

    delivery = SimpleNamespace(
        id=uuid4(),
        delivery_status="PROCESSING",
        attempt_count=1,
        locked_until=None,
        lock_token=uuid4(),
        last_attempt_at=None,
        next_attempt_at=None,
        last_error=None,
        created_at=None,
    )

    db.scalars.return_value.all.return_value = [delivery]
    db.scalar.return_value = previous_attempt

    result = repository.claim_pending_notification_deliveries(
        db=db,
        batch_size=10,
        lease_seconds=60,
        max_attempts=5,
    )

    assert result == [delivery]

    assert previous_attempt.status == "FAILED"
    assert previous_attempt.response_code == "LEASE_EXPIRED"
    assert "outcome is unknown" in previous_attempt.error_message

    assert delivery.delivery_status == "PROCESSING"
    assert delivery.attempt_count == 2
    assert delivery.lock_token is not None

    new_attempt = db.add.call_args.args[0]

    assert new_attempt.notification_delivery_id == delivery.id
    assert new_attempt.attempt_number == 2
    assert new_attempt.status == "PROCESSING"

    db.flush.assert_called_once()

def test_claim_does_not_retry_delivery_after_max_attempts():
    db = MagicMock()

    delivery = SimpleNamespace(
        id=uuid4(),
        delivery_status="PENDING",
        attempt_count=5,
        locked_until=None,
        lock_token=None,
        last_attempt_at=None,
        next_attempt_at=None,
        last_error=None,
        created_at=None,
    )

    db.scalars.return_value.all.return_value = [delivery]

    result = repository.claim_pending_notification_deliveries(
        db=db,
        batch_size=10,
        lease_seconds=60,
        max_attempts=5,
    )

    assert result == []
    assert delivery.delivery_status == "FAILED"
    assert delivery.attempt_count == 5
    assert delivery.locked_until is None
    assert delivery.lock_token is None
    assert delivery.next_attempt_at is None
    assert "exhausted" in delivery.last_error

    db.add.assert_not_called()
    db.flush.assert_called_once()

def test_claim_pending_notifications_uses_skip_locked():
    db = MagicMock()
    db.scalars.return_value.all.return_value = []

    result = repository.claim_pending_notification_deliveries(
        db=db,
        batch_size=10,
        lease_seconds=60,
        max_attempts=5,
    )

    assert result == []

    statement = db.scalars.call_args.args[0]
    compiled = str(statement.compile(dialect=postgresql.dialect()))

    assert "FOR UPDATE SKIP LOCKED" in compiled
    assert "notification_deliveries.delivery_status" in compiled
    assert "notification_deliveries.locked_until" in compiled
    assert "ORDER BY" in compiled
    assert "LIMIT" in compiled

def test_mark_notification_delivery_delivered():
    db = MagicMock()

    lock_token = uuid4()

    delivery = SimpleNamespace(
        id=uuid4(),
        delivery_status="PROCESSING",
        lock_token=lock_token,
        locked_until=repository.datetime.now(repository.UTC)
        + repository.timedelta(seconds=60),
        attempt_count=1,
        delivered_at=None,
        next_attempt_at=None,
        last_error="Previous error",
    )

    attempt = SimpleNamespace(
        status="PROCESSING",
        response_code=None,
        error_message="Previous error",
    )

    db.scalar.side_effect = [delivery, attempt]

    result = repository.mark_notification_delivery_delivered(
        db=db,
        notification_id=delivery.id,
        lock_token=lock_token,
        response_code="250",
    )

    assert result is True

    assert delivery.delivery_status == "DELIVERED"
    assert delivery.delivered_at is not None
    assert delivery.locked_until is None
    assert delivery.lock_token is None
    assert delivery.next_attempt_at is None
    assert delivery.last_error is None

    assert attempt.status == "DELIVERED"
    assert attempt.response_code == "250"
    assert attempt.error_message is None

    db.flush.assert_called_once()

def test_mark_notification_delivery_rejects_stale_worker():
    db = MagicMock()
    db.scalar.return_value = None

    result = repository.mark_notification_delivery_delivered(
        db=db,
        notification_id=uuid4(),
        lock_token=uuid4(),
    )

    assert result is False
    db.scalar.assert_called_once()
    db.flush.assert_not_called()

def test_mark_notification_delivery_failed_schedules_retry():
    db = MagicMock()
    lock_token = uuid4()

    delivery = SimpleNamespace(
        id=uuid4(),
        delivery_status="PROCESSING",
        lock_token=lock_token,
        locked_until=repository.datetime.now(repository.UTC)
        + repository.timedelta(seconds=60),
        attempt_count=1,
        delivered_at=None,
        next_attempt_at=None,
        last_error=None,
    )

    attempt = SimpleNamespace(
        status="PROCESSING",
        response_code=None,
        error_message=None,
    )

    db.scalar.side_effect = [delivery, attempt]

    result = repository.mark_notification_delivery_failed(
        db=db,
        notification_id=delivery.id,
        lock_token=lock_token,
        error_message="SMTP connection failed",
        max_attempts=5,
        retry_delay_seconds=60,
    )

    assert result is True
    assert delivery.delivery_status == "PENDING"
    assert delivery.next_attempt_at is not None
    assert delivery.locked_until is None
    assert delivery.lock_token is None
    assert delivery.last_error == "SMTP connection failed"

    assert attempt.status == "FAILED"
    assert attempt.response_code == "DELIVERY_FAILED"
    assert attempt.error_message == "SMTP connection failed"

    db.flush.assert_called_once()

def test_mark_notification_delivery_failed_permanently():
    db = MagicMock()
    lock_token = uuid4()

    delivery = SimpleNamespace(
        id=uuid4(),
        delivery_status="PROCESSING",
        lock_token=lock_token,
        locked_until=repository.datetime.now(repository.UTC)
        + repository.timedelta(seconds=60),
        attempt_count=1,
        delivered_at=None,
        next_attempt_at=None,
        last_error=None,
    )
    attempt = SimpleNamespace(
        status="PROCESSING",
        response_code=None,
        error_message=None,
    )
    db.scalar.side_effect = [delivery, attempt]

    result = repository.mark_notification_delivery_failed(
        db=db,
        notification_id=delivery.id,
        lock_token=lock_token,
        error_message="SMTP authentication failed",
        max_attempts=5,
        retry_delay_seconds=60,
        permanent=True,
    )

    assert result is True
    assert delivery.delivery_status == "FAILED"
    assert delivery.next_attempt_at is None
    assert delivery.locked_until is None
    assert delivery.lock_token is None
    assert delivery.last_error == "SMTP authentication failed"
    assert attempt.status == "FAILED"
    assert attempt.response_code == "PERMANENT_FAILURE"
    assert attempt.error_message == "SMTP authentication failed"
    db.flush.assert_called_once()

def test_mark_notification_delivery_failed_when_max_attempts_reached():
    db = MagicMock()
    lock_token = uuid4()

    delivery = SimpleNamespace(
        id=uuid4(),
        delivery_status="PROCESSING",
        lock_token=lock_token,
        locked_until=repository.datetime.now(repository.UTC)
        + repository.timedelta(seconds=60),
        attempt_count=5,
        delivered_at=None,
        next_attempt_at=None,
        last_error=None,
    )
    attempt = SimpleNamespace(
        status="PROCESSING",
        response_code=None,
        error_message=None,
    )
    db.scalar.side_effect = [delivery, attempt]

    result = repository.mark_notification_delivery_failed(
        db=db,
        notification_id=delivery.id,
        lock_token=lock_token,
        error_message="SMTP connection failed",
        max_attempts=5,
        retry_delay_seconds=60,
    )

    assert result is True
    assert delivery.delivery_status == "FAILED"
    assert delivery.next_attempt_at is None
    assert delivery.locked_until is None
    assert delivery.lock_token is None
    assert delivery.last_error == "SMTP connection failed"
    assert attempt.status == "FAILED"
    assert attempt.response_code == "DELIVERY_FAILED"
    assert attempt.error_message == "SMTP connection failed"
    db.flush.assert_called_once()

def test_mark_notification_delivery_failed_rejects_stale_worker():
    db = MagicMock()
    delivery_id = uuid4()
    stale_lock_token = uuid4()

    db.scalar.return_value = None

    result = repository.mark_notification_delivery_failed(
        db=db,
        notification_id=delivery_id,
        lock_token=stale_lock_token,
        error_message="SMTP connection failed",
        max_attempts=5,
        retry_delay_seconds=60,
    )

    assert result is False
    db.flush.assert_not_called()

def test_mark_notification_delivery_failed_when_attempt_is_missing():
    db = MagicMock()
    lock_token = uuid4()

    delivery = SimpleNamespace(
        id=uuid4(),
        delivery_status="PROCESSING",
        lock_token=lock_token,
        locked_until=repository.datetime.now(repository.UTC)
        + repository.timedelta(seconds=60),
        attempt_count=1,
        delivered_at=None,
        next_attempt_at=None,
        last_error=None,
    )
    db.scalar.side_effect = [delivery, None]

    result = repository.mark_notification_delivery_failed(
        db=db,
        notification_id=delivery.id,
        lock_token=lock_token,
        error_message="SMTP connection failed",
        max_attempts=5,
        retry_delay_seconds=60,
    )

    assert result is False
    assert delivery.delivery_status == "PROCESSING"
    assert delivery.last_error is None
    db.flush.assert_not_called()

def test_claim_notification_execution_rotates_lock_token():
    db = MagicMock()
    notification_id = uuid4()
    dispatch_token = uuid4()
    execution_token = uuid4()

    db.execute.return_value.scalar_one_or_none.return_value = execution_token

    result = repository.claim_notification_execution(
        db=db,
        notification_id=notification_id,
        lock_token=dispatch_token,
    )

    assert result == execution_token
    assert result != dispatch_token

    statement = db.execute.call_args.args[0]
    compiled = statement.compile(dialect=postgresql.dialect())
    sql = str(compiled)

    assert "UPDATE notification_deliveries" in sql
    assert "notification_deliveries.lock_token" in sql
    assert "notification_deliveries.delivery_status" in sql
    assert "notification_deliveries.locked_until" in sql
    assert "RETURNING notification_deliveries.lock_token" in sql


def test_claim_notification_execution_returns_none_when_token_is_stale():
    db = MagicMock()
    db.execute.return_value.scalar_one_or_none.return_value = None

    result = repository.claim_notification_execution(
        db=db,
        notification_id=uuid4(),
        lock_token=uuid4(),
    )

    assert result is None
    db.execute.assert_called_once()