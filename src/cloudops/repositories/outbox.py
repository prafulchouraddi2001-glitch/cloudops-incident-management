from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from cloudops.models.outbox_event import OutboxEvent


def create_alert_dispatch_event(
    db: Session,
    alert_id: UUID,
    attempt_number: int,
    available_at: datetime | None = None,
) -> OutboxEvent | None:
    event_key = f"alert:{alert_id}:dispatch:{attempt_number}"

    scheduled_at = (
        available_at
        if available_at is not None
        else datetime.now(UTC)
    )

    statement = (
        insert(OutboxEvent)
        .values(
            alert_id=alert_id,
            event_type="ALERT_DISPATCH",
            event_key=event_key,
            payload={"alert_id": str(alert_id)},
            status="PENDING",
            attempt_count=0,
            available_at=scheduled_at,
        )
        .on_conflict_do_nothing(
            constraint="uq_outbox_events_event_key",
        )
        .returning(OutboxEvent)
    )

    return db.scalars(statement).one_or_none()


def claim_pending_outbox_events(
    db: Session,
    batch_size: int = 100,
    lease_seconds: int = 60,
) -> list[OutboxEvent]:
    if batch_size <= 0:
        raise ValueError("batch_size must be greater than zero")

    if lease_seconds <= 0:
        raise ValueError("lease_seconds must be greater than zero")

    now = datetime.now(UTC)
    lease_expiry = now + timedelta(seconds=lease_seconds)

    statement = (
        select(OutboxEvent)
        .where(
            or_(
                (
                    (OutboxEvent.status == "PENDING")
                    & (OutboxEvent.available_at <= now)
                ),
                (
                    (OutboxEvent.status == "PROCESSING")
                    & (OutboxEvent.locked_until <= now)
                ),
            )
        )
        .order_by(
            OutboxEvent.available_at,
            OutboxEvent.id,
        )
        .limit(batch_size)
        .with_for_update(skip_locked=True)
    )

    events = list(db.scalars(statement).all())

    for event in events:
        event.status = "PROCESSING"
        event.locked_until = lease_expiry
        event.attempt_count += 1

    db.flush()

    return events

def mark_outbox_event_published(
    db: Session,
    event_id: UUID,
    lease_until: datetime,
) -> bool:
    statement = (
        select(OutboxEvent)
        .where(
            OutboxEvent.id == event_id,
            OutboxEvent.status == "PROCESSING",
            OutboxEvent.locked_until == lease_until,
        )
        .with_for_update()
    )

    event = db.scalar(statement)

    if event is None:
        return False

    event.status = "PUBLISHED"
    event.published_at = datetime.now(UTC)
    event.locked_until = None
    event.last_error = None

    db.flush()

    return True

def mark_outbox_event_failed(
    db: Session,
    event_id: UUID,
    lease_until: datetime,
    error_message: str,
    max_attempts: int = 5,
    retry_delay_seconds: int = 10,
) -> bool:
    statement = (
        select(OutboxEvent)
        .where(
            OutboxEvent.id == event_id,
            OutboxEvent.status == "PROCESSING",
            OutboxEvent.locked_until == lease_until,
        )
        .with_for_update()
    )

    event = db.scalar(statement)

    if event is None:
        return False

    event.last_error = error_message[:5000]
    event.locked_until = None

    if event.attempt_count >= max_attempts:
        event.status = "FAILED"
    else:
        event.status = "PENDING"
        event.available_at = datetime.now(UTC) + timedelta(
            seconds=retry_delay_seconds * (2 ** (event.attempt_count - 1))
        )

    db.flush()

    return True